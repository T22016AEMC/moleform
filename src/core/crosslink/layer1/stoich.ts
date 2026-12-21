// 【部分退役】任務 P8-33：第 1 層的理論配比與比例掃描計算（scanRatio、stoichiometricSetup 等）只在 Python 引擎（engine/moleform_core/layer1.py）；TypeScript 的計算已退役，黃金比對資料 tests/golden/layer1.json 已凍結（tests/golden/README.md）。
// 本檔留給介面的是 SCAN_* 常數、型別、SCAN_OPTIONS、defaultScanSettings、checkScanSettings、expressAmounts（B 類：輸入欄位預設與即時檢查、用量換回使用者單位；內容逐字未改）。
// 理論配比與比例掃描（任務 017，D40）的設定與型別。純 TypeScript，不可引用 React。
import type { Layer1Setup } from './layer1';

export const SCAN_DISCLAIMER = '未考慮副反應與反應不完全，實際最佳配比以實驗為準';
export const SCAN_MODEL_NAME = 'Miller–Macosko 比例掃描';
export const DEFAULT_SCAN_POINTS = 41;
export const SCAN_MIN_DEFAULT = 0.5;
export const SCAN_MAX_FLOOR = 1.5;
/** 預設掃描範圍自動包含目前配方的當量比：下限 0.5，上限 max(1.5, 目前當量比 × 1.2)（使用者 2026-10-29 決定） */
export function defaultScanSettings(currentRatio: number): ScanSettings {
  return { min: SCAN_MIN_DEFAULT, max: Math.max(SCAN_MAX_FLOOR, currentRatio * 1.2), points: DEFAULT_SCAN_POINTS };
}

// ---------- 用量換算回使用者的單位 ----------

export interface AmountItem {
  id: string;
  name: string;
  /** 調整後質量與原質量（同一基準） */
  mass: number;
  massOld: number;
  /** 每分子質量（mol% 換算用）；未知為 null */
  molarMass: number | null;
  /** 使用者原本填的數值 */
  amountOld: number;
  isResin?: boolean;
}

/**
 * 把調整後的質量換回使用者的 Solid 區單位。g／重量份：原值乘質量比；wt%、mol%、phr：重新正規化。
 * 無法換算（mol% 缺分子量、phr 沒有樹脂）回傳 null。
 */
export function expressAmounts(unit: string, items: readonly AmountItem[]): number[] | null {
  switch (unit) {
    case 'g':
    case 'parts':
      return items.map((i) => (i.massOld > 0 ? i.amountOld * (i.mass / i.massOld) : 0));
    case 'wt': {
      const total = items.reduce((t, i) => t + i.mass, 0);
      return total > 0 ? items.map((i) => (i.mass / total) * 100) : null;
    }
    case 'mol': {
      if (items.some((i) => i.molarMass === null)) return null;
      const moles = items.map((i) => i.mass / (i.molarMass as number));
      const total = moles.reduce((t, m) => t + m, 0);
      return total > 0 ? moles.map((m) => (m / total) * 100) : null;
    }
    case 'phr': {
      const resin = items.reduce((t, i) => t + (i.isResin ? i.mass : 0), 0);
      return resin > 0 ? items.map((i) => (i.mass / resin) * 100) : null;
    }
    default:
      return null;
  }
}

// ---------- 比例掃描 ----------

export type ScanProperty = 'crosslinkDensity' | 'networkMolecules' | 'mc' | 'gelConversion' | 'residualA' | 'residualB' | 'residualTotal';
export type ScanDirection = 'max' | 'min';

export interface ScanOption {
  property: ScanProperty;
  direction: ScanDirection;
  label: string;
  unit: string;
  /** 白話說明（顯示在下拉選單旁） */
  description: string;
}

/** Phase 4 可選的目標物性與方向（任務 017 D-20；使用者 2026-10-29：預設為交聯密度 ν_c 最大） */
export const SCAN_OPTIONS: readonly ScanOption[] = [
  { property: 'crosslinkDensity', direction: 'max', label: '交聯密度 ν_c（最大）', unit: 'mol/kg', description: '網最密' },
  { property: 'networkMolecules', direction: 'max', label: '連入網路的分子數（最大）', unit: 'mol/kg', description: '最多分子被連進網路（聚合物體系中不代表網較密）' },
  { property: 'mc', direction: 'min', label: 'Mc（最小）', unit: 'g/mol', description: '網最密' },
  { property: 'mc', direction: 'max', label: 'Mc（最大）', unit: 'g/mol', description: '網最鬆' },
  { property: 'gelConversion', direction: 'min', label: '凝膠轉化率（最小）', unit: '%', description: '最早凝膠' },
  { property: 'gelConversion', direction: 'max', label: '凝膠轉化率（最大）', unit: '%', description: '最晚凝膠' },
  { property: 'residualA', direction: 'min', label: '殘留官能基：A 側（最小）', unit: '%', description: 'A 側官能基殘留最少' },
  { property: 'residualB', direction: 'min', label: '殘留官能基：B 側（最小）', unit: '%', description: 'B 側官能基殘留最少' },
  { property: 'residualTotal', direction: 'min', label: '殘留官能基：兩類合計（最小）', unit: '%', description: '兩類官能基合計殘留最少' },
];

export interface ScanPoint {
  /** 當量比 N_B／N_A */
  ratio: number;
  value: number | null;
}

export interface ScanResult {
  points: ScanPoint[];
  /** 最佳點的索引；所有點都不適用時為 null */
  bestIndex: number | null;
  /** 目前配方的當量比 */
  currentRatio: number;
  /** 最佳點的配方（各成分用量由此換算） */
  bestSetup: Layer1Setup | null;
}

export interface ScanSettings {
  min: number;
  max: number;
  points: number;
}

/** 掃描設定是否有效（回傳錯誤說明，或 null） */
export function checkScanSettings(s: ScanSettings): string | null {
  if (![s.min, s.max, s.points].every(Number.isFinite)) return '掃描範圍必須是數字';
  if (!(s.min > 0)) return '當量比下限必須大於 0';
  if (!(s.max > s.min)) return '當量比上限必須大於下限';
  if (!Number.isInteger(s.points) || s.points < 2 || s.points > 501) return '點數必須是 2–501 的整數';
  return null;
}
