// 結果頁版面第二版（任務 P8-16，D77 補註）：最上方「配方物性」（五小段），下方「成分明細」（四組，預設收合；列是物性、欄是成分）。
// 純資料與純函式，Node 即可測試；只決定擺在哪裡，不計算任何化學量。
import type { Formulation } from '../../core/formulation/types';
import type { ResultItem } from './ResultList';
import { rowVisibility, statusWord, type RowVisibility, type StatusWord } from './vocabulary';

export type FormulaSection = 'thermal' | 'reaction' | 'solution' | 'film' | 'other';

/** 配方物性的五小段（依使用順序） */
/** 預設收合的小段（任務 P8-17） */
export const COLLAPSED_SECTIONS: readonly FormulaSection[] = ['other'];

export const FORMULA_SECTIONS: readonly (readonly [FormulaSection, string])[] = [
  ['thermal', '熱性質'],
  ['reaction', '反應'],
  ['solution', '溶液與塗佈'],
  ['film', '固化後膜'],
  // 任務 P8-17：反應判定移到「反應」第一列；其餘反應的中間結果收成預設收合的「反應細節」
  ['other', '反應細節'],
];

export type DetailGroup = 'coating' | 'thermal' | 'solvent' | 'site' | 'other';

/** 塗佈預測（任務 P11-1）：列是項目、欄是底材；結果頁放在配方物性與成分明細之間，匯出時排在成分明細最前面 */
export const COATING_TITLE = '塗佈預測';

/** 成分明細的四組（預設收合），以及最前面的塗佈預測 */
export const DETAIL_GROUPS: readonly (readonly [DetailGroup, string])[] = [
  ['coating', COATING_TITLE],
  ['thermal', '熱性質'],
  ['solvent', '溶劑與溶解'],
  ['site', '反應位點'],
  ['other', '其他'],
];

/**
 * 每個配方層級結果放在哪一段（報告的對照表也用這份）。order 是段內順序。
 * 沒列在這裡的配方層級結果一律放「其他」。
 */
export const FORMULA_PLACEMENT: Readonly<Record<string, { section: FormulaSection; order: number; label: string }>> = {
  'tg0': { section: 'thermal', order: 10, label: '固化前 Tg' },
  'cure-tg': { section: 'thermal', order: 20, label: '完全固化 Tg' },
  'tginf-td': { section: 'thermal', order: 40, label: '完全固化 Tg 與分解溫度比較' },
  // 任務 P8-44 C3：固化後（環氧網路）的分解溫度；只在環氧參與反應且占固體 ≥ 20 wt% 時有這一行
  'td-cured': { section: 'thermal', order: 45, label: '分解溫度（固化後，環氧網路）' },
  'verdict': { section: 'reaction', order: 0, label: '反應判定' },
  // 任務 P8-39：交聯起始溫度排在反應判定之後
  'onset': { section: 'reaction', order: 5, label: '交聯起始溫度（約 5 % 反應）' },
  // 任務 P8-45：硬化動力學四列接在起始溫度之後；「在 X °C 最多反應到多少」併入硬化後反應程度的說明；「反應達 95 % 約需 X °C」併入起始溫度的說明
  'cure-conv': { section: 'reaction', order: 5.2, label: '硬化後反應程度' },
  'cure-gel': { section: 'reaction', order: 5.3, label: '凝膠時間' },
  'cure-tg-after': { section: 'reaction', order: 5.4, label: '烤完 Tg' },
  'cure-t95': { section: 'reaction', order: 5.5, label: '反應到 95 % 約需' },
  'gel': { section: 'reaction', order: 10, label: '凝膠點轉化率' },
  'xlink': { section: 'reaction', order: 20, label: '交聯密度' },
  'mc': { section: 'reaction', order: 30, label: '網目分子量（Mc）' },
  'excess': { section: 'reaction', order: 40, label: '過量百分比' },
  'res-a': { section: 'reaction', order: 50, label: '完全反應後殘留' },
  'res-b': { section: 'reaction', order: 51, label: '完全反應後殘留' },
  'solubility': { section: 'solution', order: 10, label: '溶解性' },
  'sc-all': { section: 'solution', order: 20, label: '固含量' },
  'sc-ex': { section: 'solution', order: 21, label: '固含量（扣除揮發／分解成分）' },
  'liquid-vol': { section: 'solution', order: 30, label: 'Liquid 體積比' },
  // 任務 P8-36：溶液黏度是這一類最顯眼的物性，排在最前面（溶解性之前）；純溶劑黏度在其後；濃溶液黏度（選填）另列
  'solution-viscosity': { section: 'solution', order: 5, label: '溶液黏度（25 °C）' },
  'solvent-viscosity': { section: 'solution', order: 35, label: '純溶劑黏度（25 °C）' },
  'solution-viscosity-conc': { section: 'solution', order: 40, label: '溶液黏度（濃溶液）' },
  'solution-surface': { section: 'solution', order: 50, label: '溶液表面張力' },
  // 任務 P8-41：表面張力梯度（溫度、濃度）
  'surface-gradient-temp': { section: 'solution', order: 52, label: '表面張力溫度梯度（dγ/dT）' },
  'surface-gradient-conc': { section: 'solution', order: 53, label: '表面張力濃度梯度' },
  'wetting': { section: 'solution', order: 60, label: '潤濕' },
  'mix-density': { section: 'film', order: 10, label: '混合密度' },
  'mix-eps': { section: 'film', order: 20, label: '混合介電常數' },
  'mix-cte': { section: 'film', order: 30, label: '線膨脹係數 CTE' },
  'shrinkage': { section: 'film', order: 40, label: '固化收縮' },
  'mix-moisture': { section: 'film', order: 50, label: '吸濕量' },
  'ratio': { section: 'other', order: 20, label: '反應官能基比' },
  'limiting': { section: 'other', order: 21, label: '限量官能基' },
  'max-bonds': { section: 'other', order: 30, label: '最多可形成的鍵數' },
  'bonds': { section: 'other', order: 31, label: '已形成的鍵數' },
  'sol': { section: 'other', order: 32, label: '未連入網路的比例（溶膠分率）' },
  'junctions': { section: 'other', order: 33, label: '連入網路的分子數' },
  'rxn-pair': { section: 'other', order: 10, label: '反應配對' },
  'rule-temp': { section: 'other', order: 40, label: '文獻反應溫度' },
  'target': { section: 'other', order: 60, label: '目標固含量所需的溶劑' },
};

/** 一列配方物性 */
export interface FormulaEntry {
  /** FORMULA_PLACEMENT 的鍵；同一鍵可有多列（例如每個聚合物一列），以 sub 排序 */
  place: string;
  sub?: number;
  item: ResultItem;
}

/** 一格成分明細 */
export interface DetailEntry {
  group: DetailGroup;
  /** 同組內的表格（'main'＝列是物性、欄是成分；其他為矩陣，例如溶解性） */
  table: string;
  tableTitle?: string;
  tableOrder?: number;
  row: string;
  rowOrder: number;
  /** 欄的 id 與名稱 */
  col: string;
  colLabel: string;
  colOrder: number;
  item: ResultItem;
}

export interface ResultsBundle {
  formula?: FormulaEntry[];
  detail?: DetailEntry[];
}

/** 一格的顯示方式（沿用 P8-9 的規則：不適用不顯示、選用沒填不顯示、算不出預設隱藏） */
export function cellKind(item: ResultItem): { word: StatusWord; vis: RowVisibility } {
  const missing = item.value === null;
  const word = statusWord(item.status, missing, item.reason);
  return { word, vis: rowVisibility(word, missing, item.optional, item.reason) };
}

export interface FormulaRowModel {
  key: string;
  label: string;
  item: ResultItem;
  word: StatusWord;
  vis: RowVisibility;
}

/**
 * 任務 P8-53：固化後密度（只改顯示）。同時有「混合密度」與「固化收縮」而且兩者都有值時，混合密度那一列改成「固化後密度」＝
 * 混合密度 ÷（1 − 收縮率/100），± 依同一倍數換算，說明最前面加一行固化前的值。其他情況照舊。已發布的 mix-density 列不變（優化頁還在用）。
 */
export function withCuredDensity(entries: readonly FormulaEntry[]): FormulaEntry[] {
  const d = entries.find((e) => e.place === 'mix-density');
  const s = entries.find((e) => e.place === 'shrinkage');
  if (!d || !s || d.item.value === null || s.item.value === null || d.item.range) return [...entries];
  const rho = Number(d.item.value);
  const pct = Number(s.item.value);
  if (!Number.isFinite(rho) || !Number.isFinite(pct) || pct >= 100) return [...entries];
  const k = 1 / (1 - pct / 100);
  const pm = d.item.pm !== undefined ? Number(d.item.pm) : NaN;
  const item: ResultItem = {
    ...d.item,
    label: '固化後密度',
    value: String(Number((rho * k).toPrecision(6))),
    ...(Number.isFinite(pm) ? { pm: String(Number((pm * k).toPrecision(3))) } : {}),
    details: [`固化前混合密度 ${String(Number(rho.toPrecision(6)))} ${d.item.unit ?? 'g/cm³'}；固化收縮 ${String(Number(pct.toPrecision(3)))} %`, ...(d.item.details ?? [])],
  };
  return entries.map((e) => (e === d ? { ...e, item } : e));
}

/** 配方物性：依段落與順序排好；每段只留要顯示的列，另回傳隱藏的「算不出」與「選用沒填」列數 */
export function formulaModel(entries: readonly FormulaEntry[]): { sections: { id: FormulaSection; title: string; rows: FormulaRowModel[] }[]; missing: FormulaRowModel[]; optional: number } {
  const all = entries
    .map((e) => {
      const p = FORMULA_PLACEMENT[e.place] ?? { section: 'other' as const, order: 999, label: e.item.label };
      return { e, p, ...cellKind(e.item) };
    })
    .sort((a, b) => a.p.order - b.p.order || (a.e.sub ?? 0) - (b.e.sub ?? 0));
  const missing: FormulaRowModel[] = [];
  let optional = 0;
  const sections = FORMULA_SECTIONS.map(([id, title]) => ({
    id,
    title,
    rows: all
      .filter((x) => x.p.section === id)
      .flatMap((x) => {
        const row = { key: x.e.item.key, label: x.e.item.label, item: x.e.item, word: x.word, vis: x.vis };
        if (x.vis === 'na') return [];
        if (x.vis === 'optional') {
          optional += 1;
          return [];
        }
        if (x.vis === 'missing') {
          missing.push(row);
          return [];
        }
        return [row];
      }),
  }));
  return { sections, missing, optional };
}

export interface DetailTableModel {
  id: string;
  title?: string;
  cols: { id: string; label: string }[];
  rows: { label: string; cells: Record<string, ResultItem | undefined>; hidden: 'missing' | null }[];
}

/**
 * 成分明細的一組 → 表格：列是物性、欄是成分（或矩陣的欄）。
 * 整列都不適用 → 不畫；整列沒有可顯示的值（只有缺值、選用沒填）→ 標為 hidden（預設隱藏，可展開）。
 */
export function detailTables(entries: readonly DetailEntry[], group: DetailGroup): DetailTableModel[] {
  const mine = entries.filter((e) => e.group === group);
  const tables = new Map<string, { order: number; title?: string; list: DetailEntry[] }>();
  for (const e of mine) {
    const t = tables.get(e.table) ?? { order: e.tableOrder ?? (e.table === 'main' ? 0 : 100), title: e.tableTitle, list: [] };
    t.list.push(e);
    if (e.tableTitle) t.title = e.tableTitle;
    tables.set(e.table, t);
  }
  return [...tables.entries()]
    .sort((a, b) => a[1].order - b[1].order)
    .map(([id, t]) => {
      const cols = new Map<string, { label: string; order: number }>();
      for (const e of t.list) if (!cols.has(e.col)) cols.set(e.col, { label: e.colLabel, order: e.colOrder });
      const colList = [...cols.entries()].sort((a, b) => a[1].order - b[1].order).map(([cid, c]) => ({ id: cid, label: c.label }));
      const rows = new Map<string, { order: number; cells: Record<string, ResultItem | undefined> }>();
      for (const e of t.list) {
        const r = rows.get(e.row) ?? { order: e.rowOrder, cells: {} };
        r.cells[e.col] = e.item;
        r.order = Math.min(r.order, e.rowOrder);
        rows.set(e.row, r);
      }
      const rowList = [...rows.entries()]
        .sort((a, b) => a[1].order - b[1].order)
        .flatMap(([label, r]) => {
          const kinds = Object.values(r.cells).filter((x): x is ResultItem => !!x).map((x) => cellKind(x).vis);
          if (kinds.every((k) => k === 'na')) return [];
          const hidden: 'missing' | null = kinds.some((k) => k === 'show') ? null : 'missing';
          if (hidden && kinds.every((k) => k === 'na' || k === 'optional')) return [];
          return [{ label, cells: r.cells, hidden }];
        });
      // 整欄都不適用（或沒有格子）的成分不畫，避免一整欄「—」
      const usedCols = colList.filter((c) => rowList.some((r) => r.cells[c.id] && cellKind(r.cells[c.id] as ResultItem).vis !== 'na'));
      return { id, ...(t.title ? { title: t.title } : {}), cols: usedCols, rows: rowList };
    })
    .filter((t) => t.rows.length > 0);
}

/** 物性名稱「性質— 成分名」→ 列名「性質」（舊卡片的名稱格式） */
export function rowLabelOf(label: string): string {
  const i = label.lastIndexOf('— ');
  return i > 0 ? label.slice(0, i).trim() : label;
}

/** 成分明細的欄：配方所有成分（固體區在前），依配方順序 */
export function componentCols(formulation: Pick<Formulation, 'solid' | 'liquid'> | null): Map<string, { label: string; order: number }> {
  const list = formulation ? [...formulation.solid.components, ...formulation.liquid.components] : [];
  return new Map(list.map((c, i) => [c.id, { label: c.name.trim() === '' ? '（未命名）' : c.name, order: i }]));
}

/** 一個成分欄的一格（主表：列是物性、欄是成分） */
export function mainCell(group: DetailGroup, cols: Map<string, { label: string; order: number }>, colId: string, row: string, rowOrder: number, item: ResultItem): DetailEntry | null {
  const c = cols.get(colId);
  if (!c) return null;
  return { group, table: 'main', row, rowOrder, col: colId, colLabel: c.label, colOrder: c.order, item };
}
