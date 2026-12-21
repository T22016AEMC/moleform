// 資料庫頁「溶劑」「堆積係數 k」分頁的資料整理（任務 P8-28 第 9～11 點）。
// 只做資料搬運：直接讀現有資料表（solvents.csv、packing_coefficient_k.csv 與結構附表），不複製、不改值、不計算物性。
// 溶劑每個性質取最接近 25 °C 的一列（與「從溶劑資料表選取」、引擎相同的規則，pickNearest）。
import { PACKING_K_ROWS, type PackingKRow } from './packingCoefficientK';
import { referenceChoices } from './packingCoefficientKSmiles';
import { pickNearest } from './solventOptions';
import { WATER_MISCIBILITY_VALUES, type SolventRow, type WaterMiscibility } from './types';

export type { WaterMiscibility };

/** 溶劑表中一個性質的取值（含單位、溫度與出處） */
export interface SolventValue {
  value: number;
  unit: string;
  temperatureC: number | null;
  row: SolventRow;
}

export interface SolventSummary {
  id: string;
  nameEn: string;
  nameZh: string;
  cas: string;
  smiles: string;
  boilingPoint: SolventValue | null;
  density: SolventValue | null;
  viscosity: SolventValue | null;
  surfaceTension: SolventValue | null;
  hspD: SolventValue | null;
  hspP: SolventValue | null;
  hspH: SolventValue | null;
  /** 與水互溶（water_miscibility，P8-32）；沒有這一列為 null */
  waterMiscibility: WaterMiscibility | null;
  /** 該溶劑所有列（展開時顯示完整欄位與出處） */
  rows: SolventRow[];
  pendingCount: number;
  approvedCount: number;
}

export const WATER_MISCIBILITY_TEXT: Record<WaterMiscibility, string> = { miscible: '互溶', partial: '部分互溶', immiscible: '不互溶' };

function pickWaterMiscibility(rows: readonly SolventRow[]): WaterMiscibility | null {
  const v = rows.find((r) => r.property === 'water_miscibility')?.value;
  return WATER_MISCIBILITY_VALUES.find((x) => x === v) ?? null;
}

/** 摘要列的審核狀態：有任何待審（pending）的列就視為待審 */
export const solventIsPending = (s: SolventSummary): boolean => s.pendingCount > 0;

export function solventReviewText(s: SolventSummary): string {
  const total = s.rows.length;
  return s.pendingCount === 0 ? `已審核（${total} 筆）` : `待審（${s.pendingCount}／${total} 筆）`;
}

function pick(rows: readonly SolventRow[], property: string): SolventValue | null {
  const found = pickNearest(rows.filter((r) => r.property === property && typeof r.value === 'number'));
  return found && typeof found.value === 'number' ? { value: found.value, unit: found.unit, temperatureC: found.temperature_c, row: found } : null;
}

/** 每個溶劑一列，順序同資料表中首次出現的順序 */
export function solventSummaries(rows: readonly SolventRow[]): SolventSummary[] {
  const byId = new Map<string, SolventRow[]>();
  for (const row of rows) {
    const list = byId.get(row.solvent_id);
    if (list) list.push(row);
    else byId.set(row.solvent_id, [row]);
  }
  return [...byId].map(([id, list]) => ({
    id,
    nameEn: list[0].name_en,
    nameZh: list[0].name_zh,
    cas: list[0].cas,
    smiles: list[0].smiles,
    boilingPoint: pick(list, 'boiling_point'),
    density: pick(list, 'density'),
    viscosity: pick(list, 'viscosity'),
    surfaceTension: pick(list, 'surface_tension'),
    hspD: pick(list, 'hsp_d'),
    hspP: pick(list, 'hsp_p'),
    hspH: pick(list, 'hsp_h'),
    waterMiscibility: pickWaterMiscibility(list),
    rows: list,
    pendingCount: list.filter((r) => r.review_status === 'pending').length,
    approvedCount: list.filter((r) => r.review_status === 'approved').length,
  }));
}

/** 名稱搜尋（中文名、英文名、CAS；不分大小寫）與「只看待審」 */
export function filterSolvents(list: readonly SolventSummary[], query: string, pendingOnly: boolean): SolventSummary[] {
  const q = query.trim().toLowerCase();
  return list.filter((s) => (!pendingOnly || solventIsPending(s)) && (q === '' || [s.nameZh, s.nameEn, s.cas, s.id].some((t) => t.toLowerCase().includes(q))));
}

/** 數值＋單位＋溫度的顯示文字；沒有值回傳「—」。數字照資料表原樣（不四捨五入） */
export function solventValueText(v: SolventValue | null): string {
  if (!v) return '—';
  return `${v.value} ${v.unit}${v.temperatureC === null ? '' : `（${v.temperatureC} °C）`}`;
}

export interface PackingKTableRow {
  row: PackingKRow;
  /** 結構附表的 SMILES；留空表示結構有疑義（原因在 smilesNote） */
  smiles: string;
  smilesNote: string;
}

export function packingKTableRows(rows: readonly PackingKRow[] = PACKING_K_ROWS): PackingKTableRow[] {
  const choices = new Map(referenceChoices().map((c) => [c.row.id, c]));
  return rows.map((row) => ({ row, smiles: choices.get(row.id)?.smiles ?? '', smilesNote: choices.get(row.id)?.smilesNote ?? '' }));
}

/** 材料名稱搜尋（也比對結構類別） */
export function filterPackingK(list: readonly PackingKTableRow[], query: string): PackingKTableRow[] {
  const q = query.trim().toLowerCase();
  return q === '' ? [...list] : list.filter((r) => r.row.name.toLowerCase().includes(q) || r.row.category.toLowerCase().includes(q));
}
