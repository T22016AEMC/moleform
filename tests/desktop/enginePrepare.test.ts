// @ts-nocheck 專案沒有安裝 @types/node（其他測試不用 node 內建模組）；這個檔案要實際解壓檔案，所以用 node:fs 等，型別檢查略過。
// 首次啟動解壓計算環境（任務 P8-15）：用小型 ZIP 檢查解壓、進度、重用、雜湊值錯誤、版本改變、路徑安全。字串一律用雙引號（golden-fresh 會掃單引號字串當 SMILES）。
import { createHash } from "node:crypto";
import { deflateRawSync } from "node:zlib";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { describeError, prepareRuntime, readManifest, runtimeId, runtimeRoot, safeJoin, type PrepareProgress, type RuntimeManifest } from "../../desktop/engine-prepare.cjs";

function crc32(buf: Buffer): number {
  let c: number;
  let crc = 0xffffffff;
  for (const b of buf) {
    c = (crc ^ b) & 0xff;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    crc = (crc >>> 8) ^ c;
  }
  return (crc ^ 0xffffffff) >>> 0;
}

/** 最小的 ZIP 寫入器（deflate 或 stored；UTF-8 檔名旗標） */
function makeZip(files: Record<string, string>, method: 0 | 8 = 8): Buffer {
  const locals: Buffer[] = [];
  const central: Buffer[] = [];
  let offset = 0;
  for (const [name, text] of Object.entries(files)) {
    const data = Buffer.from(text, "utf8");
    const comp = method === 8 ? deflateRawSync(data) : data;
    const nameBuf = Buffer.from(name, "utf8");
    const crc = crc32(data);
    const lh = Buffer.alloc(30);
    lh.writeUInt32LE(0x04034b50, 0);
    lh.writeUInt16LE(20, 4);
    lh.writeUInt16LE(0x800, 6);
    lh.writeUInt16LE(method, 8);
    lh.writeUInt32LE(crc, 14);
    lh.writeUInt32LE(comp.length, 18);
    lh.writeUInt32LE(data.length, 22);
    lh.writeUInt16LE(nameBuf.length, 26);
    const local = Buffer.concat([lh, nameBuf, comp]);
    const ch = Buffer.alloc(46);
    ch.writeUInt32LE(0x02014b50, 0);
    ch.writeUInt16LE(20, 4);
    ch.writeUInt16LE(20, 6);
    ch.writeUInt16LE(0x800, 8);
    ch.writeUInt16LE(method, 10);
    ch.writeUInt32LE(crc, 16);
    ch.writeUInt32LE(comp.length, 20);
    ch.writeUInt32LE(data.length, 24);
    ch.writeUInt16LE(nameBuf.length, 28);
    ch.writeUInt32LE(offset, 42);
    central.push(Buffer.concat([ch, nameBuf]));
    locals.push(local);
    offset += local.length;
  }
  const cd = Buffer.concat(central);
  const eocd = Buffer.alloc(22);
  eocd.writeUInt32LE(0x06054b50, 0);
  eocd.writeUInt16LE(central.length, 8);
  eocd.writeUInt16LE(central.length, 10);
  eocd.writeUInt32LE(cd.length, 12);
  eocd.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, cd, eocd]);
}

const FILES: Record<string, string> = {
  "python/python.exe": "MZ-fake-python",
  "python/python312._pth": "python312.zip\n.\nLib/site-packages\n..\n",
  "python/python312.zip": "fake-stdlib",
  "python/Lib/site-packages/pkg/__init__.py": "x = 1\n".repeat(1000),
  "python/Lib/site-packages/pkg/空.txt": "",
  "python/Lib/site-packages/pkg/資料.txt": "中文內容",
};

let work: string;
let engineDir: string;
let root: string;

function writeEngine(files: Record<string, string>, method: 0 | 8 = 8): RuntimeManifest {
  const zip = makeZip(files, method);
  writeFileSync(join(engineDir, "python.zip"), zip);
  const manifest: RuntimeManifest = {
    version: "1.2.3",
    archive: "python.zip",
    sha256: createHash("sha256").update(zip).digest("hex"),
    bytes: zip.length,
    files: Object.keys(files).length,
    uncompressedBytes: Object.values(files).reduce((n, t) => n + Buffer.byteLength(t), 0),
  };
  writeFileSync(join(engineDir, "runtime-manifest.json"), JSON.stringify(manifest));
  return manifest;
}

beforeEach(() => {
  work = mkdtempSync(join(tmpdir(), "moleform-prep-"));
  engineDir = join(work, "engine");
  root = join(work, "runtime");
  mkdirSync(engineDir, { recursive: true });
});
afterEach(() => rmSync(work, { recursive: true, force: true }));

describe("首次啟動解壓計算環境", () => {
  it("解壓成 <id>/python、改寫 ._pth 指向引擎資料夾、寫 ready.json，進度走到 100 %", async () => {
    const manifest = writeEngine(FILES);
    expect(readManifest(engineDir)).toEqual(manifest);
    const seen: PrepareProgress[] = [];
    const r = await prepareRuntime({ engineDir, root, manifest, onProgress: (p) => seen.push(p) });
    expect(r.reused).toBe(false);
    expect(r.pythonDir).toBe(join(root, runtimeId(manifest), "python"));
    expect(readFileSync(join(r.pythonDir, "python.exe"), "utf8")).toBe("MZ-fake-python");
    expect(readFileSync(join(r.pythonDir, "Lib", "site-packages", "pkg", "資料.txt"), "utf8")).toBe("中文內容");
    expect(readFileSync(join(r.pythonDir, "Lib", "site-packages", "pkg", "空.txt"), "utf8")).toBe("");
    expect(readFileSync(join(r.pythonDir, "python312._pth"), "utf8")).toBe(`python312.zip\n.\nLib/site-packages\n${engineDir}\n`);
    expect(JSON.parse(readFileSync(join(root, runtimeId(manifest), "ready.json"), "utf8")).sha256).toBe(manifest.sha256);
    expect(seen[0].phase).toBe("verify");
    const last = seen[seen.length - 1];
    expect(last.doneFiles).toBe(manifest.files);
    expect(last.doneBytes).toBe(manifest.uncompressedBytes);
    const bytes = seen.map((p) => p.doneBytes);
    expect([...bytes].sort((a, b) => a - b)).toEqual(bytes);
    expect(readdirSync(root)).toEqual([runtimeId(manifest)]); // 沒有 .partial、沒有改名步驟
  });

  it("stored（不壓縮）的項目也能解壓", async () => {
    const manifest = writeEngine(FILES, 0);
    const r = await prepareRuntime({ engineDir, root, manifest });
    expect(readFileSync(join(r.pythonDir, "python312.zip"), "utf8")).toBe("fake-stdlib");
  });

  it("第二次啟動直接使用，不再解壓；引擎資料夾搬家只改寫 ._pth", async () => {
    const manifest = writeEngine(FILES);
    await prepareRuntime({ engineDir, root, manifest });
    const seen: PrepareProgress[] = [];
    const r2 = await prepareRuntime({ engineDir, root, manifest, onProgress: (p) => seen.push(p) });
    expect(r2.reused).toBe(true);
    expect(seen).toHaveLength(0);
    const moved = join(work, "moved-engine");
    const r3 = await prepareRuntime({ engineDir: moved, root, manifest });
    expect(r3.reused).toBe(true);
    expect(readFileSync(join(r3.pythonDir, "python312._pth"), "utf8")).toContain(moved);
  });

  it("版本號或雜湊值改變時重新解壓，並刪除舊的解壓資料夾", async () => {
    const m1 = writeEngine(FILES);
    const r1 = await prepareRuntime({ engineDir, root, manifest: m1 });
    const m2 = writeEngine({ ...FILES, "python/python.exe": "MZ-new-python" });
    expect(runtimeId(m2)).not.toBe(runtimeId(m1));
    const r2 = await prepareRuntime({ engineDir, root, manifest: m2 });
    expect(r2.reused).toBe(false);
    expect(readFileSync(join(r2.pythonDir, "python.exe"), "utf8")).toBe("MZ-new-python");
    // 刪除舊資料夾在背景進行
    for (let i = 0; i < 100 && readdirSync(root).length > 1; i++) await new Promise((res) => setTimeout(res, 50));
    expect(existsSync(r1.pythonDir)).toBe(false);
    expect(readdirSync(root)).toEqual([runtimeId(m2)]);
  });

  it("封存檔損毀（雜湊值不符）：丟出看得懂的原因、不留下半成品，修好後重試成功", async () => {
    const manifest = writeEngine(FILES);
    const zip = readFileSync(join(engineDir, "python.zip"));
    const bad = Buffer.from(zip);
    bad[40] ^= 0xff;
    writeFileSync(join(engineDir, "python.zip"), bad);
    await expect(prepareRuntime({ engineDir, root, manifest })).rejects.toThrow(/損毀（雜湊值不符）/);
    expect(existsSync(join(root, runtimeId(manifest), "ready.json"))).toBe(false);
    writeFileSync(join(engineDir, "python.zip"), zip);
    const r = await prepareRuntime({ engineDir, root, manifest });
    expect(r.reused).toBe(false);
  });

  it("解壓到一半被中斷（沒有 ready.json）：下次啟動重新解壓、覆蓋殘留檔案，最後才寫 ready.json", async () => {
    const manifest = writeEngine(FILES);
    const dir = join(root, runtimeId(manifest));
    mkdirSync(join(dir, "python"), { recursive: true });
    writeFileSync(join(dir, "python", "python.exe"), "半截檔案");
    const r = await prepareRuntime({ engineDir, root, manifest });
    expect(r.reused).toBe(false);
    expect(readFileSync(join(r.pythonDir, "python.exe"), "utf8")).toBe("MZ-fake-python");
    expect(existsSync(join(dir, "ready.json"))).toBe(true);
  });

  it("封存檔大小不符、封存檔不存在都回報原因", async () => {
    const manifest = writeEngine(FILES);
    await expect(prepareRuntime({ engineDir, root, manifest: { ...manifest, bytes: manifest.bytes + 1 } })).rejects.toThrow(/不完整/);
    rmSync(join(engineDir, "python.zip"));
    await expect(prepareRuntime({ engineDir, root, manifest })).rejects.toThrow(/找不到計算環境封存檔/);
  });

  it("封存檔內有跳出目標資料夾的路徑時拒絕（zip-slip）", async () => {
    expect(() => safeJoin(root, "python/../../evil.txt")).toThrow(/不安全/);
    const manifest = writeEngine({ ...FILES, "python/../../evil.txt": "x" });
    await expect(prepareRuntime({ engineDir, root, manifest })).rejects.toThrow(/不安全/);
    expect(existsSync(join(work, "evil.txt"))).toBe(false);
  });

  it("錯誤原因寫成使用者看得懂的一句話", () => {
    expect(describeError(Object.assign(new Error("write"), { code: "ENOSPC" }))).toMatch(/^磁碟空間不足/);
    expect(describeError(Object.assign(new Error("open"), { code: "EPERM" }))).toMatch(/防毒軟體/);
  });

  it("解壓資料夾的位置：測試用環境變數 ＞ LOCALAPPDATA ＞ userData", () => {
    expect(runtimeRoot({ MOLEFORM_RUNTIME_DIR: "X" }, "U")).toBe("X");
    expect(runtimeRoot({ LOCALAPPDATA: "C:\\L" }, "U")).toBe(join("C:\\L", "MoleForm", "engine-runtime"));
    expect(runtimeRoot({}, "U")).toBe(join("U", "engine-runtime"));
  });
});
