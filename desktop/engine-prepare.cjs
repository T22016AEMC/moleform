// 首次啟動時把計算環境（內嵌 Python＋套件，單一封存檔 python.zip）解壓到使用者的本機應用程式資料夾（任務 P8-15，D77 補註）。
// 為什麼：引擎有一萬多個小檔案，安裝程式逐一複製、防毒軟體逐一掃描，進度條會停在約 70% 很久，看起來像當掉。
// 改成安裝程式只複製一個封存檔；解壓放在第一次啟動、畫面有進度條與重試。之後啟動直接使用，不再解壓。
// 純 Node（不引用 electron），可直接用 vitest 測試。
// 封存檔格式：標準 ZIP（Python zipfile 產生；方法 0 或 8；不含 zip64、不加密）。檔案名稱以 UTF-8 解讀。
'use strict';

const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const { promisify } = require('node:util');
const { pipeline } = require('node:stream/promises');

const inflateRaw = promisify(zlib.inflateRaw);
const MANIFEST_NAME = 'runtime-manifest.json';
const READY_NAME = 'ready.json';
const CONCURRENCY = 4; // 同時寫入的檔案數：重點是讓防毒軟體的掃描等待彼此重疊
const SMALL_ENTRY = 8 * 1024 * 1024; // 壓縮後小於這個大小的檔案整個讀進記憶體；更大的用串流

/** 打包時 scripts/assemble-engine.mjs 寫在引擎資料夾裡的說明；沒有（開發環境、舊版安裝）回傳 null */
function readManifest(engineDir) {
  const file = path.join(engineDir, MANIFEST_NAME);
  if (!fs.existsSync(file)) return null;
  const m = JSON.parse(fs.readFileSync(file, 'utf8'));
  for (const k of ['version', 'archive', 'sha256', 'bytes', 'files', 'uncompressedBytes']) {
    if (m[k] === undefined) throw new Error(`${MANIFEST_NAME} 缺少欄位 ${k}`);
  }
  if (!/^[0-9a-f]{64}$/.test(m.sha256)) throw new Error(`${MANIFEST_NAME} 的 sha256 格式不對`);
  return m;
}

/** 解壓資料夾的根：MOLEFORM_RUNTIME_DIR（測試用）＞ %LOCALAPPDATA%\MoleForm\engine-runtime ＞ userData\engine-runtime */
function runtimeRoot(env, userDataDir) {
  if (env.MOLEFORM_RUNTIME_DIR) return env.MOLEFORM_RUNTIME_DIR;
  if (env.LOCALAPPDATA) return path.join(env.LOCALAPPDATA, 'MoleForm', 'engine-runtime');
  return path.join(userDataDir, 'engine-runtime');
}

const runtimeId = (m) => `${m.version}-${m.sha256.slice(0, 12)}`;

/** 把失敗原因寫成使用者看得懂的一句話（原始訊息附在後面） */
function describeError(err) {
  const raw = String((err && err.message) || err);
  const code = err && err.code;
  let why = '解壓時發生錯誤';
  if (code === 'ENOSPC') why = '磁碟空間不足';
  else if (code === 'EPERM' || code === 'EBUSY' || code === 'EACCES') why = '檔案被其他程式鎖住或沒有寫入權限（可能是防毒軟體正在掃描）';
  else if (code === 'ENOENT' && /python\.zip/.test(raw)) why = '找不到計算環境封存檔（安裝不完整）';
  else if (err && err.moleformReason) why = err.moleformReason;
  return `${why}（${raw}）`;
}

async function sha256File(file, onBytes) {
  const hash = crypto.createHash('sha256');
  let done = 0;
  const stream = fs.createReadStream(file, { highWaterMark: 4 * 1024 * 1024 });
  for await (const chunk of stream) {
    hash.update(chunk);
    done += chunk.length;
    if (onBytes) onBytes(done);
  }
  return hash.digest('hex');
}

/** 讀 ZIP 的中央目錄 → [{ name, method, csize, usize, crc, offset, isDir }]（不含 zip64） */
async function readEntries(fh, size) {
  const tailLen = Math.min(size, 22 + 65535);
  const tail = Buffer.alloc(tailLen);
  await fh.read(tail, 0, tailLen, size - tailLen);
  let eocd = -1;
  for (let i = tailLen - 22; i >= 0; i--) {
    if (tail.readUInt32LE(i) === 0x06054b50) {
      eocd = i;
      break;
    }
  }
  if (eocd < 0) throw Object.assign(new Error('不是有效的 ZIP 檔'), { moleformReason: '計算環境封存檔損毀' });
  const count = tail.readUInt16LE(eocd + 10);
  const cdSize = tail.readUInt32LE(eocd + 12);
  const cdOffset = tail.readUInt32LE(eocd + 16);
  if (count === 0xffff || cdSize === 0xffffffff || cdOffset === 0xffffffff) throw new Error('不支援 zip64 封存檔');
  const cd = Buffer.alloc(cdSize);
  await fh.read(cd, 0, cdSize, cdOffset);
  const entries = [];
  let p = 0;
  for (let i = 0; i < count; i++) {
    if (cd.readUInt32LE(p) !== 0x02014b50) throw new Error('ZIP 中央目錄格式錯誤');
    const flags = cd.readUInt16LE(p + 8);
    const method = cd.readUInt16LE(p + 10);
    const crc = cd.readUInt32LE(p + 16);
    const csize = cd.readUInt32LE(p + 20);
    const usize = cd.readUInt32LE(p + 24);
    const nameLen = cd.readUInt16LE(p + 28);
    const extraLen = cd.readUInt16LE(p + 30);
    const commentLen = cd.readUInt16LE(p + 32);
    const offset = cd.readUInt32LE(p + 42);
    const name = cd.toString(flags & 0x800 ? 'utf8' : 'latin1', p + 46, p + 46 + nameLen);
    if (flags & 1) throw new Error('不支援加密的 ZIP');
    if (method !== 0 && method !== 8) throw new Error(`不支援的壓縮方法 ${method}`);
    entries.push({ name, method, csize, usize, crc, offset, isDir: name.endsWith('/') });
    p += 46 + nameLen + extraLen + commentLen;
  }
  return entries;
}

/** 目的路徑必須在目標資料夾內（防 zip-slip） */
function safeJoin(root, name) {
  const target = path.resolve(root, ...name.split('/'));
  const base = path.resolve(root);
  if (target !== base && !target.startsWith(base + path.sep)) {
    throw Object.assign(new Error(`封存檔內有不安全的路徑：${name}`), { moleformReason: '計算環境封存檔內容不安全' });
  }
  return target;
}

async function extractEntry(fh, e, dest, madeDirs) {
  const dir = path.dirname(dest);
  if (!madeDirs.has(dir)) {
    await fs.promises.mkdir(dir, { recursive: true });
    madeDirs.add(dir);
  }
  const local = Buffer.alloc(30);
  await fh.read(local, 0, 30, e.offset);
  if (local.readUInt32LE(0) !== 0x04034b50) throw new Error(`ZIP 本地標頭格式錯誤：${e.name}`);
  const start = e.offset + 30 + local.readUInt16LE(26) + local.readUInt16LE(28);
  if (e.usize === 0) {
    await fs.promises.writeFile(dest, '');
    return;
  }
  if (e.csize <= SMALL_ENTRY) {
    const buf = Buffer.alloc(e.csize);
    await fh.read(buf, 0, e.csize, start);
    const data = e.method === 8 ? await inflateRaw(buf) : buf;
    if (data.length !== e.usize) throw new Error(`解壓後大小不符：${e.name}`);
    if (typeof zlib.crc32 === 'function' && zlib.crc32(data) !== e.crc) throw new Error(`CRC 不符：${e.name}`);
    await fs.promises.writeFile(dest, data);
    return;
  }
  const input = fh.createReadStream({ start, end: start + e.csize - 1, autoClose: false, highWaterMark: 4 * 1024 * 1024 });
  const out = fs.createWriteStream(dest);
  if (e.method === 8) await pipeline(input, zlib.createInflateRaw(), out);
  else await pipeline(input, out);
}

/** python._pth：讓 Python 找得到引擎程式碼（安裝資料夾裡的 moleform_core、moleform_engine.py；Python 有 ._pth 時不會自動加入指令碼資料夾） */
function writePth(pythonDir, engineDir) {
  const pth = fs.readdirSync(pythonDir).find((f) => f.endsWith('._pth'));
  const zip = fs.readdirSync(pythonDir).find((f) => /^python\d+\.zip$/.test(f));
  if (!pth || !zip) throw new Error('解壓後找不到 Python 的 ._pth 或 pythonNNN.zip（封存檔內容不完整）');
  const text = `${zip}\n.\nLib/site-packages\n${engineDir}\n`;
  const file = path.join(pythonDir, pth);
  if (fs.readFileSync(file, 'utf8') !== text) fs.writeFileSync(file, text, 'utf8');
}

function readReady(dir) {
  try {
    return JSON.parse(fs.readFileSync(path.join(dir, READY_NAME), 'utf8'));
  } catch {
    return null;
  }
}

/** 刪掉舊的解壓資料夾（背景進行，失敗不影響啟動） */
function cleanupOthers(root, keepId) {
  let names = [];
  try {
    names = fs.readdirSync(root);
  } catch {
    return Promise.resolve();
  }
  return Promise.all(names.filter((n) => n !== keepId && n !== 'last-run.json').map((n) => fs.promises.rm(path.join(root, n), { recursive: true, force: true }).catch(() => undefined)));
}

/**
 * 準備計算環境。回傳 { pythonDir, id, reused, ms, verifyMs, extractMs }。
 * 已準備好（ready.json 的版本與雜湊值都對）→ 直接使用，只在引擎資料夾位置改變時改寫 ._pth。
 * 否則：驗證封存檔雜湊值 → 直接解壓到 <id> → 寫 ._pth → **最後**才寫 ready.json（完成記號）→ 刪除舊資料夾。失敗時丟出例外（message 是使用者看得懂的原因）；
 * 沒有 ready.json 的 <id> 資料夾視為沒做完，重試時直接覆蓋寫入（同一個 <id> 的檔案內容相同，不必先刪）。
 * 不用「解壓到 .partial 再改名」：在這台電腦上，12,585 個檔案的資料夾改名花了約 300 秒（防毒或檔案過濾驅動程式逐一處理），而解壓本身只要 35 秒。
 * onProgress({ phase: 'verify'|'extract'|'finish', doneBytes, totalBytes, doneFiles, totalFiles })
 */
async function prepareRuntime({ engineDir, root, manifest, onProgress }) {
  const t0 = Date.now();
  const id = runtimeId(manifest);
  const finalDir = path.join(root, id);
  const pythonDir = path.join(finalDir, 'python');
  const ready = readReady(finalDir);
  if (ready && ready.sha256 === manifest.sha256 && ready.version === manifest.version && fs.existsSync(path.join(pythonDir, 'python.exe'))) {
    if (ready.engineDir !== engineDir) {
      writePth(pythonDir, engineDir);
      fs.writeFileSync(path.join(finalDir, READY_NAME), JSON.stringify({ ...ready, engineDir }), 'utf8');
    }
    void cleanupOthers(root, id);
    return { pythonDir, id, reused: true, ms: Date.now() - t0, verifyMs: 0, extractMs: 0 };
  }
  const report = (p) => {
    if (onProgress) onProgress({ totalBytes: manifest.uncompressedBytes, totalFiles: manifest.files, doneBytes: 0, doneFiles: 0, ...p });
  };
  try {
    const archive = path.join(engineDir, manifest.archive);
    await fs.promises.mkdir(root, { recursive: true });
    await fs.promises.rm(path.join(finalDir, READY_NAME), { force: true }); // 開始解壓前先拿掉完成記號
    report({ phase: 'verify' });
    const st = await fs.promises.stat(archive);
    if (st.size !== manifest.bytes) throw Object.assign(new Error(`封存檔大小 ${st.size} 與預期 ${manifest.bytes} 不符`), { moleformReason: '計算環境封存檔不完整' });
    const hash = await sha256File(archive);
    if (hash !== manifest.sha256) throw Object.assign(new Error(`SHA-256 ${hash.slice(0, 12)}… 與預期 ${manifest.sha256.slice(0, 12)}… 不符`), { moleformReason: '計算環境封存檔損毀（雜湊值不符）' });
    const verifyMs = Date.now() - t0;
    const t1 = Date.now();
    const fh = await fs.promises.open(archive, 'r');
    try {
      await fs.promises.mkdir(finalDir, { recursive: true });
      const entries = await readEntries(fh, st.size);
      const files = entries.filter((e) => !e.isDir);
      const madeDirs = new Set();
      let doneBytes = 0;
      let doneFiles = 0;
      let next = 0;
      report({ phase: 'extract' });
      const worker = async () => {
        for (;;) {
          const i = next++;
          if (i >= files.length) return;
          const e = files[i];
          await extractEntry(fh, e, safeJoin(finalDir, e.name), madeDirs);
          doneBytes += e.usize;
          doneFiles += 1;
          report({ phase: 'extract', doneBytes, doneFiles });
        }
      };
      await Promise.all(Array.from({ length: Math.min(CONCURRENCY, Math.max(files.length, 1)) }, worker));
    } finally {
      await fh.close();
    }
    report({ phase: 'finish', doneBytes: manifest.uncompressedBytes, doneFiles: manifest.files });
    writePth(pythonDir, engineDir);
    if (!fs.existsSync(path.join(pythonDir, 'python.exe'))) throw new Error('解壓後找不到 python.exe（封存檔內容不完整）');
    fs.writeFileSync(path.join(finalDir, READY_NAME), JSON.stringify({ version: manifest.version, sha256: manifest.sha256, files: manifest.files, engineDir, preparedAt: new Date().toISOString() }), 'utf8');
    void cleanupOthers(root, id);
    return { pythonDir, id, reused: false, ms: Date.now() - t0, verifyMs, extractMs: Date.now() - t1 };
  } catch (err) {
    throw Object.assign(new Error(describeError(err)), { cause: err, code: err && err.code });
  }
}

module.exports = { MANIFEST_NAME, READY_NAME, readManifest, runtimeRoot, runtimeId, describeError, prepareRuntime, readEntries, safeJoin };
