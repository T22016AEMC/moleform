// 優化頁 B、C 的「套用」共用部分（任務 P8-31 共同規則第 3 點）：預覽（成分與比例改前、改後）、套用、復原。
// 套用＝把「改過的配方」換進配方頁的編輯狀態；沒有改的成分保留原本的列（逐欄不變）。復原＝換回套用前的整份編輯狀態（只保留一步）。
// 純資料與純函式，Node 即可測試。
import type { Formulation } from '../../core/formulation/types';
import { fromFormulation, toFormulation, UNIT_SUFFIX, type EditorState, type Row } from '../formulation/model';

/** 把改過的配方換成編輯狀態：Formulation 裡沒有改的成分沿用原本的列（用量文字、進階欄位都不動），改過的才由 fromFormulation 重建 */
export function mergeFormulation(prev: EditorState, next: Formulation): EditorState {
  const fresh = fromFormulation(next);
  const before = toFormulation(prev);
  const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
  const keep = (oldRows: readonly Row[], freshRows: readonly Row[], prevComps: readonly { id: string }[], nextComps: readonly unknown[]): Row[] =>
    freshRows.map((row, i) => {
      const old = oldRows.find((r) => r.id === row.id);
      const prevComp = prevComps.find((c) => c.id === row.id);
      return old && prevComp && same(prevComp, nextComps[i]) ? old : row;
    });
  return {
    ...prev,
    solidUnit: fresh.solidUnit,
    liquidUnit: fresh.liquidUnit,
    solidRows: keep(prev.solidRows, fresh.solidRows, before.solid.components, next.solid.components),
    liquidRows: keep(prev.liquidRows, fresh.liquidRows, before.liquid.components, next.liquid.components),
    solidTotalText: before.solidTotalG === next.solidTotalG ? prev.solidTotalText : fresh.solidTotalText,
    liquidTotalText: before.liquidTotalG === next.liquidTotalG ? prev.liquidTotalText : fresh.liquidTotalText,
    targetText: before.targetSolidContentPct === next.targetSolidContentPct ? prev.targetText : fresh.targetText,
    targetBasis: fresh.targetBasis,
    polymerMolBasis: fresh.polymerMolBasis,
  };
}

export interface ChangeRow {
  area: 'solid' | 'liquid';
  name: string;
  /** 改前與改後的「用量（單位）」＋共聚物組成；不在那一邊（新增或移除）寫「—」 */
  before: string;
  after: string;
  changed: boolean;
}

export interface ChangeNote {
  label: string;
  before: string;
  after: string;
}

export interface ChangeSummary {
  rows: ChangeRow[];
  /** 單位、總重、目標固含量等整體設定的改變（只列有改的） */
  notes: ChangeNote[];
}

const NONE = '—';

/** 共聚物組成的文字：「30 : 70 mol%」；均聚物寫「均聚物」並附結構 */
function composition(row: Row): string {
  if (!row.canonicalSmiles.includes('*')) return '';
  const e = row.polymerEdit;
  if (e?.extraUnits && e.extraUnits.length > 0) {
    const nums = [e.firstFractionText ?? '', ...e.extraUnits.map((u) => u.fractionText)].map((t) => (t.trim() === '' ? '?' : t.trim()));
    return `單元比例 ${nums.join(' : ')} ${e.fractionBasis === 'wt' ? 'wt%' : 'mol%'}`;
  }
  return `均聚物（${row.canonicalSmiles}）`;
}

const amountOf = (row: Row, unit: string): string => `${row.amountText.trim() === '' ? '（空白）' : row.amountText.trim()} ${UNIT_SUFFIX[unit] ?? unit}`;

const cell = (row: Row | undefined, unit: string): string => {
  if (!row) return NONE;
  const c = composition(row);
  return `${amountOf(row, unit)}${c ? `；${c}` : ''}`;
};

/** 套用前後的比較：每個成分一列（Solid 在前、Liquid 在後），整體設定另列 */
export function describeChange(prev: EditorState, next: EditorState): ChangeSummary {
  const rows: ChangeRow[] = [];
  for (const area of ['solid', 'liquid'] as const) {
    const a = area === 'solid' ? prev.solidRows : prev.liquidRows;
    const b = area === 'solid' ? next.solidRows : next.liquidRows;
    const ua = area === 'solid' ? prev.solidUnit : prev.liquidUnit;
    const ub = area === 'solid' ? next.solidUnit : next.liquidUnit;
    const ids = [...a.map((r) => r.id), ...b.filter((r) => !a.some((x) => x.id === r.id)).map((r) => r.id)];
    for (const id of ids) {
      const ra = a.find((r) => r.id === id);
      const rb = b.find((r) => r.id === id);
      const before = cell(ra, ua);
      const after = cell(rb, ub);
      rows.push({ area, name: (rb ?? ra)!.name.trim() || '（未命名）', before, after, changed: before !== after });
    }
  }
  const notes: ChangeNote[] = [];
  const add = (label: string, before: string, after: string) => {
    if (before !== after) notes.push({ label, before: before || NONE, after: after || NONE });
  };
  add('Solid 區單位', prev.solidUnit, next.solidUnit);
  add('Liquid 區單位', prev.liquidUnit, next.liquidUnit);
  add('Solid 總重（g）', prev.solidTotalText.trim(), next.solidTotalText.trim());
  add('Liquid 總重（g）', prev.liquidTotalText.trim(), next.liquidTotalText.trim());
  add('目標固含量（%）', prev.targetText.trim(), next.targetText.trim());
  return { rows, notes };
}

/** 套用後頁首的「已套用建議・復原」：只保留一步 */
export interface AppliedChange {
  /** 套用的內容（例如「溶劑改為 NMP」） */
  label: string;
  /** 套用前的整份編輯狀態（復原時整份換回） */
  before: EditorState;
  /** 套用後的編輯狀態；使用者之後又改了配方（目前狀態不是它）就不再提供復原，免得蓋掉使用者新改的內容 */
  after: EditorState;
}

export const canUndo = (applied: AppliedChange | null, current: EditorState): applied is AppliedChange => applied !== null && applied.after === current;
