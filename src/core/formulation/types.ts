// 配方的資料模型與換算結果型別（任務 013，Phase 3）。純 TypeScript，不可引用 React。
// 分子量由呼叫端（RDKit）算好後傳入，只用於計算，不放進任何結果型別（D09）。
import type { PolymerSpec } from '../polymer/types';
import type { CalcResult } from '../result';

export const FORMULATION_SCHEMA_VERSION = 1;

export const SOLID_CATEGORIES = [
  'Resin',
  'Crosslinker',
  'Catalyst/Initiator',
  'Small Molecule',
  'Surfactant',
  'Additive',
  'Other',
] as const; // D26
export const LIQUID_CATEGORIES = ['Solvent', 'Co-solvent', 'Other Liquid'] as const;

export type SolidCategory = (typeof SOLID_CATEGORIES)[number];
export type LiquidCategory = (typeof LIQUID_CATEGORIES)[number];

/** g、parts（重量份）、wt（wt%）、mol（mol%）、phr（僅 Solid）、vol（vol%，僅 Liquid，本階段不支援） */
export type SolidUnit = 'g' | 'parts' | 'wt' | 'mol' | 'phr';
export type LiquidUnit = 'g' | 'parts' | 'wt' | 'mol' | 'vol';
export type AreaName = 'solid' | 'liquid';

export interface Component<Category extends string = string> {
  id: string;
  name: string;
  /** RDKit canonical SMILES；含 `*` 表示聚合物重複單元 */
  canonicalSmiles: string;
  category: Category;
  /** 依該區單位的數值（NaN 或非有限值視為輸入錯誤） */
  amount: number;
  /** 僅 Solid：是否計入 phr 的樹脂（使用者勾選，D37） */
  isResin?: boolean;
  /** 僅 Solid：是否在指定條件下揮發或分解 */
  volatileFlag?: boolean;
  /** 若來自「化合物庫」 */
  compoundId?: string;
  /** 使用者畫的 2D Molfile（若有）；讓配方檔不依賴化合物庫也能完整還原 */
  molfile?: string;
  /**
   * 均聚物設定（任務 015、019，D42、D47）：canonicalSmiles 是含兩個連接點的重複單元，Mw、Mn 或 DP 擇一，PDI 選填。
   * 聚合物的 mol% 依 Formulation.polymerMolBasis 換算（D46）：整條鏈以 Mn 計，重複單元以 M_unit 計。
   */
  polymer?: PolymerSpec;
  /**
   * 使用者輸入的密度（g/cm³，選填；P7-4a）：文獻或供應商資料，不是實測 DSC 值（D02），結果中標「使用者輸入」。
   * 聚合物有預測密度時沿用預測；小分子或預測缺值時才使用。舊檔沒有這兩個欄位，視為空。
   */
  density?: number;
  /** 密度來源（文字，選填） */
  densitySource?: string;
  /**
   * 使用者輸入的堆積係數 k（0 < k < 1，選填；任務 P8-3，D61）：聚合物成分密度的第一順位（Vm = VvdW／k），
   * 也是 Bondi FFV 相對 Tg 的條件之一。舊檔沒有，視為空。
   */
  packingK?: number;
  /** Bondi FFV 相對 Tg（任務 038、D61）的參考聚合物 A（選填；任務 P8-3）。只在書的基團加成缺基團時使用 */
  referencePolymer?: ReferencePolymer;
  /**
   * 聚合物成分的 Tg 算法（任務 P8-5，使用者逐成分選）：'simple'＝簡易（書的基團加成，預設）、'relative'＝相對 Tg 法（D61，需參考材料 A）。
   * 舊檔沒有這個欄位，視為簡易；簡易不寫入（存檔與舊檔一致）。
   */
  tgChoice?: TgChoice;
  /**
   * 可結晶（任務 P8-10，D77 補註）：沒有＝自動（依書的結晶條件由結構判斷）；'yes'／'no' 由使用者指定，覆蓋自動判斷。用在：熔點 Tm。
   * 舊檔沒有這個欄位，視為自動；自動不寫入。
   */
  crystallizable?: Crystallizable;
  /**
   * 成分類型（任務 P8-17，D77 補註）：沒有＝自動（不含 * 的成分，同一種反應性官能基 ≥ 2 個且分子量 ≥ 250 g/mol 判為寡聚物）；
   * 'small'／'oligomer' 由使用者指定，覆蓋自動判斷。只對不含連接點 * 的成分有意義。舊檔沒有這個欄位，視為自動；自動不寫入。
   */
  componentKind?: ComponentKind;
  /**
   * 聚合物溶液黏度的選填材料數值（任務 P8-16：從分析設定移到成分設定的進階區；有文獻值才填，沒填就不算相關結果）。
   * 存使用者打的原文，計算時才轉成數字。K、a 不內建（MODELS）。舊檔沒有，視為空。
   */
  solutionViscosity?: PolymerSolutionInputs;
  /** 溶劑的 Andrade 參數（任務 P8-16：從分析設定移到成分設定的進階區，選填）。舊檔沒有，視為不輸入 */
  andrade?: AndradeInputs;
}

/** Mark–Houwink K、a（附來源、溶劑、溫度 °C）、含 B 項的 B（書式 9.38）、濃溶液的 K（書式 16.21）；全部是原文，可空白 */
export interface PolymerSolutionInputs {
  mhK: string;
  mhA: string;
  mhSource: string;
  mhSolvent: string;
  mhTemperature: string;
  b: string;
  concK: string;
}

/** 一種溶劑的 Andrade 參數（書式 16.15a）輸入方式：無／B 與 Eη／兩個溫度的黏度；原文 */
export interface AndradeInputs {
  mode: 'none' | 'be' | 'points';
  b: string;
  e: string;
  t1: string;
  v1: string;
  t2: string;
  v2: string;
}

export type Crystallizable = 'yes' | 'no';
/** 成分類型（任務 P8-17）：小分子／多官能反應性單體或樹脂（寡聚物路徑） */
export type ComponentKind = 'small' | 'oligomer';

export type TgChoice = 'simple' | 'relative';

/**
 * 參考聚合物 A：由使用者指定，程式不自行挑選。Tg 是錨點（D61：不屬於 D02 禁止的實驗輸入），不是本成分的實測值。
 * 名稱與 k 表「材料名稱」逐字相同時，k 與 Tg 可由 k 表帶出；輸入值優先。
 */
export interface ReferencePolymer {
  /** 從 k／Tg 表選的材料 id（任務 P8-4）；Tg、k、SMILES 由表帶出，下列欄位為使用者覆寫值。沒有＝手動輸入（P8-3） */
  tableId?: string;
  name?: string;
  /** A 的重複單元 SMILES（含 `*`） */
  smiles?: string;
  /** A 的 Tg（°C，錨點） */
  tgC?: number;
  /** A 的堆積係數 k（0 < k < 1） */
  packingK?: number;
}

/** 密度必須是正的有限數 */
export const isValidDensity = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value > 0;

/** 堆積係數 k 必須在 0 與 1 之間（任務 P8-3） */
export const isValidPackingK = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value > 0 && value < 1;

/** 參考聚合物 A 的 Tg（°C）必須高於絕對零度 */
export const isValidTgC = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value > -273.15;

export interface Area<Unit extends string, Category extends string> {
  /** 每一區使用同一種輸入單位（D36） */
  unit: Unit;
  components: Component<Category>[];
}

export interface Formulation {
  schemaVersion: 1;
  name: string;
  solid: Area<SolidUnit, SolidCategory>;
  liquid: Area<LiquidUnit, LiquidCategory>;
  /** Solid 總重（g） */
  solidTotalG?: number;
  /** Liquid 總重（g） */
  liquidTotalG?: number;
  /** 目標 Solid Content（%），0 < 值 < 100 */
  targetSolidContentPct?: number;
  /** 聚合物 mol% 的基準（D46）：chain＝整條鏈（預設）、unit＝重複單元；省略視為 chain */
  polymerMolBasis?: PolymerMolBasis;
  /**
   * 使用目標固含量（targetSolidContentPct）自動計算 Liquid 用量（任務 020 後續）：Liquid 區各成分的 amount 只是溶劑間的相對比例
   * （只有一種溶劑時忽略），實際用量由 Solid 質量與目標計算。省略（舊檔）＝照原本規則，Liquid 用量由使用者填寫。
   */
  liquidFromTarget?: boolean;
  /** 目標固含量對應的 Solid Content（D49）：all＝全部（預設）、excludingVolatile＝扣除標記為揮發／分解的成分；舊檔省略視為 all */
  targetSolidContentBasis?: TargetBasis;
}

export type TargetBasis = 'all' | 'excludingVolatile';

/** 聚合物 mol% 的基準：chain＝莫耳數 = 質量 ÷ Mn；unit＝莫耳數 = 質量 ÷ 重複單元分子量（D46） */
export type PolymerMolBasis = 'chain' | 'unit';

export const POLYMER_MOL_NOTE: Record<PolymerMolBasis, string> = {
  chain: '聚合物 mol% 以整條鏈（Mn）計',
  unit: '聚合物 mol% 以重複單元計',
};

/**
 * 呼叫端傳入：成分 id → 每分子質量（g/mol）。小分子為平均分子量；聚合物為 Mn（每條鏈）。
 * 聚合物以重複單元計 mol% 時，另由 ComputeOptions.unitWeights 傳入重複單元分子量。
 */
export type MolecularWeights = Readonly<Record<string, number | undefined>>;

export interface ComputeOptions {
  /** 聚合物（含 `*`）成分 id → 重複單元分子量（g/mol）；polymerMolBasis 為 unit 時使用 */
  unitWeights?: MolecularWeights;
}

// ---------- 錯誤與警告 ----------

export type IssueCode =
  | 'INVALID_AMOUNT'
  | 'INVALID_TOTAL'
  | 'INVALID_UNIT'
  | 'INVALID_CATEGORY'
  | 'DUPLICATE_ID'
  | 'EMPTY_AREA_WITH_SETTINGS'
  | 'ZERO_TOTAL'
  | 'SUM_NOT_100'
  | 'NO_RESIN'
  | 'PHR_IN_LIQUID'
  | 'VOL_IN_SOLID'
  | 'VOL_NOT_SUPPORTED'
  | 'MISSING_MW'
  | 'TARGET_OUT_OF_RANGE'
  | 'TARGET_UNREACHABLE'
  | 'TARGET_NEEDS_SOLID_MASS'
  | 'SOLID_CONTENT_NEEDS_TOTAL'
  | 'TOTAL_IGNORED'
  | 'MOL_UNAVAILABLE';

export interface FormulationIssue {
  area: AreaName | 'formulation';
  componentId?: string;
  code: IssueCode;
  message: string;
}

// ---------- 結果 ----------

export interface ComponentResult {
  id: string;
  name: string;
  /** 質量（g）；該區總重未知時為 null */
  massG: CalcResult | null;
  wtPct: CalcResult;
  /** 不適用（含 `*`、缺分子量）時 value 為 null 並附原因 */
  molPct: CalcResult;
  /** 僅 Solid 區且有勾選樹脂時 */
  phr: CalcResult | null;
}

export interface AreaResult {
  unit: string;
  components: ComponentResult[];
  /** 區內有聚合物且 mol% 有輸出（或以 mol% 輸入）時的基準附註（D46）；否則 null */
  polymerMolNote: string | null;
}

export interface TargetSolidContentResult {
  /** 達到目標 Solid Content 所需的 Liquid 總質量（g；Solid 只有相對質量時為重量份） */
  liquidTotal: CalcResult;
  /** 依 Liquid 區組成分配到各成分；Liquid 區沒有成分（或有錯誤）時為空 */
  liquidComponents: { id: string; name: string; mass: CalcResult }[];
}

export interface OverallResult {
  solidMass: CalcResult;
  liquidMass: CalcResult;
  totalMass: CalcResult;
  /** Solid Content（全部） */
  solidContent: CalcResult;
  /** Solid Content（扣除標記為揮發或分解的成分） */
  solidContentExcludingVolatile: CalcResult;
  target: TargetSolidContentResult | null;
}

export interface FormulationResults {
  /** 該區有錯誤時為 null（另一區不受影響） */
  solid: AreaResult | null;
  liquid: AreaResult | null;
  overall: OverallResult;
}

export interface FormulationOutcome {
  /** 使用目標固含量時，程式算出的 Liquid 各成分用量（單位：Solid 已知質量為 g，否則為每 100 份固體的重量份）；否則 null */
  liquidFromTarget: { unit: string; basisNote: string; amounts: Record<string, number> } | null;
  results: FormulationResults;
  errors: FormulationIssue[];
  warnings: FormulationIssue[];
}
