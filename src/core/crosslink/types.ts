// 交聯第 0 層的型別（任務 016，D11）。純 TypeScript，不可引用 React。
// 官能基數量（f）只在背景使用，供判定與驗證文件核對；結果畫面不顯示官能基數量與當量（D09）。
import type { PolymerSpec } from '../polymer/types';

export const CROSSLINK_MODEL_NAME = '反應規則表（交聯第 0 層）';
export const CATALYST_CATEGORY = 'Catalyst/Initiator'; // D26
export const MESSAGE_NO_TEMPERATURE = '尚無文獻資料';
export const MESSAGE_NO_CATALYST = '不需催化劑';
export const MESSAGE_PENDING_REVIEW = '使用中的反應規則尚未經使用者審核';

/** 配方中的一個成分（交聯分析只需要結構與分類，不需要用量） */
export interface CrosslinkComponent {
  id: string;
  name: string;
  /** RDKit canonical SMILES；含 `*` 表示聚合物重複單元 */
  canonicalSmiles: string;
  /** 使用者畫的 2D Molfile（若有）；小分子用它分析與繪圖，原子編號才會與 3D 畫面一致 */
  molfile?: string;
  category: string;
  polymer?: PolymerSpec;
  /** 任務 P8-46：Liquid 區的成分（溶劑）；引擎不檢查它有沒有「認得但尚未計入」的反應基團（例如碳酸乙烯酯會命中環碳酸酯） */
  liquid?: boolean;
}

/** 一種官能基在一個成分上的所有位點；每個位點是「反應原子」的 0 起算索引（依 reactive_atom_maps 的順序） */
export interface GroupSites {
  groupId: string;
  sites: number[][];
}

/** 共聚物的一種單元（任務 020）：各自辨識的官能基位點，原子索引以該單元的 SMILES 為準 */
export interface UnitAnalysis {
  smiles: string;
  /** 莫耳分率 x_i（合計 1） */
  molFraction: number;
  groups: GroupSites[];
}

/** 聚合物一端的端基辨識結果（任務 022）：官能基位點的原子索引以端基自己的 SMILES 為準 */
export interface EndAnalysis {
  smiles: string;
  groups: GroupSites[];
}

export interface ComponentAnalysis {
  id: string;
  name: string;
  isPolymer: boolean;
  /** 實際分析與繪圖所用的結構文字（Molfile 或 SMILES）；原子索引以它為準 */
  source: string;
  /** 聚合度（僅聚合物，且 Mn 或 DP 有效時） */
  dp: number | null;
  /** 每分子質量（g/mol）：小分子為平均分子量，聚合物為 Mn；算不出為 null。只供第 1 層計算，不顯示（D09） */
  molarMass: number | null;
  /** 聚合物的分子量分布資料（Mw、Mn、重複單元分子量；任務 019）。只供第 1 層的兩成分近似，不顯示（D09）；非聚合物或算不出為 null */
  distribution: { mw: number; mn: number; mUnit: number; mEnds: number } | null;
  /** 聚合物端基 1、端基 2 的辨識結果（沒填為 null）；非聚合物為 null */
  ends: (EndAnalysis | null)[] | null;
  /** 聚合物兩端端基的官能基數合計（依官能基分開）；只供計算，不顯示（D09） */
  endGroupCounts: Record<string, number>;
  /** 有位點的官能基（聚合物已排除涉及連接點 * 的匹配）。共聚物：含任一單元有的官能基，sites 為第一種單元的位點（可能為空） */
  groups: GroupSites[];
  /** 聚合物各單元的辨識結果（含第一種）；小分子為 null */
  units: UnitAnalysis[] | null;
  /** 聚合物每個平均重複單元的官能基數 Σ x_i·(單元 i 的位點數)，依官能基分開；小分子為空。只供計算，不顯示（D09） */
  unitGroupCounts: Record<string, number>;
  /** 分析上的問題（無法解析、聚合物缺 Mn／DP 等）；沒有問題為 null */
  problem: string | null;
}

/** 'catalyst'：配對的一邊是催化劑（光酸產生劑，不被消耗）；P7-1B 修正，只由 Python 引擎產生，不用 f 計數判定 */
export type PairKind = 'network' | 'chain' | 'capping' | 'graft' | 'undetermined' | 'catalyst';

export interface PairEnd {
  componentId: string;
  name: string;
  groupId: string;
  isPolymer: boolean;
  /** 此成分每分子平均的反應官能度；算不出（缺 Mn／DP）時為 null。僅供判定與驗證文件，不顯示（D09） */
  f: number | null;
  /** 聚合物：每個平均重複單元的反應官能基數（含規則官能度）；其他為 null。只供第 1 層的分子量分布近似 */
  perUnit: number | null;
  /** 聚合物：兩端端基上的反應官能基數合計（含規則官能度）；其他為 null */
  perChain: number | null;
}

export interface PairCatalyst {
  status: 'none' | 'present' | 'missing';
  message: string;
  /** 任務 P8-21：催化劑角色（必需、加速、不需）與該規則需要的類別；舊做法（沒有溫度資料的自訂規則）沒有這幾項 */
  role?: string;
  className?: string;
  /** 配方中命中該類別的成分（依結構判斷） */
  hits?: { id: string; name: string }[];
  /** 配方有 Catalyst/Initiator 分類的成分、但結構不屬於需要的類別時的一行說明 */
  categoryNote?: string;
  /** 任務 P8-49：沒有規則要的強酸、但有光酸產生劑（視為照光後有酸）；hits 仍是空的 */
  photoOnly?: boolean;
  photoHits?: { id: string; name: string }[];
}

/** 任務 P8-21：一個配對依硬化溫度與催化劑的判定。level：ok＝會反應（含速度較慢、照光後）、warn＝可能不反應、confirm＝請確認 */
export interface PairJudgement {
  text: string;
  level: 'ok' | 'warn' | 'confirm';
  /** 判定用的起始溫度（°C）；沒有用到為 null */
  onsetC: number | null;
  onsetKind: 'catalyzed' | 'uncatalyzed' | null;
  reactionName: string;
  catalystRole: string;
  catalystClass: string;
  catalystAdded: boolean;
  catalystHits: { id: string; name: string }[];
  /** 起始溫度代表什麼、出處、備註、審核狀態（原樣取自反應溫度資料表） */
  basis: string;
  source: string;
  notes: string;
  reviewStatus: string;
  /** 判定時用的硬化溫度（°C）；沒設定為 null */
  cureTempC: number | null;
  /** 任務 P8-39：換算過的起始溫度附的 ±（°C）；沒換算（直接用表中的值）為 null */
  onsetPmC?: number | null;
  /** 任務 P8-39：判定時用的硬化時間（分鐘；任務 P8-45 起介面以秒顯示） */
  cureTimeMin?: number;
  /** 任務 P8-39：判定用的那個起始溫度的換算過程；沒有用到起始溫度為 null */
  onsetEstimate?: OnsetEstimate | null;
  /** 任務 P8-44：這個配對的反應規則 id（實測 DSC 校正選單用） */
  ruleId?: string;
  /** 任務 P8-50：這條規則的溫度數值沿用另一條規則（資料表 same_as）；name 是被沿用規則的反應名稱。兩者不能互相比較 */
  sameAs?: { ruleId: string; name: string };
  /** 任務 P8-49：只有光酸、沒有強酸（判定文字前面是「照光後」）；hits 與 catalystAdded 仍是沒有強酸 */
  photoOnly?: boolean;
  photoHits?: { id: string; name: string }[];
  photoCatalystClass?: string;
  /** 任務 P8-49：必需強酸、配方兩者都沒有時的補充（「也可以用光酸產生劑」） */
  catalystNote?: string;
  /** 任務 P8-44 B2：配方中酚 OH 的位點計數（兩個鄰位都被取代的比例 y）；不是環氧＋酚、或沒有酚 OH、或算不出比例時為 null */
  orthoPhenol?: { y: number; perComponent: { id: string; name: string; ohTotal: number; ohBlocked: number }[] } | null;
}

/** 任務 P8-39：起始溫度（DSC 值）→ 催化劑用量修正 → 恆溫換算的每一步（引擎 catalyst_check.onset_estimate 的結果） */
export interface OnsetEstimate {
  /** 判定用的值（°C）：換算過的恆溫值；沒換算時是表中（或用量修正後）的值 */
  onsetC: number;
  /** 換算過才有（°C） */
  pmC: number | null;
  converted: boolean;
  kind: 'catalyzed' | 'uncatalyzed';
  /** 表中起始溫度的基準：DSC 或恆溫 */
  basisType: string;
  /** 表中的起始溫度（°C）；任務 P8-50：由起始劑計算的（basisType 為「起始劑」）沒有，為 null */
  dscC: number | null;
  rateKMin: number | null;
  eaKJMol: number | null;
  /** 催化劑用量修正後的值（°C）；沒修正為 null */
  correctedC: number | null;
  catMolPct: number | null;
  refMolPct: number | null;
  order: number | null;
  ratio: number | null;
  isothermalC: number | null;
  /** 等效時間 t₀（分鐘） */
  equivalentTimeMin: number | null;
  cureTimeMin: number;
  /** 例如「未依硬化時間換算」「未依催化劑用量修正」「催化劑用量超出適用範圍，以邊界值計」「依你的實測值」 */
  notes: string[];
  /** 任務 P8-44 B6：反應達 95 %（一級反應）的恆溫溫度（°C）；沒換算為 null */
  t95C?: number | null;
  /** 任務 P8-44 B5：這個起始溫度是依使用者填的實測 DSC 值算的 */
  userDsc?: boolean;
  /** 任務 P8-44 B2：兩個鄰位都被取代的酚 OH 比例 y 與速率係數 f（沒套用為 null） */
  orthoShare?: number | null;
  orthoFactor?: number | null;
  /** 任務 P8-44 B2：套用前的恆溫值（°C）；沒套用為 null */
  isothermalBeforeOrthoC?: number | null;
  /** 任務 P8-44 B5：表中的起始溫度（°C；使用者填實測值時，用來對照） */
  tableOnsetC?: number | null;
  /** 任務 P8-45：使用者填第二組 DSC 時，兩種升溫速率算出的活化能（kJ/mol）與檢查結果；沒填第二組為 null */
  kas?: { eKJMol: number | null; reason: string | null; onsetC2: number; rateKMin2: number } | null;
  /** 任務 P8-47：環氧＋酚未加催化劑時，配方的酚 OH、脂肪族 OH 濃度（mol/kg 固體）、速率倍數 g 與反應溫度的修正量（°C，已含 ±25 的上限）；沒有修正為 null */
  phenolOhMolKg?: number | null;
  alcoholOhMolKg?: number | null;
  concFactor?: number | null;
  concShiftC?: number | null;
  /** 任務 P8-50：由起始劑分解速率算的起始溫度（自由基與硫醇–烯 9 條規則）；其他為 undefined */
  radical?: RadicalOnset;
}

/** 任務 P8-50：由起始劑分解速率算起始溫度時用的起始劑、用量與活化能 */
export interface RadicalOnset {
  monomerId: string;
  initiatorId: string;
  /** 起始劑類別（例如「腈型偶氮」） */
  initiatorClass: string;
  /** 配方中的起始劑成分名稱 */
  initiatorName: string;
  /** 起始劑濃度 [I]（mol/kg 固體） */
  concMolKg: number;
  /** 缺質量或分子量，[I] 用預設 0.06 mol/kg */
  concDefault: boolean;
  /** 活化能 E ＝ Ep ＋ (Ed − Et)/2（kJ/mol） */
  eKJMol: number;
}

export interface PairResult {
  ruleId: string;
  /** 例如「環氧基–酚羥基 開環加成」 */
  reactionLabel: string;
  /** 規則 group_a／group_b 的中文名稱（group_b 為空時 groupBName 為空字串） */
  groupAName: string;
  groupBName: string;
  a: PairEnd;
  /** 規則的 group_b 為空（自反應）時為 null */
  b: PairEnd | null;
  /** 同一個成分與自己反應 */
  self: boolean;
  kind: PairKind;
  catalyst: PairCatalyst;
  temperature: string;
  /** 任務 P8-21：只由 Python 引擎產生；沒有溫度資料的規則沒有這一項 */
  judgement?: PairJudgement;
}

/** 任務 P8-46：認得但程式還沒有反應規則的反應基團（reactive_motifs.csv）在一個成分上的位點；原子編號 0 起算，依 reactive_atom_maps 的順序 */
export interface MotifHit {
  motifId: string;
  nameZh: string;
  role: 'reactant' | 'photoinitiator' | 'pag';
  adviceZh: string;
  /** 每個平均重複單元的位點數（共聚物為 Σ x_i·位點數） */
  count: number;
  /** 小分子與一般聚合物：重複單元結構上的位點；共聚物：第一種單元的位點 */
  sites: number[][];
  /** 共聚物各單元的位點；其他為 null */
  unitSites: number[][][] | null;
  /** 聚合物兩個端基各自的位點（沒填為 null）；非聚合物為 null */
  endSites: (number[][] | null)[] | null;
}

export interface MotifComponent {
  componentId: string;
  name: string;
  motifs: MotifHit[];
}

/** 任務 P8-46：已認出、但缺搭配成分的官能基（引擎依任務卡第二節的文字） */
export interface MissingPartner {
  componentId: string;
  componentName: string;
  groupId: string;
  groupName: string;
  /** 需要的搭配（白話） */
  needs: string;
  /** 缺的是自由基起始劑（radical）或光酸（pag）；其他為 null */
  tag: 'radical' | 'pag' | null;
  clause: string;
  item: string;
}

export interface UnsupportedMotif {
  componentId: string;
  componentName: string;
  motifId: string;
  nameZh: string;
  adviceZh: string;
  count: number;
}

/**
 * 任務 P8-46：沒有被配對的反應基團。kind：missing_partner＝有已認出但缺搭配的官能基（第 1 種）；
 * unsupported＝只有認得但程式還沒規則的反應基團（第 2 種）；none＝真的沒有反應基團（第 3 種，只有這一種可以寫「不會反應」）。
 */
export interface UnpairedInfo {
  kind: 'missing_partner' | 'unsupported' | 'none';
  missing: MissingPartner[];
  unsupported: UnsupportedMotif[];
  /** 點開的說明（尚未支援的反應基團建議、自行聚合提醒、單獨聚合變長鏈等） */
  notes: string[];
}

/** 任務 P8-21：整個配方的反應判定一句話與是否有配對判為可能不反應／請確認（此時凝膠點等數值照算，說明寫「假設反應會進行」）。
 *  任務 P8-46：沒有配對時也有（缺搭配成分／尚未支援／沒有反應基團，不會反應）；有配對時文字後面可能接「；另有未計入的反應基團：…」 */
export interface ReactionJudgement {
  text: string;
  cureTempC: number | null;
  assumed: boolean;
  unpaired?: UnpairedInfo;
}

export type Verdict = 'network' | 'chain' | 'capping' | 'undetermined' | 'catalyst' | 'none';

export interface CrosslinkResult {
  modelName: string;
  confidence: 'direct';
  verdict: Verdict;
  /** 任務 P8-21：沒有配對時沒有這一項 */
  reactionJudgement?: ReactionJudgement;
  pairs: PairResult[];
  /** 任務 P8-46：認得但尚未計入的反應基團（只列有位點的成分；Liquid 區的溶劑不檢查）；沒有溫度資料表的舊路徑沒有這一項 */
  reactiveMotifs?: MotifComponent[];
  /** 不參與任何反應配對的成分 */
  nonParticipants: { id: string; name: string }[];
  components: ComponentAnalysis[];
  /** 每個參與反應的成分要標記的反應原子（0 起算） */
  markedAtoms: Record<string, number[]>;
  /** 共聚物（兩種以上單元）每種單元要標記的反應原子（0 起算，依單元順序）；其他成分沒有此項 */
  markedUnitAtoms: Record<string, number[][]>;
  /** 聚合物端基 1、端基 2 要標記的反應原子（0 起算，以端基自己的 SMILES 為準；沒填或沒有為 null）；沒有任何端基官能基的成分沒有此項 */
  markedEndAtoms: Record<string, (number[] | null)[]>;
  warnings: string[];
  /** 用到的、尚未審核（pending）的規則與官能基 id */
  pendingReview: { rules: string[]; groups: string[] };
}

export const VERDICT_LABEL: Record<Verdict, string> = {
  network: '配方具形成網路的結構條件；是否凝膠與交聯程度見第 1 層',
  chain: '具鏈延長的結構條件',
  capping: '具封端／接枝的結構條件',
  undetermined: '無法判定（聚合物缺少分子量）',
  catalyst: '催化劑觸發的反應（催化劑不計當量，不判定網路）',
  none: '沒有反應配對',
};

export const PAIR_KIND_LABEL: Record<PairKind, string> = {
  network: '具形成網路的結構條件',
  chain: '具鏈延長的結構條件',
  capping: '具封端的結構條件',
  graft: '具接枝的結構條件',
  undetermined: '無法判定',
  catalyst: '催化劑配對（不計當量）',
};
