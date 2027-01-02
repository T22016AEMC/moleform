// 任務 P8-23（第 8、9 點）：版面固定檢查——真實視窗大小 × 字體 × 五頁（含分析後的結果頁）共 80 種組合。
// 每張改到版面的卡都要跑：npm run verify:layout（需要先 npm run build，桌面版載入 dist）。
//
// 做法：用 scripts/verification/layout-main.cjs 啟動桌面版（照常載入 desktop/main.cjs），由它把「真實視窗」的內容區設成指定寬度；
// 腳本用 Chrome DevTools 協定讀頁面。不使用 Emulation.setDeviceMetricsOverride，也不用 CSS 強制網頁寬度（P8-22 的誤判就是這樣來的）。
// 視窗若被系統壓小，照讀回的實際寬度（視窗內容區 getContentBounds().width；頁面可視寬 clientWidth）判定，並在結果註明。
//
// 判定（每一種組合都要通過）：
//   1. 頁面沒有水平溢出：documentElement／body 的 scrollWidth 不大於可視寬度；且沒有可見元素的右緣超出可視寬度
//      （被自己的捲動容器或 overflow 裁切、而容器本身在視窗內的元素不算）。
//   2. 導覽列所有按鈕（含字體 A−／A＋／重設）完整在視窗內：左緣 ≥ 0、右緣 ≤ 可視寬度。
//   3. 沒有文字被 overflow:hidden／clip 截斷（內容比框寬又看不到）。
//   4. 結果頁真的有分析結果（否則該格判定失敗，避免量到空白頁）。
//   5. 任務 P11-2：結果頁的塗佈預測表有六欄，捲到底時最右欄完整可見、項目名稱固定在左邊。
//
// 字體：介面縮放只有 80–150 %、每次 10 %（zoom.ts）；「125 %」程式本身取整為 130 %，這裡直接用 130 %。
// 視窗寬 1600、1920 超過這台螢幕（1280 CSS px）時，視窗會比螢幕大，但仍是真實視窗；實際寬度照 getContentBounds 讀回記進結果。
//
// 任務 P8-53：加 --scan-text 改跑內部字樣掃描（配方①②③與 DGEBA＋DDS；不量版面）。
// 用法：node scripts/verification/layout-check.mjs [--out <結果 JSON>] [--widths 1024,1280] [--zooms 80,100] [--pages 配方,結果]
//        [--screenshots <資料夾>]（另外對配方①的結果頁截圖：熱膨脹那一段與點開說明）
// 離開代碼：全部通過 0；有任何一格失敗 1；腳本本身出錯 2。
import { spawn, spawnSync } from 'node:child_process';
import { createRequire } from 'node:module';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '..', '..');

const args = process.argv.slice(2);
const opt = (name, fallback) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 && args[i + 1] !== undefined ? args[i + 1] : fallback;
};
const WIDTHS = opt('widths', '1024,1280,1600,1920').split(',').map(Number);
const ZOOMS = opt('zooms', '80,100,130,150').split(',').map(Number);
const ALL_PAGES = ['配方', '結果', '優化', '資料庫', '計算方法', '使用說明'];
const PAGES = opt('pages', ALL_PAGES.join(',')).split(',');
const OUT = opt('out', null);
const SHOTS = opt('screenshots', null);
const HEIGHT = 800;

// 公開代表配方①：DGEBA 60 g＋苯酚酚醛（Mn 700）40 g＋MEK 50 g（D75：只用公開代表結構）
const RECIPE = {
  schemaVersion: 1,
  exportedAt: '2026-12-17T00:00:00.000Z',
  formulations: [
    {
      id: 'layout-check-1',
      name: '配方①環氧酚醛 MEK',
      createdAt: '2026-12-17T00:00:00.000Z',
      updatedAt: '2026-12-17T00:00:00.000Z',
      formulation: {
        schemaVersion: 1,
        name: '配方①環氧酚醛 MEK',
        solid: {
          unit: 'g',
          components: [
            { id: 'dgeba', name: 'DGEBA', canonicalSmiles: 'CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1', category: 'Resin', amount: 60 },
            { id: 'novolac', name: '苯酚酚醛（Mn 700）', canonicalSmiles: '[*:1]c1cc(C[*:2])ccc1O', category: 'Crosslinker', amount: 40, polymer: { mnInput: 700 } },
          ],
        },
        liquid: { unit: 'g', components: [{ id: 'mek', name: 'MEK', canonicalSmiles: 'CCC(C)=O', category: 'Solvent', amount: 50 }] },
      },
      // 任務 P11-2：勾六種底材，讓「塗佈預測」表寬到需要捲動
      analysisSettings: { coating: { substrates: ['si', 'si+hmds', 'sio2', 'sio2+hmds', 'al2o3', 'cu_air'], inputs: {} } },
    },
  ],
};

// 任務 P8-53：--scan-text 把配方①②③與 DGEBA＋DDS 的配方、結果（全部展開、逐格點開說明）、優化頁的文字掃一遍，
// 不得出現 D 加數字的決定編號、P8- 編號、「待審」、pending、反應規則代號。全部是公開代表結構（D75）。
const SCAN = args.includes('--scan-text');
// 任務 P9-1：--export <資料夾> 對六個公開配方匯出 PDF／CSV（字體 80、100、150 %）、試取消與檔案被鎖住，並截圖使用說明頁、空白配方頁、完全固化 Tg 說明
const EXPORT_DIR = opt('export', null);
const MULTI = SCAN || EXPORT_DIR !== null;
const DGEBA = 'CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1';
const PAA_UNIT = '[*:1]Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C([*:2])=O)cc3C(=O)O)cc2)cc1';
const ACE_UNIT = '[*:1]C1C([*:2])c2cccc3cccc1c23';
const MMA_UNIT = '[*:1]CC([*:2])(C)C(=O)OC';
const mkRecipe = (id, name, solid, liquid) => ({
  id,
  name,
  createdAt: '2026-12-29T00:00:00.000Z',
  updatedAt: '2026-12-29T00:00:00.000Z',
  formulation: { schemaVersion: 1, name, solid: { unit: 'g', components: solid }, liquid: { unit: 'g', components: liquid } },
});
const SCAN_RECIPES = [
  RECIPE.formulations[0],
  mkRecipe('scan-2', '配方②聚醯胺酸 NMP', [{ id: 'paa', name: 'PMDA–ODA 聚醯胺酸（Mw 60000）', canonicalSmiles: PAA_UNIT, category: 'Resin', amount: 20, polymer: { mwInput: 60000 } }], [{ id: 'nmp', name: 'NMP', canonicalSmiles: 'CN1CCCC1=O', category: 'Solvent', amount: 80 }]),
  mkRecipe(
    'scan-3',
    '配方③苊烯 MMA 共聚物',
    [{ id: 'acm', name: '苊烯–MMA 共聚物（30/70 mol%，Mw 30000）', canonicalSmiles: ACE_UNIT, category: 'Resin', amount: 25, polymer: { mwInput: 30000, units: [{ smiles: ACE_UNIT, fraction: 30 }, { smiles: MMA_UNIT, fraction: 70 }], fractionBasis: 'mol' } }],
    [{ id: 'chx', name: '環己酮', canonicalSmiles: 'O=C1CCCCC1', category: 'Solvent', amount: 75 }],
  ),
  mkRecipe('scan-4', 'DGEBA 100＋DDS 36.5', [
    { id: 'dgeba', name: 'DGEBA', canonicalSmiles: DGEBA, category: 'Resin', amount: 100 },
    { id: 'dds', name: '4,4′-DDS', canonicalSmiles: 'Nc1ccc(S(=O)(=O)c2ccc(N)cc2)cc1', category: 'Crosslinker', amount: 36.5 },
  ], []),
  // 任務 P11-4：聚醯亞胺、羧酸位點、光起始劑、沒有文獻值的溶劑、沒有收縮數據的反應
  mkRecipe('scan-5', '配方⑤多種樹脂與光起始劑', [
    { id: 'pi', name: 'PMDA–ODA 聚醯亞胺', canonicalSmiles: '[*:1]c1ccc(Oc2ccc(N3C(=O)c4cc5C(=O)N([*:2])C(=O)c5cc4C3=O)cc2)cc1', category: 'Resin', amount: 5, polymer: { mwInput: 30000 } },
    { id: 'pmaa', name: '聚甲基丙烯酸', canonicalSmiles: '[*:1]CC([*:2])(C)C(=O)O', category: 'Resin', amount: 5, polymer: { mwInput: 30000 } },
    { id: 'tmpta', name: 'TMPTA', canonicalSmiles: 'C=CC(=O)OCC(CC)(COC(=O)C=C)COC(=O)C=C', category: 'Crosslinker', amount: 8 },
    { id: 'pi907', name: '光起始劑 907', canonicalSmiles: 'CSc1ccc(C(=O)C(C)(C)N2CCOCC2)cc1', category: 'Catalyst/Initiator', amount: 0.5 },
  ], [{ id: 'pgmea', name: 'PGMEA', canonicalSmiles: 'COCC(C)OC(C)=O', category: 'Solvent', amount: 60 }, { id: 'diglyme', name: '二乙二醇二甲醚', canonicalSmiles: 'COCCOCCOC', category: 'Solvent', amount: 20 }]),
  mkRecipe('scan-6', '配方⑥PHS＋HMMM', [
    { id: 'phs', name: '聚羥基苯乙烯', canonicalSmiles: '[*:1]CC([*:2])c1ccc(O)cc1', category: 'Resin', amount: 20, polymer: { mwInput: 10000 } },
    { id: 'hmmm', name: 'HMMM', canonicalSmiles: 'COCN(COC)c1nc(N(COC)COC)nc(N(COC)COC)n1', category: 'Crosslinker', amount: 5 },
  ], [{ id: 'pgmea', name: 'PGMEA', canonicalSmiles: 'COCC(C)OC(C)=O', category: 'Solvent', amount: 90 }]),
];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const freePort = () =>
  new Promise((resolve, reject) => {
    const s = net.createServer();
    s.listen(0, '127.0.0.1', () => {
      const { port } = s.address();
      s.close(() => resolve(port));
    });
    s.on('error', reject);
  });

// ---------------------------------------------------------------- 啟動與連線
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'moleform-layout-'));
const recipeFile = path.join(tmp, 'recipe1.json');
fs.writeFileSync(recipeFile, JSON.stringify(MULTI ? { ...RECIPE, formulations: SCAN_RECIPES } : RECIPE), 'utf8');
const ctrlPort = await freePort();
const cdpPort = await freePort();
const electron = createRequire(path.join(REPO, 'desktop', 'package.json'))('electron');
const env = { ...process.env, MOLEFORM_USER_DATA: path.join(tmp, 'user-data'), LAYOUT_CTRL_PORT: String(ctrlPort) };
delete env.ELECTRON_RUN_AS_NODE;
const child = spawn(electron, [`--remote-debugging-port=${cdpPort}`, path.join(HERE, 'layout-main.cjs')], { cwd: path.join(REPO, 'desktop'), env, stdio: 'ignore' });

function cleanup() {
  try {
    if (child.pid) spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore' });
  } catch {
    /* 已結束 */
  }
  try {
    fs.rmSync(tmp, { recursive: true, force: true });
  } catch {
    /* 暫存資料夾稍後由系統清 */
  }
}
process.on('exit', cleanup);

async function connect() {
  for (let i = 0; i < 120; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${cdpPort}/json`)).json();
      const page = list.find((t) => t.type === 'page' && t.url.startsWith('app://'));
      if (page) {
        const ws = new WebSocket(page.webSocketDebuggerUrl);
        await new Promise((res, rej) => {
          ws.onopen = res;
          ws.onerror = rej;
        });
        return ws;
      }
    } catch {
      /* 還沒起來 */
    }
    await sleep(500);
  }
  throw new Error('桌面版沒有在 60 秒內啟動（先執行 npm run build）');
}

const ws = await connect();
let nextId = 0;
const pending = new Map();
ws.onmessage = (m) => {
  const d = JSON.parse(m.data);
  if (d.id && pending.has(d.id)) {
    pending.get(d.id)(d);
    pending.delete(d.id);
  }
};
const send = (method, params = {}) =>
  new Promise((resolve) => {
    const id = ++nextId;
    pending.set(id, resolve);
    ws.send(JSON.stringify({ id, method, params }));
  });
async function ev(expression) {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (r.result?.exceptionDetails) throw new Error(`頁面執行錯誤：${JSON.stringify(r.result.exceptionDetails).slice(0, 300)}`);
  return r.result?.result?.value;
}
async function waitFor(expression, what, timeoutMs = 120000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    if (await ev(expression)) return;
    await sleep(300);
  }
  const text = String((await ev('document.body.innerText')) ?? '').replace(/\s+/g, ' ');
  throw new Error(`等不到：${what}（頁面文字開頭：${text.slice(0, 300)}…）`);
}
const clickByText = (selector, text) =>
  ev(`(() => { const b = [...document.querySelectorAll(${JSON.stringify(selector)})].find((x) => x.textContent.trim() === ${JSON.stringify(text)}); if (!b) return false; b.click(); return true; })()`);

// ---------------------------------------------------------------- 準備：匯入配方①、載入、分析
async function prepareRecipe() {
  await waitFor(`!!document.querySelector('nav.top-nav')`, '導覽列');
  // 匯入配方檔（頁面剛起來時儲存空間可能還沒就緒，沒出現就重送一次）
  const listed = `[...document.querySelectorAll('.library-item button')].some((b) => b.textContent.trim() === '載入')`;
  for (let attempt = 1; attempt <= 4; attempt++) {
    const root = await send('DOM.getDocument', { depth: -1 });
    const q = await send('DOM.querySelector', { nodeId: root.result.root.nodeId, selector: 'input[type=file][accept=".json"]' });
    await send('DOM.setFileInputFiles', { files: [recipeFile], nodeId: q.result.nodeId });
    try {
      await waitFor(listed, '匯入的配方出現在清單', 8000);
      break;
    } catch (err) {
      if (attempt === 4) throw err;
      await ev(`(() => { const i = document.querySelector('input[type=file][accept=".json"]'); if (i) i.value = ''; })()`);
    }
  }
  if (MULTI) return; // 掃描、匯出模式：匯入後逐一載入
  await clickByText('.library-item button', '載入');
  await waitFor(`(() => { const b = document.querySelector('.analyze-button'); return !!b && !b.disabled; })()`, '「分析」按鈕可按（計算引擎就緒）');
  await ev(`document.querySelector('.analyze-button').click()`);
  // 分析完成：結果頁顯示「分析完成」（不是「分析中」），把成分明細全部展開（版面最容易超出的部分），等熱膨脹那一列出現
  await clickByText('nav.top-nav button', '結果');
  await waitFor(`document.body.innerText.includes('分析完成') && !document.body.innerText.includes('分析中')`, '分析完成', 300000);
  await clickByText('.results-head button', '成分明細全部展開');
  await waitFor(`/(線膨脹|熱膨脹)係數/.test(document.body.innerText)`, '結果頁的熱膨脹列', 120000);
  await sleep(1500);
}

// ---------------------------------------------------------------- 量測
const MEASURE = `(() => {
  const de = document.documentElement;
  const vw = de.clientWidth;
  const out = { innerWidth: window.innerWidth, clientWidth: vw, docScrollWidth: de.scrollWidth, bodyScrollWidth: document.body.scrollWidth, zoomText: (document.querySelector('.zoom-control output') || {}).textContent || '', zoomFactor: Number(getComputedStyle(de).zoom) || 1 };
  const nav = [...document.querySelectorAll('nav.top-nav button')].map((b) => {
    const r = b.getBoundingClientRect();
    return { text: b.textContent.trim(), left: Math.round(r.left * 10) / 10, right: Math.round(r.right * 10) / 10, width: Math.round(r.width * 10) / 10 };
  });
  out.nav = nav;
  out.navOutside = nav.filter((b) => b.width === 0 || b.left < -0.5 || b.right > vw + 0.5).map((b) => b.text);
  const clipped = (el) => {
    for (let p = el.parentElement; p && p !== document.body && p !== de; p = p.parentElement) {
      const o = getComputedStyle(p);
      if (/(auto|scroll|hidden|clip)/.test(o.overflowX)) {
        const pr = p.getBoundingClientRect();
        if (pr.right <= vw + 0.5) return true;
      }
    }
    return false;
  };
  let worst = null;
  for (const el of document.body.querySelectorAll('*')) {
    if (el.getClientRects().length === 0) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.position === 'fixed') continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.right <= vw + 0.5) continue;
    if (clipped(el)) continue;
    const over = r.right - vw;
    if (!worst || over > worst.over) worst = { over: Math.round(over * 10) / 10, tag: el.tagName.toLowerCase(), cls: String(el.className).slice(0, 60), text: (el.textContent || '').trim().slice(0, 40) };
  }
  out.worst = worst;
  // 文字被自己的 overflow:hidden／clip 截斷（內容比框寬、又看不到）
  const truncated = [];
  for (const el of document.body.querySelectorAll('*')) {
    if (el.getClientRects().length === 0 || !(el.textContent || '').trim() || el.querySelector('svg') || el instanceof SVGElement) continue; // 結構圖縮圖（svg）本來就裁在框內
    const cs = getComputedStyle(el);
    if (!/(hidden|clip)/.test(cs.overflowX) || cs.visibility === 'hidden') continue;
    if (el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0) truncated.push({ tag: el.tagName.toLowerCase(), cls: String(el.className).slice(0, 60), text: (el.textContent || '').trim().slice(0, 40), scrollWidth: el.scrollWidth, clientWidth: el.clientWidth });
  }
  out.truncated = truncated.slice(0, 5);
  // 任務 P11-2：塗佈預測表捲到底時，最右欄要完整看得到，項目名稱要固定在左邊
  const ct = document.querySelector('.coating-results .table-scroll');
  out.coating = null;
  if (ct) {
    const heads = [...ct.querySelectorAll('thead th')];
    ct.scrollLeft = 99999;
    const box = ct.getBoundingClientRect();
    const first = heads[0].getBoundingClientRect();
    const last = heads[heads.length - 1].getBoundingClientRect();
    out.coating = { columns: heads.length - 1, lastOver: Math.round((last.right - box.right) * 10) / 10, firstOffset: Math.round((first.left - box.left) * 10) / 10, lastVisible: last.left >= first.right - 0.5 };
    ct.scrollLeft = 0;
  }
  out.resultsRows = document.body.innerText.includes('熱性質') && document.body.innerText.includes('DGEBA');
  return out;
})()`;

async function setZoom(target) {
  for (let i = 0; i < 12; i++) {
    const cur = Number((await ev(`(document.querySelector('.zoom-control output') || {}).textContent`)).replace('%', ''));
    if (cur === target) return;
    await clickByText('.zoom-control button', cur < target ? 'A＋' : 'A−');
    await sleep(120);
  }
  throw new Error(`字體調不到 ${target} %`);
}
async function setWidth(w) {
  const r = await (await fetch(`http://127.0.0.1:${ctrlPort}/size?w=${w}&h=${HEIGHT}`)).json();
  await sleep(400);
  return r;
}

function judge(page, m) {
  const reasons = [];
  const vw = m.clientWidth;
  if (m.docScrollWidth > vw + 1) reasons.push(`documentElement.scrollWidth ${m.docScrollWidth} > ${vw}`);
  // body 在縮放過的 <html> 裡，scrollWidth 以元素自己的像素計（＝視窗像素 ÷ 縮放比例），先換回視窗像素
  const bodyPx = Math.round(m.bodyScrollWidth * m.zoomFactor);
  if (bodyPx > vw + 1) reasons.push(`body.scrollWidth ${bodyPx}（視窗像素）> ${vw}`);
  if (m.worst) reasons.push(`元素超出 ${m.worst.over} px：<${m.worst.tag}.${m.worst.cls}>「${m.worst.text}」`);
  if (m.navOutside.length) reasons.push(`導覽列按鈕不在視窗內：${m.navOutside.join('、')}`);
  if (m.truncated.length) reasons.push(`文字被截斷：${m.truncated.map((t) => `<${t.tag}.${t.cls}>「${t.text}」${t.scrollWidth}>${t.clientWidth}`).join('；')}`);
  if (page === '結果' && !m.resultsRows) reasons.push('結果頁沒有分析結果');
  if (page === '結果') {
    const c = m.coating;
    if (!c) reasons.push('結果頁沒有塗佈預測表');
    else {
      if (c.columns !== 6) reasons.push(`塗佈預測表有 ${c.columns} 欄，應為 6 欄`);
      if (c.lastOver > 2 || !c.lastVisible) reasons.push(`塗佈預測表捲到底仍看不到完整的最右欄（超出 ${c.lastOver} px）`);
      if (Math.abs(c.firstOffset) > 2) reasons.push(`塗佈預測表的項目名稱沒有固定在左邊（偏移 ${c.firstOffset} px）`);
    }
  }
  return reasons;
}

// ---------------------------------------------------------------- 截圖（配方①結果頁的指定列與點開說明）
async function shot(file) {
  const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true });
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, Buffer.from(r.result.data, 'base64'));
  console.log('截圖', file);
}
// 任務 P8-25 起可選截圖對象：--shot 黏度（預設，配方物性的「溶液黏度（25 °C）」列；任務 P8-36 起）或 --shot 熱膨脹（P8-23）
const SHOT_KIND = opt('shot', '黏度');
// 任務 P8-39：--shot 起始溫度（配方物性「反應」類的「交聯起始溫度」列與點開說明）；可加 --cure-temp 150 先把硬化溫度設成 150 °C 再分析
// 任務 P8-40：--shot 分解溫度（成分明細熱性質的「分解溫度 TdX」列與點開說明；另截分析設定）、--shot HSP（成分明細的 δD、δP、δH 三列）
const SHOT_SPEC = SHOT_KIND === '熱膨脹'
  ? { unit: 'ppm\\/K', label: '線膨脹|熱膨脹', name: '熱膨脹' }
  : SHOT_KIND === '起始溫度'
    ? { unit: '°C', label: '交聯起始溫度', name: '交聯起始溫度' }
    : SHOT_KIND === '分解溫度'
      ? { unit: '°C', label: '分解溫度 Td', name: '分解溫度' }
      : SHOT_KIND === 'HSP'
        ? { unit: 'MPa', label: '分散 δD', name: 'HSP三列' }
        : { unit: 'mPa·s', label: '溶液黏度（25', name: '溶液黏度' };
// 任務 P8-40：--td-level 98 先把分析設定的「分解溫度定義」改成指定值再分析
const TD_LEVEL = opt('td-level', null);
async function applyTdLevel(value) {
  await clickByText('nav.top-nav button', '配方');
  await waitFor(`!!document.getElementById('engine-td-level')`, '分解溫度定義欄位');
  await ev(`(() => { const s = document.getElementById('engine-td-level'); Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set.call(s, ${JSON.stringify(String(value))}); s.dispatchEvent(new Event('change', { bubbles: true })); return s.value; })()`);
  await sleep(500);
  await waitFor(`(() => { const b = document.querySelector('.analyze-button'); return !!b && !b.disabled; })()`, '「分析」按鈕可按');
  await ev(`document.querySelector('.analyze-button').click()`);
  await clickByText('nav.top-nav button', '結果');
  await sleep(1500);
  await waitFor(`document.body.innerText.includes('分析完成') && !document.body.innerText.includes('分析中')`, '重新分析完成', 300000);
  await clickByText('.results-head button', '成分明細全部展開');
  await sleep(1500);
}
async function shotSettings(dir) {
  await clickByText('nav.top-nav button', '配方');
  await sleep(600);
  await ev(`(() => { const el = document.getElementById('field-analysis-settings'); if (el) el.scrollIntoView({ block: 'center' }); return !!el; })()`);
  await sleep(400);
  await shot(path.join(dir, '配方①-分析設定.png'));
  await clickByText('nav.top-nav button', '結果');
  await sleep(500);
}
const CURE_TEMP = opt('cure-temp', null);
async function applyCureTemp(value) {
  await clickByText('nav.top-nav button', '配方');
  await waitFor(`!!document.getElementById('cure-temp-input')`, '硬化溫度欄位');
  await ev(`(() => { const i = document.getElementById('cure-temp-input'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(i, ${JSON.stringify(value)}); i.dispatchEvent(new Event('input', { bubbles: true })); return true; })()`);
  await sleep(500);
  await waitFor(`(() => { const b = document.querySelector('.analyze-button'); return !!b && !b.disabled; })()`, '「分析」按鈕可按');
  await ev(`document.querySelector('.analyze-button').click()`);
  await clickByText('nav.top-nav button', '結果');
  await sleep(1500);
  await waitFor(`document.body.innerText.includes('分析完成') && !document.body.innerText.includes('分析中')`, '重新分析完成', 300000);
  await clickByText('.results-head button', '成分明細全部展開');
  await sleep(1500);
}
const FIND_CELL = `(() => {
  const unit = new RegExp(${JSON.stringify(SHOT_SPEC.unit)});
  const label = new RegExp(${JSON.stringify(SHOT_SPEC.label)});
  return [...document.querySelectorAll('button.cell-button')].find((b) => unit.test(b.textContent) && label.test((b.closest('tr') || b.closest('li') || b.closest('div.formula-row') || b.parentElement || document.body).textContent));
})()`;
async function takeScreenshots(dir) {
  await setWidth(1280);
  await setZoom(100);
  await clickByText('nav.top-nav button', '結果');
  await sleep(500);
  const found = await ev(`(() => {
    const cell = ${FIND_CELL};
    if (!cell) return null;
    cell.scrollIntoView({ block: 'center' });
    return (cell.closest('tr') || cell.closest('li') || cell.parentElement).textContent.trim().slice(0, 160);
  })()`);
  console.log(`${SHOT_SPEC.name}那一列：`, found);
  await sleep(300);
  if (SHOT_KIND === '分解溫度') {
    // 熱性質：配方物性的「完全固化 Tg 與分解溫度比較」所在區塊
    await ev(`(() => { const h = [...document.querySelectorAll('h3, summary')].find((x) => /熱性質/.test(x.textContent)); if (h) h.scrollIntoView({ block: 'start' }); return !!h; })()`);
    await sleep(300);
    await shot(path.join(dir, '配方①-結果頁-熱性質.png'));
    await ev(`(() => { const cell = ${FIND_CELL}; if (cell) cell.scrollIntoView({ block: 'center' }); })()`);
    await sleep(300);
  }
  if (SHOT_KIND === 'HSP') {
    // 成分明細表的 HSP 三列（含溶劑欄）
    const rows = await ev(`[...document.querySelectorAll('tr')].filter((r) => /^(分散 δD|極性 δP|氫鍵 δH)/.test(r.textContent.trim())).map((r) => r.textContent.trim().replace(/\\s+/g, ' ').slice(0, 200))`);
    console.log('HSP 三列：', JSON.stringify(rows));
  }
  await shot(path.join(dir, `配方①-結果頁-${SHOT_SPEC.name}.png`));
  await ev(`(() => { const cell = ${FIND_CELL}; if (cell) cell.click(); })()`);
  await sleep(800);
  await shot(path.join(dir, `配方①-結果頁-${SHOT_SPEC.name}-點開說明.png`));
  fs.writeFileSync(path.join(dir, '配方①-點開說明文字.txt'), String(await ev(`document.body.innerText`)), 'utf8');
}

// ---------------------------------------------------------------- 內部字樣掃描（任務 P8-53）
function forbiddenPatterns() {
  const rules = fs.readFileSync(path.join(REPO, 'src', 'data', 'reaction_rules.csv'), 'utf8').replace(/^\uFEFF/, '').split(/\r?\n/).slice(1).map((l) => l.split(',')[0]).filter(Boolean);
  const groups = ['functional_groups.csv', 'reactive_motifs.csv'].flatMap((f) => fs.readFileSync(path.join(REPO, 'src', 'data', f), 'utf8').replace(/^\uFEFF/, '').split(/\r?\n/).slice(1).map((l) => l.split(',')[0]).filter((id) => id.includes('.')));
  const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return [
    { name: 'D 加數字的決定編號', re: /(?<![A-Za-z0-9])D\d{2,3}(?![A-Za-z0-9])/ },
    { name: '任務編號', re: /P\d+-\d+/ },
    { name: '內部欄位名稱', re: /uncovered|hammett_sigma|bond_volume_change/ },
    { name: '待審', re: /待審/ },
    { name: 'pending', re: /pending/i },
    ...[...rules, ...groups].map((id) => ({ name: `反應規則或官能基代號 ${id}`, re: new RegExp(`(?<![A-Za-z0-9_.+])${esc(id)}(?![A-Za-z0-9_.+])`) })),
  ];
}
const PAGE_TEXT = `document.body.innerText`;
const ANALYZE_READY = `(() => { const b = document.querySelector('.analyze-button'); return !!b && !b.disabled; })()`;
const ANALYSIS_DONE = `document.body.innerText.includes('分析完成') && !document.body.innerText.includes('分析中')`;

async function analyzeLoaded(name) {
  await clickByText('nav.top-nav button', '配方');
  await sleep(500);
  const ok = await ev(`(() => { const li = [...document.querySelectorAll('.library-item')].find((x) => x.textContent.includes(${JSON.stringify(name)})); const b = li && [...li.querySelectorAll('button')].find((x) => x.textContent.trim() === '載入'); if (!b) return false; b.click(); return true; })()`);
  if (!ok) throw new Error(`找不到配方「${name}」的載入按鈕`);
  await sleep(800);
  await waitFor(ANALYZE_READY, '「分析」按鈕可按（計算引擎就緒）');
  const formulaText = String(await ev(PAGE_TEXT));
  await ev(`document.querySelector('.analyze-button').click()`);
  await clickByText('nav.top-nav button', '結果');
  await sleep(2000);
  await waitFor(ANALYSIS_DONE, '分析完成', 300000);
  await sleep(1500);
  return formulaText;
}

async function collectResults() {
  const texts = [];
  await clickByText('.results-head button', '成分明細全部展開');
  await sleep(600);
  // 展開所有收合區與「算不出」的列表
  await ev(`(() => { for (const b of document.querySelectorAll('.category-hidden-rows .link-button')) if (b.textContent.trim() === '顯示') b.click(); document.querySelectorAll('details').forEach((d) => { d.open = true; }); return true; })()`);
  await sleep(800);
  texts.push(String(await ev(PAGE_TEXT)));
  // 逐格點開說明。任務 P11-4：畫面上同時有三個說明框（配方物性、塗佈預測、成分明細），全部都要讀；以前只讀第一個
  const n = await ev(`document.querySelectorAll('button.cell-button').length`);
  for (let i = 0; i < n; i++) {
    const t = await ev(`(() => { const b = document.querySelectorAll('button.cell-button')[${i}]; if (!b) return ''; if (b.getAttribute('aria-pressed') !== 'true') b.click(); return new Promise((res) => setTimeout(() => { const ps = [...document.querySelectorAll('.explain-panel')]; ps.forEach((p) => p.querySelectorAll('details').forEach((d) => { d.open = true; })); res(ps.map((p) => p.innerText).join('\\n')); }, 20)); })()`);
    if (t) texts.push(String(t));
  }
  return { texts, cells: n };
}

async function scanText() {
  const patterns = forbiddenPatterns();
  const hits = [];
  const dump = [];
  const outDir = OUT ? path.dirname(path.resolve(OUT)) : null;
  for (const r of SCAN_RECIPES) {
    const name = r.name;
    const formulaText = await analyzeLoaded(name);
    const { texts: resultTexts, cells } = await collectResults();
    await clickByText('nav.top-nav button', '優化');
    await sleep(2500);
    await ev(`document.querySelectorAll('details').forEach((d) => { d.open = true; })`);
    await sleep(1500);
    const optimizeText = String(await ev(PAGE_TEXT));
    const pages = [['配方頁', [formulaText]], ['結果頁（含逐格說明）', resultTexts], ['優化頁', [optimizeText]]];
    console.log(`${name}：結果頁 ${cells} 格逐一點開`);
    for (const [pageName, list] of pages) {
      const all = list.join('\n');
      dump.push(`===== ${name}／${pageName} =====\n${all}`);
      for (const p of patterns) {
        const m = p.re.exec(all);
        if (m) hits.push({ 配方: name, 頁: pageName, 規則: p.name, 前後文: all.slice(Math.max(0, m.index - 30), m.index + 40).replace(/\s+/g, ' ') });
      }
    }
  }
  // 任務 P9-1：使用說明頁也掃一遍（全部展開）
  await clickByText('nav.top-nav button', '使用說明');
  await sleep(800);
  const helpText = String(await ev(PAGE_TEXT));
  dump.push(`===== 使用說明頁 =====\n${helpText}`);
  for (const p of patterns) {
    const m = p.re.exec(helpText);
    if (m) hits.push({ 配方: '（無）', 頁: '使用說明頁', 規則: p.name, 前後文: helpText.slice(Math.max(0, m.index - 30), m.index + 40).replace(/\s+/g, ' ') });
  }
  if (outDir) {
    fs.mkdirSync(outDir, { recursive: true });
    fs.writeFileSync(path.join(outDir, 'scan-text-dump.txt'), dump.join('\n\n'), 'utf8');
  }
  for (const h of hits) console.log(`失敗  ${h.配方}／${h.頁}：${h.規則}  …${h.前後文}…`);
  console.log(`\n內部字樣掃描：${SCAN_RECIPES.length} 個配方，${hits.length === 0 ? '全部通過' : `失敗 ${hits.length} 處`}`);
  return hits.length === 0;
}

// ---------------------------------------------------------------- 匯出檢查（任務 P9-1）
const setSaveTarget = async (target) => (await fetch(`http://127.0.0.1:${ctrlPort}/save?path=${encodeURIComponent(target)}`)).json();
const EXPORT_MSG = `(() => { const m = document.querySelector('.export-message'); return m ? m.textContent.trim() : ''; })()`;
async function clickExport(label, target, waitMsg = true) {
  // 注意：不能自己把 .export-message 從 DOM 拿掉（React 還認得它）；PDF 一開始就會清掉舊訊息，CSV 改看檔案有沒有寫出來
  if (target !== null) await setSaveTarget(target);
  const t0 = Date.now();
  const ok = await clickByText('.export-bar button', label);
  if (!ok) throw new Error(`找不到按鈕「${label}」`);
  if (!waitMsg) return '';
  const isCsv = label.includes('CSV');
  while (Date.now() - t0 < 120000) {
    if (isCsv) {
      if (target === 'cancel') {
        await sleep(3000);
        return `（取消）${await ev(EXPORT_MSG)}`;
      }
      if (fs.existsSync(target) && fs.statSync(target).mtimeMs >= t0 && fs.statSync(target).size > 0) {
        await sleep(300);
        return `已寫出 ${fs.statSync(target).size} 位元組；畫面訊息「${await ev(EXPORT_MSG)}」`;
      }
    } else {
      const msg = String(await ev(EXPORT_MSG));
      if (msg) return msg;
    }
    await sleep(300);
  }
  console.log('  （逾時）按鈕狀態：', await ev(`[...document.querySelectorAll('.export-bar button')].map((b) => b.textContent.trim() + ':' + (b.disabled ? '停用' : '可按')).join(' ') + '｜報告節點：' + !!document.querySelector('.print-report') + '｜可見性：' + document.visibilityState + '｜focus：' + document.hasFocus()`));
  return '';
}
const noAnimBars = `(() => { const s = document.createElement('style'); s.id = 'layout-check-static'; s.textContent = '.analyze-bar{position:static !important}'; if (!document.getElementById('layout-check-static')) document.head.append(s); return true; })()`;
async function exportAll(dir) {
  fs.mkdirSync(dir, { recursive: true });
  const log = [];
  const rec = (s) => {
    console.log(s);
    log.push(s);
  };
  await setWidth(1280);
  await setZoom(100);
  // 畫面截圖：空白配方頁（還沒載入任何配方）、使用說明頁
  await clickByText('nav.top-nav button', '配方');
  await sleep(800);
  await ev(noAnimBars);
  await shot(path.join(dir, '空白配方頁.png'));
  await clickByText('nav.top-nav button', '使用說明');
  await sleep(800);
  await shot(path.join(dir, '使用說明頁.png'));
  const names = ['配方①', '配方②', '配方③', 'DGEBA＋DDS', '配方⑤', '配方⑥'];
  for (let i = 0; i < SCAN_RECIPES.length; i++) {
    const r = SCAN_RECIPES[i];
    await analyzeLoaded(r.name);
    await ev(noAnimBars);
    for (const z of [100, 80, 150]) {
      await setZoom(z);
      await sleep(600);
      const sub = z === 100 ? dir : path.join(dir, `字體${z}`);
      fs.mkdirSync(sub, { recursive: true });
      const pdf = path.join(sub, `${names[i]}.pdf`);
      const csv = path.join(sub, `${names[i]}.csv`);
      const t0 = Date.now();
      const m1 = await clickExport('匯出 PDF', pdf);
      rec(`${names[i]} 字體${z}% PDF：${m1}（${Date.now() - t0} ms）`);
      const m2 = await clickExport('匯出 CSV', csv);
      await sleep(1000);
      rec(`${names[i]} 字體${z}% CSV：${m2}`);
    }
    await setZoom(100);
    if (i === SCAN_RECIPES.length - 1) {
      // 完全固化 Tg 說明（收合、展開「計算過程」）
      await sleep(500);
      await ev(`(() => { const b = [...document.querySelectorAll('button.cell-button')].find((x) => /完全固化 Tg/.test((x.closest('tr') || x.closest('li') || x.closest('div.formula-row') || x.parentElement || document.body).textContent)); if (!b) return false; b.scrollIntoView({ block: 'center' }); b.click(); return true; })()`);
      await sleep(900);
      await shot(path.join(dir, '完全固化Tg-計算過程收合.png'));
      await ev(`(() => { document.querySelectorAll('.explain-panel details').forEach((d) => { d.open = true; }); return true; })()`);
      await sleep(500);
      await shot(path.join(dir, '完全固化Tg-計算過程展開.png'));
      fs.writeFileSync(path.join(dir, '完全固化Tg-說明文字.txt'), String(await ev(`(document.querySelector('.explain-panel') || {}).innerText || ''`)), 'utf8');
      await ev(`(() => { const x = [...document.querySelectorAll('.explain-panel button')].find((b) => /關閉/.test(b.textContent)); if (x) x.click(); return true; })()`);
    }
  }
  // 取消、檔案被鎖住（各試一次）
  const base = path.join(dir, 'DGEBA＋DDS.pdf');
  const sizeBefore = fs.statSync(base).size;
  const mCancel = await clickExport('匯出 PDF', 'cancel', false);
  await sleep(4000);
  rec(`取消存檔：訊息「${await ev(EXPORT_MSG)}」，按鈕可再按：${await ev(`!document.querySelector('.export-bar button').disabled`)}`);
  const locked = path.join(dir, '鎖住測試.pdf');
  fs.writeFileSync(locked, 'x');
  const holder = spawn('powershell.exe', ['-NoProfile', '-Command', `$f = [System.IO.File]::Open('${locked}', 'Open', 'ReadWrite', 'None'); Start-Sleep -Seconds 600`], { stdio: 'ignore' });
  await sleep(2500);
  const mLock = await clickExport('匯出 PDF', locked);
  rec(`檔案被鎖住：${mLock}`);
  const alive = await ev(`!document.querySelector('.export-bar button').disabled`);
  try {
    spawnSync('taskkill', ['/PID', String(holder.pid), '/T', '/F'], { stdio: 'ignore' });
  } catch {
    /* 已結束 */
  }
  await sleep(1500);
  await sleep(500);
  const mAgain = await clickExport('匯出 PDF', locked);
  rec(`鎖解除後再匯出：${mAgain}；按鈕可按：${alive}；檔案大小 ${fs.statSync(locked).size}`);
  rec(`取消前後原檔大小 ${sizeBefore} → ${fs.statSync(base).size}`);
  const cancelCsv = await clickExport('匯出 CSV', 'cancel');
  rec(`取消 CSV 存檔：${cancelCsv}；按鈕可再按：${await ev(`!document.querySelector('.export-bar button').disabled`)}`);
  // 任務 P9-2：CSV 檔案被占用
  const lockedCsv = path.join(dir, '鎖住測試.csv');
  fs.writeFileSync(lockedCsv, 'x');
  const holder2 = spawn('powershell.exe', ['-NoProfile', '-Command', `$f = [System.IO.File]::Open('${lockedCsv}', 'Open', 'ReadWrite', 'None'); Start-Sleep -Seconds 600`], { stdio: 'ignore' });
  await sleep(2500);
  await setSaveTarget(lockedCsv);
  await clickByText('.export-bar button', '匯出 CSV');
  await waitFor(`!!document.querySelector('.export-message')`, 'CSV 占用的訊息', 30000);
  rec(`CSV 檔案被占用：${await ev(EXPORT_MSG)}；按鈕可按：${await ev(`!document.querySelector('.export-bar button').disabled`)}`);
  try {
    spawnSync('taskkill', ['/PID', String(holder2.pid), '/T', '/F'], { stdio: 'ignore' });
  } catch {
    /* 已結束 */
  }
  await sleep(1500);
  rec(`CSV 鎖解除後再匯出：${await clickExport('匯出 CSV', lockedCsv)}`);
  fs.writeFileSync(path.join(dir, '匯出檢查紀錄.txt'), log.join('\n'), 'utf8');
}

// ---------------------------------------------------------------- 主流程
let exitCode = 0;
try {
  await prepareRecipe();
  if (EXPORT_DIR) {
    await exportAll(path.resolve(EXPORT_DIR));
    throw Object.assign(new Error('export-done'), { scanDone: true });
  }
  if (SCAN) {
    exitCode = (await scanText()) ? 0 : 1;
    throw Object.assign(new Error('scan-done'), { scanDone: true });
  }
  if (CURE_TEMP !== null) await applyCureTemp(CURE_TEMP);
  if (TD_LEVEL !== null) await applyTdLevel(TD_LEVEL);
  if (SHOTS && SHOT_KIND === '分解溫度') await shotSettings(SHOTS);
  if (SHOTS) await takeScreenshots(SHOTS);
  const results = [];
  for (const w of WIDTHS) {
    for (const z of ZOOMS) {
      const win = await setWidth(w);
      await setZoom(z);
      for (const page of PAGES) {
        if (!(await clickByText('nav.top-nav button', page))) throw new Error(`找不到導覽列按鈕「${page}」`);
        await sleep(450);
        const m = await ev(MEASURE);
        const reasons = judge(page, m);
        const shrunk = win.content.width !== w; // 視窗內容區的實際寬度（innerWidth 會被 <html> 的 CSS zoom 換算，不能拿來比）
        results.push({ 視窗寬: w, 實際寬度: win.content.width, 字體: z, 頁: page, 通過: reasons.length === 0, 原因: reasons, 視窗被壓小: shrunk, 內容區: win.content, 螢幕可用區: win.workArea, 量測: m });
        const tag = reasons.length === 0 ? '通過' : '失敗';
        console.log(`${tag}  寬 ${w}${shrunk ? `（實際 ${win.content.width}）` : ''}  字體 ${z}%  ${page}${reasons.length ? `  ← ${reasons.join('；')}` : ''}`);
      }
    }
  }
  const failed = results.filter((r) => !r.通過);
  console.log(`\n共 ${results.length} 種組合，通過 ${results.length - failed.length}，失敗 ${failed.length}`);
  if (results.some((r) => r.視窗被壓小)) console.log('注意：有視窗被系統壓小，已照實際寬度判定（見 實際寬度）');
  if (OUT) {
    fs.mkdirSync(path.dirname(path.resolve(OUT)), { recursive: true });
    fs.writeFileSync(OUT, JSON.stringify({ 日期: new Date().toISOString(), 組合數: results.length, 通過: results.length - failed.length, 失敗: failed.length, results }, null, 1), 'utf8');
    console.log('結果檔', OUT);
  }
  if (failed.length > 0) exitCode = 1;
} catch (err) {
  if (!err.scanDone) {
    console.error('腳本出錯：', err.message);
    exitCode = 2;
  }
} finally {
  try {
    ws.close();
  } catch {
    /* 已關閉 */
  }
  cleanup();
}
process.exit(exitCode);
