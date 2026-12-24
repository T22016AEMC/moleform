// 任務 P8-42 A：酚醛與酚醛環氧沒填 PDI 時，由 Mw 估 Mn。本程式的經驗式（不是書中的公式）。
//
//   Mn ＝ 10.46 × Mw^0.581（Mn 不得大於 Mw）；PDI ＝ Mw ÷ Mn。
//
// 係數來自 src/data/novolac_mn_mw.csv 中 use=fit 的 11 列（Mw 595–19,738）對 ln Mn ＝ ln a ＋ b·ln Mw 的最小平方擬合；
// 測試（tests/polymer/novolacMn.test.ts）由該表重新擬合，須得到 10.46（±0.05）與 0.581（±0.002）。
// 公式形式是看過資料後選的；NM15、NM16 兩列是看過資料後排除的（use=exclude）。
// Mn 誤差 ×÷1.25（成分 Tg 的 ± 在引擎以 √(原 ±² ＋ (K/Mn × 0.25)²) 合併）。
//
// 適用條件只依結構判斷（不看名稱）：每一個重複單元都是「一個連接點在芳香碳上，另一個連接點在接著同一個苯環的 sp3 碳（CH2 或 CHR）上，
// 且該環上有 O 取代（OH 或 OR）」。連接點的兩種寫法（`*Cc1…*` 與 `*c1…C*`）拓樸相同，都認得。
// 引擎的同一條判斷在 engine/moleform_core/uncured_tg.py（SMARTS 逐字相同）。
import type { JSMol, RDKitModule } from '../rdkit/types';
import type { PolymerSpec, RepeatUnitAnalysis } from './types';

export const NOVOLAC_MN_A = 10.46;
export const NOVOLAC_MN_B = 0.581;
/** 擬合資料的 Mw 範圍；超出範圍標「外推」 */
export const NOVOLAC_MW_MIN = 595;
export const NOVOLAC_MW_MAX = 19738;
/** Mn 估算誤差（×÷） */
export const NOVOLAC_MN_FACTOR = 1.25;

/** Mn ＝ 10.46·Mw^0.581，不得大於 Mw */
export function estimateMnFromMw(mw: number): number {
  return Math.min(NOVOLAC_MN_A * Math.pow(mw, NOVOLAC_MN_B), mw);
}

export interface EstimatedPdi {
  pdi: number;
  mn: number;
  /** Mw 在 595–19,738 之外 */
  extrapolated: boolean;
}

/** 由 Mw 估 PDI（Mw ÷ Mn；Mn 不大於 Mw，所以 PDI ≥ 1） */
export function estimatePdiFromMw(mw: number): EstimatedPdi {
  const mn = estimateMnFromMw(mw);
  return { pdi: mw / mn, mn, extrapolated: mw < NOVOLAC_MW_MIN || mw > NOVOLAC_MW_MAX };
}

/**
 * 計算用的聚合物設定：酚醛（每個單元都符合結構條件）、使用者輸入 Mw 而且 PDI 空白時，PDI 補成由 Mw 估出的值（標 pdiEstimated）；
 * 使用者填了 PDI、Mn 或 DP 一律照使用者的，不補。回傳的設定給 Mn／mol%／交聯／Tg 共用，所以各處的 Mn 相同。
 */
export function withEstimatedPdi(polymer: PolymerSpec | undefined, unit: RepeatUnitAnalysis | null | undefined): PolymerSpec | undefined {
  if (!polymer) return polymer;
  if (polymer.pdiEstimated) polymer = withoutEstimatedPdi(polymer); // 先去掉舊的估計值，依現在的結構與 Mw 重新判斷
  if (!unit?.ok || unit.novolacLike !== true) return polymer;
  const given = (v: number | undefined) => v !== undefined && !Number.isNaN(v);
  if (!given(polymer.mwInput) || given(polymer.pdiInput) || given(polymer.mnInput) || given(polymer.dpInput)) return polymer;
  const mw = polymer.mwInput as number;
  if (!(Number.isFinite(mw) && mw > 0)) return polymer;
  const e = estimatePdiFromMw(mw);
  return { ...polymer, pdiInput: e.pdi, pdiEstimated: true, ...(e.extrapolated ? { pdiExtrapolated: true } : {}) };
}

/** 去掉程式補的 PDI（把計算用的快照內容寫回編輯狀態時用；使用者填的 PDI 不動） */
export function withoutEstimatedPdi(polymer: PolymerSpec): PolymerSpec {
  if (!polymer.pdiEstimated) return polymer;
  const { pdiInput: _pdi, pdiEstimated: _e, pdiExtrapolated: _x, ...rest } = polymer;
  return rest;
}

/** 環原子 0 接 sp3 碳；環原子 k（1–3，涵蓋鄰、間、對位）接另一個連接點；環原子 j（其餘位置）接 O。與 uncured_tg.py 逐字相同 */
export function novolacSmarts(): string[] {
  const out: string[] = [];
  for (const k of [1, 2, 3]) {
    for (let j = 1; j <= 5; j++) {
      if (j === k) continue;
      const atoms: string[] = [];
      for (let i = 1; i <= 5; i++) atoms.push(`c${i === k ? '(-[#0])' : ''}${i === j ? '(-[OX2])' : ''}`);
      out.push(`[#0]-[CX4]-c1:${atoms.join(':')}:1`);
    }
  }
  return out;
}

export const NOVOLAC_SMARTS: readonly string[] = novolacSmarts();

/** 一個重複單元（含兩個連接點）是否符合酚醛條件 */
export function isNovolacLikeUnit(RDKit: RDKitModule, smiles: string): boolean {
  let mol: JSMol | null = null;
  try {
    mol = RDKit.get_mol(smiles);
    if (!mol) return false;
    for (const smarts of NOVOLAC_SMARTS) {
      const q = RDKit.get_qmol(smarts);
      if (!q) continue;
      try {
        const m = JSON.parse(mol.get_substruct_match(q)) as { atoms?: number[] };
        if (Array.isArray(m.atoms) && m.atoms.length > 0) return true;
      } finally {
        q.delete();
      }
    }
    return false;
  } catch {
    return false;
  } finally {
    mol?.delete();
  }
}
