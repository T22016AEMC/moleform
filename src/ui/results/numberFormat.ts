// 結果頁的數字格式（任務 P8-16 第 7 點）。純函式，Node 即可測試；只改顯示，不改計算結果。
// - 溫度一律用 °C（K 只出現在說明裡）；熱膨脹用 ppm/K。
// - 有 ± 的值：± 取 2 位有效數字，數值取到和 ± 同一位（例如 427 ± 34、15.2 ± 1.6）。
// - 沒有 ± 的值：最多 3 位有效數字；百分比最多 1 位小數。
// - 範圍值照同樣規則取位，連接號用「–」。

export interface DisplayNumber {
  /** 主數字（含範圍與 ±，不含單位） */
  text: string;
  /** 顯示用的單位（°C、ppm/K 等）；沒有為 '' */
  unit: string;
  /** 換了單位時，原單位的寫法（放說明，例如「416 K」） */
  original?: string;
}

const KELVIN = 273.15;

/** 引擎單位 → 顯示單位與換算 */
function unitRule(unit: string): { unit: string; convert: (v: number) => number; scalePm: (pm: number) => number } {
  const u = unit.trim();
  if (u === 'K') return { unit: '°C', convert: (v) => v - KELVIN, scalePm: (pm) => pm };
  if (u === 'K⁻¹' || u === '1/K' || u === 'K^-1') return { unit: 'ppm/K', convert: (v) => v * 1e6, scalePm: (pm) => pm * 1e6 };
  return { unit: u, convert: (v) => v, scalePm: (pm) => pm };
}

const isPercent = (unit: string) => unit.trim().startsWith('%');

/** 去掉「-0」與多餘的尾零（toFixed 的結果不去尾零，位數要和 ± 一致） */
const clean = (s: string) => (/^-0(\.0+)?$/.test(s) ? s.slice(1) : s);

/** 數字 → 字串，不用科學記號 */
function plain(v: number): string {
  if (v === 0) return '0';
  const abs = Math.abs(v);
  if (abs >= 1e-6 && abs < 1e21) {
    const s = String(v);
    if (!s.includes('e')) return s;
    return v.toFixed(Math.min(20, Math.max(0, -Math.floor(Math.log10(abs)) + 3)));
  }
  return v.toPrecision(3);
}

/** 最多 n 位有效數字（百分比再限制最多 1 位小數） */
export function sig(v: number, n = 3, percent = false): string {
  if (!Number.isFinite(v)) return String(v);
  let x = Number(v.toPrecision(n));
  if (percent) x = Math.round(x * 10) / 10;
  return clean(plain(x));
}

/** ± 取 2 位有效數字，數值取到同一位；回傳 null＝± 不是正的有限數 */
export function withPm(v: number, pm: number): { value: string; pm: string } | null {
  if (!Number.isFinite(v) || !Number.isFinite(pm) || pm <= 0) return null;
  const p = Number(pm.toPrecision(2));
  const exp = Math.floor(Math.log10(p)) - 1; // 第二位有效數字所在的位數（10^exp）
  if (exp >= 0) {
    const step = 10 ** exp;
    return { value: clean(String(Math.round(v / step) * step)), pm: String(Math.round(p / step) * step) };
  }
  const d = Math.min(12, -exp);
  return { value: clean(v.toFixed(d)), pm: p.toFixed(d) };
}

/** 引擎單位的數值 → 顯示單位的數值（K → °C、1/K → ppm/K）；結果頁顯示用的同一個換算（任務 P8-31：目標反推比較用） */
export function displayValue(v: number, unit: string | undefined): { value: number; unit: string } {
  const r = unitRule(unit ?? '');
  return { value: r.convert(v), unit: r.unit };
}

/** 一個數字（可附 ±）→ 顯示文字 */
export function formatNumber(v: number, unit: string, pm?: number | null): DisplayNumber {
  const r = unitRule(unit);
  const x = r.convert(v);
  const p = pm !== undefined && pm !== null && Number.isFinite(pm) && pm > 0 ? r.scalePm(pm) : null;
  const rounded = p !== null ? withPm(x, p) : null;
  const text = rounded ? `${rounded.value} ± ${rounded.pm}` : sig(x, 3, isPercent(r.unit));
  return { text, unit: r.unit, ...(r.unit !== unit.trim() ? { original: `${sig(v, 4)}${pm ? ` ± ${sig(pm, 2)}` : ''} ${unit.trim()}` } : {}) };
}

/** 範圍「低–高」（可附 ±，兩端取到同一位） */
export function formatRange(lo: number, hi: number, unit: string, pm?: number | null): DisplayNumber {
  const r = unitRule(unit);
  const a = Math.min(r.convert(lo), r.convert(hi));
  const b = Math.max(r.convert(lo), r.convert(hi));
  const p = pm !== undefined && pm !== null && Number.isFinite(pm) && pm > 0 ? r.scalePm(pm) : null;
  let text: string;
  if (p !== null) {
    const ra = withPm(a, p) as { value: string; pm: string };
    const rb = withPm(b, p) as { value: string; pm: string };
    text = ra.value === rb.value ? `${ra.value} ± ${ra.pm}` : `${ra.value}–${rb.value} ± ${ra.pm}`;
  } else {
    const pct = isPercent(r.unit);
    const sa = sig(a, 3, pct);
    const sb = sig(b, 3, pct);
    text = sa === sb ? sa : `${sa}–${sb}`;
  }
  return { text, unit: r.unit, ...(r.unit !== unit.trim() ? { original: `${sig(Math.min(lo, hi), 4)}–${sig(Math.max(lo, hi), 4)} ${unit.trim()}` } : {}) };
}

const NUM = String.raw`-?\d+(?:\.\d+)?(?:e[-+]?\d+)?`;
const NUM_RE = new RegExp(`^\\s*(${NUM})\\s*$`, 'i');
const RANGE_RE = new RegExp(`^\\s*(${NUM})\\s*(?:～|~|–|—|至|-)\\s*(${NUM})\\s*$`, 'i');

/**
 * 結果列的值（數字、數字字串、「a～b」範圍字串或文字）→ 顯示文字。文字原樣回傳。
 * range 是另外給的範圍（例如介電常數的 Wiener 上下界）：照同樣規則取位。
 */
export function formatValue(value: number | string, unit: string | undefined, pm?: string | number | null, range?: string): DisplayNumber & { rangeText?: string } {
  const u = unit ?? '';
  const p = pm === undefined || pm === null || pm === '' ? null : Number(pm);
  const pmOk = p !== null && Number.isFinite(p) && p > 0 ? p : null;
  let out: DisplayNumber;
  if (typeof value === 'number') out = formatNumber(value, u, pmOk);
  else {
    const m = NUM_RE.exec(value);
    const r = RANGE_RE.exec(value);
    if (m) out = formatNumber(Number(m[1]), u, pmOk);
    else if (r) out = formatRange(Number(r[1]), Number(r[2]), u, pmOk);
    else return { text: value, unit: '' };
  }
  if (range) {
    const rr = RANGE_RE.exec(range);
    if (rr) return { ...out, rangeText: formatRange(Number(rr[1]), Number(rr[2]), u).text };
  }
  return out;
}

/** 「數字 單位」；單位空白時只有數字 */
export const withUnit = (d: Pick<DisplayNumber, 'text' | 'unit'>) => (d.unit ? `${d.text} ${d.unit}` : d.text);
