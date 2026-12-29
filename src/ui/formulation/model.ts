// 配方畫面的編輯狀態與 Formulation 之間的轉換（任務 014）。數值輸入框保留使用者打的原始文字。
import { newId } from '../../core/library/library';
import { withoutEstimatedPdi } from '../../core/polymer/novolacMn';
import type { PolymerSpec } from '../../core/polymer/types';
import { editFromSpec, specFromEdit, type PolymerEdit } from '../polymer/model';
import { referenceChoice } from '../../core/data/packingCoefficientKSmiles';
import { checkField } from '../workbench/fieldRules';
import { isValidDensity, isValidPackingK, isValidTgC, type Component, type ReferencePolymer, type Formulation, type LiquidCategory, LiquidUnit, PolymerMolBasis, SolidCategory, SolidUnit, TargetBasis } from '../../core/formulation/types';

/** amountTouched：使用者輸入過或離開過用量欄位（只在畫面使用，不存進配方）；在那之前空白用量不顯示錯誤 */
export type Row = Omit<Component, 'amount' | 'polymer' | 'density' | 'packingK' | 'referencePolymer'> & {
  amountText: string;
  /** 使用者輸入的密度（g/cm³）原始文字；空白＝沒有填（P7-4a） */
  densityText?: string;
  /** 使用者輸入的堆積係數 k 原始文字；空白＝沒有填（任務 P8-3） */
  packingKText?: string;
  /** 參考聚合物 A 的輸入（任務 P8-3）：名稱、SMILES、Tg（°C）文字、堆積係數 k 文字；全部空白＝沒有填 */
  refEdit?: RefEdit;
  amountTouched?: boolean;
  /** 聚合物的 Mw／Mn／DP 與 PDI 輸入（含 `*` 的成分才會用到）；存檔時轉成 Component.polymer */
  polymerEdit?: PolymerEdit;
};

export interface RefEdit {
  /** 從 k／Tg 表選的材料 id（任務 P8-4）；沒有或空白＝手動輸入 */
  tableId?: string;
  name: string;
  smiles: string;
  tgText: string;
  packingKText: string;
}

/** 尚未填用量（空白且還沒輸入過、沒離開過欄位）的成分編號 */
export function pendingAmountIds(rows: readonly Row[]): Set<string> {
  return new Set(rows.filter((r) => r.amountText.trim() === '' && !r.amountTouched).map((r) => r.id));
}

/**
 * 濾掉「尚未填用量」成分的數值錯誤（其他錯誤照常顯示）。
 * 任務 P9-2：componentCount 為 0（兩區都沒有成分）時什麼都不顯示——空白的配方頁不該出現紅字；檢查函式本身不變，有一個成分就全部照舊。
 */
export function visibleIssues<T extends { code: string; componentId?: string }>(issues: readonly T[], pending: ReadonlySet<string>, componentCount?: number): T[] {
  if (componentCount === 0) return [];
  return issues.filter((i) => !(i.code === 'INVALID_AMOUNT' && i.componentId !== undefined && pending.has(i.componentId)));
}

export interface EditorState {
  name: string;
  solidUnit: SolidUnit;
  liquidUnit: LiquidUnit;
  solidRows: Row[];
  liquidRows: Row[];
  solidTotalText: string;
  liquidTotalText: string;
  targetText: string;
  /** 目標固含量對應的 Solid Content（D49）；只有 Solid 區有勾「揮發／分解」的成分時才有作用 */
  targetBasis: TargetBasis;
  /** 聚合物 mol% 的基準（D46）：整條鏈（預設）或重複單元 */
  polymerMolBasis: PolymerMolBasis;
}

export const emptyState = (): EditorState => ({
  name: '',
  solidUnit: 'g',
  liquidUnit: 'g',
  solidRows: [],
  liquidRows: [],
  solidTotalText: '',
  liquidTotalText: '',
  targetText: '',
  targetBasis: 'all',
  polymerMolBasis: 'chain',
});

/** 空白或無法解析的文字變成 NaN，由換算核心指出「數值無效」 */
export function parseNumberText(text: string): number {
  const trimmed = text.trim();
  if (trimmed === '') return Number.NaN;
  const value = Number(trimmed);
  return Number.isFinite(value) ? value : Number.NaN;
}

/** 選填欄位：空白＝沒有填；填了但不是數字＝NaN（核心會報錯） */
const optional = (text: string): number | undefined => (text.trim() === '' ? undefined : parseNumberText(text));

/** 使用目標固含量時，Liquid 用量改由程式計算；欄位只填溶劑間的相對比例，空白視為 1 */
/** Solid 區有任何成分勾了「揮發／分解」（目標固含量才需要選基準） */
export const hasVolatileRow = (state: Pick<EditorState, 'solidRows'>) => state.solidRows.some((r) => r.volatileFlag === true);

export const targetActive = (state: Pick<EditorState, 'targetText'>) => state.targetText.trim() !== '';

function toComponent(row: Row, blankAmount?: number): Component {
  const { amountText, amountTouched: _touched, polymerEdit, densityText, densitySource, packingKText, refEdit, ...rest } = row;
  const polymer = polymerEdit && rest.canonicalSmiles.includes('*') ? specFromEdit(polymerEdit, rest.canonicalSmiles) : null;
  const amount = blankAmount !== undefined && amountText.trim() === '' ? blankAmount : parseNumberText(amountText);
  const density = parseNumberText(densityText ?? '');
  const packingK = parseNumberText(packingKText ?? '');
  const referencePolymer = refFromEdit(refEdit);
  return {
    ...rest,
    amount,
    ...(polymer ? { polymer } : {}),
    // 無效的密度不寫入（畫面以 densityProblem 顯示錯誤），避免把非正數送進計算或存檔
    ...(isValidDensity(density) ? { density } : {}),
    ...(densitySource && densitySource.trim() !== '' ? { densitySource } : {}),
    // 堆積係數 k 與參考聚合物 A（任務 P8-3）：無效值不寫入（畫面以 packingKProblem／refProblem 顯示錯誤）
    ...(isValidPackingK(packingK) ? { packingK } : {}),
    ...(referencePolymer ? { referencePolymer } : {}),
  };
}

/** 參考聚合物 A 的輸入 → ReferencePolymer；全部空白回傳 null；無效的數字欄位不寫入 */
export function refFromEdit(edit: RefEdit | undefined): ReferencePolymer | null {
  if (!edit) return null;
  const ref: ReferencePolymer = {};
  // 任務 P8-4：從 k／Tg 表選的 A。欄位預先帶出表內值；只有與表內值不同的才存成使用者覆寫值
  const choice = edit.tableId ? referenceChoice(edit.tableId) : null;
  if (edit.tableId && choice) {
    ref.tableId = choice.row.id;
    ref.name = choice.row.name;
    const smiles = edit.smiles.trim();
    if (smiles !== '' && smiles !== choice.smiles) ref.smiles = smiles;
    const tg = parseNumberText(edit.tgText);
    if (isValidTgC(tg) && tg !== choice.singleTgC) ref.tgC = tg;
    const pk = parseNumberText(edit.packingKText);
    if (isValidPackingK(pk) && pk !== choice.row.packingK) ref.packingK = pk;
    return ref;
  }
  if (edit.name.trim() !== '') ref.name = edit.name.trim();
  if (edit.smiles.trim() !== '') ref.smiles = edit.smiles.trim();
  const tgC = parseNumberText(edit.tgText);
  if (isValidTgC(tgC)) ref.tgC = tgC;
  const k = parseNumberText(edit.packingKText);
  if (isValidPackingK(k)) ref.packingK = k;
  return Object.keys(ref).length > 0 ? ref : null;
}

/** 選了 k／Tg 表的某一列時，欄位預先帶出的值（Tg 是範圍或空白時留空，畫面另顯示原文） */
export function refEditForChoice(id: string, override: ReferencePolymer = {}): RefEdit {
  const choice = referenceChoice(id);
  if (!choice) return { tableId: id, name: override.name ?? '', smiles: override.smiles ?? '', tgText: textOf(override.tgC), packingKText: textOf(override.packingK) };
  return {
    tableId: id,
    name: choice.row.name,
    smiles: override.smiles ?? choice.smiles,
    tgText: textOf(override.tgC ?? choice.singleTgC ?? undefined),
    packingKText: override.packingK !== undefined ? textOf(override.packingK) : choice.row.packingKText,
  };
}

function editFromRef(ref: ReferencePolymer | undefined): RefEdit | undefined {
  if (!ref) return undefined;
  if (ref.tableId) return refEditForChoice(ref.tableId, ref);
  return { name: ref.name ?? '', smiles: ref.smiles ?? '', tgText: textOf(ref.tgC), packingKText: textOf(ref.packingK) };
}

/** 堆積係數 k 欄位的錯誤說明；空白或有效回傳 null */
export function packingKProblem(text: string | undefined): string | null {
  if (text === undefined || text.trim() === '') return null;
  return isValidPackingK(parseNumberText(text)) ? null : '堆積係數 k 必須是 0 與 1 之間的數字';
}

/** 參考聚合物 A 的 Tg 欄位錯誤說明；空白或有效回傳 null */
export function refTgProblem(text: string | undefined): string | null {
  if (text === undefined || text.trim() === '') return null;
  return isValidTgC(parseNumberText(text)) ? checkField('refTg', text) : 'Tg 必須是高於絕對零度的數字（°C）';
}

/** 密度欄位的錯誤說明；空白或有效回傳 null */
export function densityProblem(text: string | undefined): string | null {
  if (text === undefined || text.trim() === '') return null;
  return isValidDensity(parseNumberText(text)) ? checkField('density', text) : '密度必須是大於 0 的數字（g/cm³）';
}

export function toFormulation(state: EditorState): Formulation {
  const f: Formulation = {
    schemaVersion: 1,
    name: state.name,
    solid: { unit: state.solidUnit, components: state.solidRows.map((r) => toComponent(r)) as Formulation['solid']['components'] },
    liquid: { unit: state.liquidUnit, components: state.liquidRows.map((r) => toComponent(r, targetActive(state) ? 1 : undefined)) as Formulation['liquid']['components'] },
  };
  const solidTotal = optional(state.solidTotalText);
  const liquidTotal = optional(state.liquidTotalText);
  const target = optional(state.targetText);
  if (solidTotal !== undefined) f.solidTotalG = solidTotal;
  if (liquidTotal !== undefined) f.liquidTotalG = liquidTotal;
  if (target !== undefined) f.targetSolidContentPct = target;
  if (targetActive(state) && state.targetBasis === 'excludingVolatile' && hasVolatileRow(state)) f.targetSolidContentBasis = 'excludingVolatile';
  if (targetActive(state)) f.liquidFromTarget = true; // 記錄使用目標固含量；清空目標就回到手動輸入
  if (state.polymerMolBasis === 'unit') f.polymerMolBasis = 'unit'; // 預設（整條鏈）不寫入，舊檔與新檔一致
  return f;
}

const textOf = (value: number | undefined) => (value === undefined || Number.isNaN(value) ? '' : String(value));

function toRow(component: Component): Row {
  const { amount, polymer, density, packingK, referencePolymer, ...rest } = component;
  const refEdit = editFromRef(referencePolymer);
  return {
    ...rest,
    amountText: textOf(amount),
    ...(density !== undefined ? { densityText: textOf(density) } : {}),
    ...(packingK !== undefined ? { packingKText: textOf(packingK) } : {}),
    ...(refEdit ? { refEdit } : {}),
    ...(polymer ? { polymerEdit: editFromSpec(withoutEstimatedPdi(polymer)) } : {}), // 任務 P8-42：程式補的 PDI 不寫回編輯狀態
  };
}

export function fromFormulation(f: Formulation): EditorState {
  return {
    name: f.name,
    solidUnit: f.solid.unit,
    liquidUnit: f.liquid.unit,
    solidRows: f.solid.components.map(toRow),
    liquidRows: f.liquid.components.map(toRow),
    solidTotalText: textOf(f.solidTotalG),
    liquidTotalText: textOf(f.liquidTotalG),
    targetText: textOf(f.targetSolidContentPct),
    targetBasis: f.targetSolidContentBasis ?? 'all',
    polymerMolBasis: f.polymerMolBasis ?? 'chain',
  };
}

export function newRow(
  area: 'solid' | 'liquid',
  input: { name: string; canonicalSmiles: string; molfile?: string; compoundId?: string; polymer?: PolymerSpec },
): Row {
  const category: SolidCategory | LiquidCategory = area === 'solid' ? 'Small Molecule' : 'Solvent';
  return {
    id: newId(),
    name: input.name,
    canonicalSmiles: input.canonicalSmiles,
    category,
    amountText: '',
    ...(area === 'solid' ? { isResin: false, volatileFlag: false } : {}),
    ...(input.molfile ? { molfile: input.molfile } : {}),
    ...(input.compoundId ? { compoundId: input.compoundId } : {}),
    // 含連接點的成分都附 Mw／Mn／DP 與 PDI 輸入欄（來自化合物庫或「分子工具」分頁時帶入已填的值）
    ...(input.canonicalSmiles.includes('*') ? { polymerEdit: editFromSpec(input.polymer) } : {}),
  };
}

export const SOLID_UNIT_OPTIONS: { value: SolidUnit; label: string }[] = [
  { value: 'g', label: 'g' },
  { value: 'parts', label: '重量份' },
  { value: 'wt', label: 'wt%' },
  { value: 'mol', label: 'mol%' },
  { value: 'phr', label: 'phr' },
];
export const LIQUID_UNIT_OPTIONS: { value: LiquidUnit; label: string }[] = [
  { value: 'g', label: 'g' },
  { value: 'parts', label: '重量份' },
  { value: 'wt', label: 'wt%' },
  { value: 'mol', label: 'mol%' },
  { value: 'vol', label: 'vol%' },
];

/** 輸入框內的單位標示 */
export const UNIT_SUFFIX: Record<string, string> = { g: 'g', parts: '份', wt: 'wt%', mol: 'mol%', phr: 'phr', vol: 'vol%' };
