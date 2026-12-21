// 【部分退役】任務 P8-33：Miller–Macosko 後凝膠性質的 TypeScript 計算（gelSlope、finiteProbability、conversions、gelConversion、solFraction、networkDensity 等）已退役，
// 計算只在 Python 引擎（engine/moleform_core/layer1.py）；其黃金比對資料 tests/golden/layer1.json 已凍結（tests/golden/README.md）。
// 本檔只留 layer1.ts 的 buildSystem（介面用的 groupTotals 會呼叫它）需要的型別與兩個函式：MMSpecies、MMSystem、groupMoles、splitFunctionality（內容逐字未改）。
// 純 TypeScript，不可引用 React。符號與式號見 docs/MODELS.md（[M76] D. R. Miller, C. W. Macosko, Macromolecules 1976, 9, 206–211）。

/** 一種（虛擬）成分：官能度為整數 */
export interface MMSpecies {
  /** 官能度（整數；0 表示無官能基，視為惰性） */
  f: number;
  /** 分子數（相對值，與其他成分同一基準） */
  n: number;
  /** 質量（與其他成分同一基準） */
  mass: number;
}

export interface MMSystem {
  a: MMSpecies[];
  b: MMSpecies[];
}

/** 官能基莫耳數 Σ n·f */
export const groupMoles = (s: readonly MMSpecies[]): number => s.reduce((t, k) => t + k.n * k.f, 0);

/**
 * 非整數官能度的處理（任務 017 B-8）：以相鄰兩個整數官能度的兩種「虛擬成分」混合近似，
 * 使數量平均官能度相等。例如 24.56 = 24（占 44%）＋ 25（占 56%）的分子數比；每個虛擬成分沿用同一個每分子質量。
 * 整數官能度原樣回傳。
 */
export function splitFunctionality(fAvg: number, n: number, mass: number): MMSpecies[] {
  const lo = Math.floor(fAvg + 1e-9);
  const t = fAvg - lo;
  if (t < 1e-9) return [{ f: lo, n, mass }];
  return [
    { f: lo, n: n * (1 - t), mass: mass * (1 - t) },
    { f: lo + 1, n: n * t, mass: mass * t },
  ];
}
