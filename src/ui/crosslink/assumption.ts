// 任務 P8-21：任一反應配對判為「可能不反應」或「請確認」時，凝膠點、交聯密度、網目分子量與固化預測的數值照算，
// 這幾列的說明多一行「假設反應會進行（見反應判定）」。只改說明文字，不改數值。
import type { ResultsBundle } from '../results/layout';

export const ASSUMED_REACTION_TEXT = '假設反應會進行（見反應判定）';

/** 凝膠點、交聯密度、網目分子量（第 1 層） */
export const ASSUMED_LAYER1_PLACES = ['gel', 'xlink', 'mc'] as const;
/** 固化預測：完全固化 Tg、在硬化溫度最多反應到多少 */
export const ASSUMED_CURE_PLACES = ['cure-tg', 'max-conv'] as const;

export function withAssumption(bundle: ResultsBundle | null, assumed: boolean, places: readonly string[]): ResultsBundle | null {
  if (!assumed || bundle === null || !bundle.formula) return bundle;
  return {
    ...bundle,
    formula: bundle.formula.map((e) => (places.includes(e.place) ? { ...e, item: { ...e.item, details: [...(e.item.details ?? []), ASSUMED_REACTION_TEXT] } } : e)),
  };
}
