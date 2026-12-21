// 【部分退役】任務 P8-33：由第 0 層結果整理第 1 層輸入的計算（prepareLayer1）只在 Python 引擎（engine/moleform_core/layer1.py）；TypeScript 的計算已退役，黃金比對資料 tests/golden/layer1.json 已凍結（tests/golden/README.md）。
// 本檔留給介面的是 PrepareOutcome 型別與 describeAmounts（用量換回使用者單位，B 類；內容逐字未改）。
// 第 1 層輸入的型別與用量換算（任務 017 C-10、C-11）。純 TypeScript。
import { expressAmounts, type AmountItem } from './stoich';
import type { Layer1Setup } from './layer1';

export type PrepareOutcome =
  | {
      ok: true;
      setup: Layer1Setup;
      ruleId: string;
      /** Solid 區的單位與各成分原始用量（理論配比換算回使用者單位用） */
      solidUnit: string;
      items: Omit<AmountItem, 'mass'>[];
      /** 各 Solid 成分的質量（與 setup 同一基準：每 100 g 固體） */
      masses: Record<string, number>;
    }
  | { ok: false; reason: string };

export interface AmountRow {
  id: string;
  name: string;
  /** 重量份：以目前配方的固體總量為 100 份時，調整後的質量 */
  parts: number;
  /** 以使用者的 Solid 區單位表示的用量；無法換算為 null */
  amount: number | null;
}

/** 調整後的配方（理論配比或掃描最佳點）換回使用者單位與重量份的各成分用量 */
export function describeAmounts(prep: Extract<PrepareOutcome, { ok: true }>, adjusted: Layer1Setup): { unit: string; rows: AmountRow[] } {
  const newMass = new Map(adjusted.components.map((c) => [c.id, c.mass]));
  const items: AmountItem[] = prep.items.map((i) => ({ ...i, mass: newMass.get(i.id) ?? i.massOld }));
  const amounts = expressAmounts(prep.solidUnit, items);
  return { unit: prep.solidUnit, rows: items.map((i, k) => ({ id: i.id, name: i.name, parts: i.mass, amount: amounts ? amounts[k] : null })) };
}
