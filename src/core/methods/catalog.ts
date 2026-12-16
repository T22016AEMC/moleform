// 方法目錄（任務 P8-20）：使用者看得到的所有算法說明只有 src/data/method_catalog.json 這一份。
// 「計算方法」頁、結果頁點數字的說明、測試都讀這裡。純函式，Node 即可測試；不計算任何化學量。
// ± 的數字不放在目錄裡：目錄的 pm 欄只指向校準結果檔（descriptor_test_errors.csv、pka_test_errors.csv）的列，這裡讀檔取值，重新校準後自動跟著變。
import catalogJson from '../../data/method_catalog.json';
import errorsCsv from '../../data/descriptor_test_errors.csv?raw';
import pkaErrorsCsv from '../../data/pka_test_errors.csv?raw';
import { parseCsv } from '../data/csv';

/** 目錄的分類（與結果頁八類相同） */
export type MethodCategory = 'composition' | 'solvent' | 'thermal' | 'reaction' | 'density' | 'mechanical' | 'electrical' | 'descriptor';

export interface ErrorRowRef {
  /** descriptor_test_errors.csv 的「對象」「物性」「變體」 */
  t: string;
  p: string;
  v: string;
  /** 這一列的白話分類（例如「估算值小於 4」）；只有一列時可省略 */
  label?: string;
}

export type PmRef =
  | { source: 'test_errors'; rows: ErrorRowRef[] }
  | { source: 'pka_errors'; methods: string[] }
  | { source: 'propagated'; from: string[]; note: string }
  | { source: 'none'; why: string };

export interface EngineKey {
  /** 物性代號（引擎回傳的 method 屬於哪個物性） */
  p: string;
  /** 引擎的 method 值 */
  k: string;
  /** 只對小分子（small）或聚合物（polymer）；省略＝不分 */
  size?: 'small' | 'polymer';
}

export interface MethodEntry {
  id: string;
  cat: MethodCategory;
  /** 物性名稱（白話） */
  prop: string;
  /** 方法名稱（20 字以內，照名稱詞表） */
  name: string;
  formula: string;
  /** 出處簡寫（一行用） */
  ref: string;
  /** 出處全文（書名或論文、頁碼、表號或式號） */
  source: string;
  /** docs/references/ 內的檔名（只供測試核對，不顯示） */
  files?: string[];
  /** 結果頁點數字時的一行限制 */
  limit: string;
  /** 適用範圍與限制 */
  scope: string;
  pm: PmRef;
  /** 同一物性有多個方法時的優先順序 */
  priority: string;
  engine?: EngineKey[];
}

interface CatalogFile {
  version: number;
  categories: { id: MethodCategory; title: string }[];
  methods: MethodEntry[];
}

const FILE = catalogJson as unknown as CatalogFile;

export const METHOD_CATEGORIES: readonly { id: MethodCategory; title: string }[] = FILE.categories;
export const METHODS: readonly MethodEntry[] = FILE.methods;

const BY_ID = new Map(METHODS.map((m) => [m.id, m]));

export const methodOf = (id: string | undefined): MethodEntry | undefined => (id === undefined ? undefined : BY_ID.get(id));

/** 方法名稱；id 不在目錄裡回傳空字串（不顯示內部代號） */
export const methodName = (id: string | undefined): string => methodOf(id)?.name ?? '';

/** 引擎的（物性代號、method 值、小分子或聚合物）→ 目錄的 id；對不上回傳 undefined */
export function idFor(prop: string, key: string, size?: 'small' | 'polymer'): string | undefined {
  let loose: string | undefined;
  for (const m of METHODS) {
    for (const e of m.engine ?? []) {
      if (e.p !== prop || e.k !== key) continue;
      if (e.size === undefined) loose ??= m.id;
      else if (e.size === size) return m.id;
    }
  }
  return loose;
}

// ---------- ± 的數字：從校準結果檔讀 ----------

export interface ErrorRow {
  label?: string;
  /** 平均絕對誤差 */
  value: number;
  unit: string;
  /** 檢驗筆數 */
  n: number;
  /** 檢驗方式（白話） */
  how: string;
}

type Table = Record<string, string>[];

function table(text: string): Table {
  const recs = parseCsv(text);
  const head = recs[0] ?? [];
  return recs.slice(1).map((r) => Object.fromEntries(head.map((h, i) => [h, r[i] ?? ''])));
}

const ERRORS = table(errorsCsv);
const PKA_ERRORS = table(pkaErrorsCsv);

/** descriptor_test_errors.csv 的一列（找不到回傳 undefined） */
export function errorRow(ref: ErrorRowRef): Record<string, string> | undefined {
  return ERRORS.find((r) => r['對象'] === ref.t && r['物性'] === ref.p && r['變體'] === ref.v);
}

/** 校準結果檔列出的檢驗方式（白話） */
function howOf(r: Record<string, string>): string {
  if (r['對象'] === 'joback') return '論文報告值（Joback & Reid 1987 Table VI）';
  if (r['係數來源'] === '書的方法') return '書的實測表上算得出的所有列';
  if (r['變體'] === 'girifalco-good') return '書 Table 8.6 液體 × Table 8.7 聚合物各用兩套式子比對';
  if (r['對象'] === 'polymer' && r['物性'] === 'dielectric_constant' && r['變體'] === 'rdkit') return '校準組的留一交叉驗證';
  return '檢驗組（事先固定的分組）';
}

/** 一個方法的 ± 列（從校準結果檔讀）；pm 不是指向檔案的參照時回傳空陣列 */
export function uncertaintyRows(m: MethodEntry): ErrorRow[] {
  const out: ErrorRow[] = [];
  if (m.pm.source === 'test_errors') {
    for (const ref of m.pm.rows) {
      const r = errorRow(ref);
      if (!r || r['平均絕對誤差'] === '') continue;
      out.push({ ...(ref.label ? { label: ref.label } : {}), value: Number(r['平均絕對誤差']), unit: r['單位'] ?? '', n: Number(r['檢驗筆數']), how: howOf(r) });
    }
  } else if (m.pm.source === 'pka_errors') {
    for (const method of m.pm.methods) {
      const r = PKA_ERRORS.find((x) => x['method'] === method);
      if (!r || r['mae'] === '') continue;
      out.push({ value: Number(r['mae']), unit: '', n: Number(r['n_computed']), how: '書中實驗 pKa 的比對' });
    }
  }
  return out;
}

/** 只有一列 ± 的方法：回傳數字（結果頁的 ± 用；有多列或沒有時回傳 null） */
export function singlePm(id: string | undefined): number | null {
  const m = methodOf(id);
  if (!m) return null;
  const rows = uncertaintyRows(m);
  return rows.length === 1 ? rows[0].value : null;
}

const fmt = (v: number): string => String(Number(v.toPrecision(3)));
const withUnit = (v: number, unit: string): string => `${fmt(v)}${unit ? ` ${unit}` : ''}`;

/** 一行的 ± 文字：只有一列 → 「± 21 K」；多列同單位 → 「± 0.34～3.7」；其餘 → 「± 依情況不同」；沒有 → 「—」 */
export function pmLine(m: MethodEntry): string {
  const rows = uncertaintyRows(m);
  if (rows.length === 0) return m.pm.source === 'propagated' ? '由成分誤差傳遞' : '—';
  const unit = rows[0].unit;
  if (rows.length === 1) return `± ${withUnit(rows[0].value, unit)}`;
  if (rows.every((r) => r.unit === unit)) {
    const vs = rows.map((r) => r.value);
    return `± ${fmt(Math.min(...vs))}～${withUnit(Math.max(...vs), unit)}`;
  }
  return '± 依情況不同';
}

/** 展開後的 ± 來源：每列「分類 ± 值（依 N 筆，檢驗方式）」；非檔案參照的寫原因 */
export function pmDetail(m: MethodEntry): string[] {
  const rows = uncertaintyRows(m);
  if (rows.length > 0) return rows.map((r) => `${r.label ? `${r.label}：` : ''}± ${withUnit(r.value, r.unit)}（平均絕對誤差，依 ${r.n} 筆；${r.how}）`);
  if (m.pm.source === 'propagated') return [`不另外檢驗；${m.pm.note}`];
  if (m.pm.source === 'none') return [m.pm.why];
  return ['校準結果檔沒有這一項的檢驗值'];
}

// ---------- 搜尋 ----------

/** 依物性名稱或方法名稱篩選（不分大小寫；空字串＝全部） */
export function searchMethods(query: string, list: readonly MethodEntry[] = METHODS): MethodEntry[] {
  const q = query.trim().toLowerCase();
  if (q === '') return [...list];
  return list.filter((m) => `${m.prop} ${m.name} ${m.ref}`.toLowerCase().includes(q));
}
