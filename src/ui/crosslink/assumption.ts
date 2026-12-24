// 任務 P8-21：任一反應配對判為「可能不反應」或「請確認」時，凝膠點、交聯密度、網目分子量與固化預測的數值照算，
// 這幾列的說明多一行「假設反應會進行（見反應判定）」。只改說明文字，不改數值。
import type { ResultsBundle } from '../results/layout';

export const ASSUMED_REACTION_TEXT = '假設反應會進行（見反應判定）';

/** 凝膠點、交聯密度、網目分子量（第 1 層） */
export const ASSUMED_LAYER1_PLACES = ['gel', 'xlink', 'mc'] as const;
/** 固化預測：完全固化 Tg，與任務 P8-45 的硬化後反應程度、凝膠時間、烤完 Tg、反應到 95 % 約需（原本的「在硬化溫度最多反應到多少」併入反應程度的說明） */
export const ASSUMED_CURE_PLACES = ['cure-tg', 'cure-conv', 'cure-gel', 'cure-tg-after', 'cure-t95'] as const;

/** 任務 P8-45：「以反應完成度 100 % 計算；依你的硬化條件估計約 27 %」只加在依反應完成度算出的列（交聯密度、網目分子量、殘留官能基、成鍵數、溶膠分率、連入網路的分子數） */
export const CONVERSION_NOTE_PLACES = ['xlink', 'mc', 'res-a', 'res-b', 'bonds', 'sol', 'junctions'] as const;

/** 把一行說明加到指定的列；text 為 null 或沒有列時原樣回傳 */
export function withNote(bundle: ResultsBundle | null, text: string | null, places: readonly string[]): ResultsBundle | null {
  if (text === null || bundle === null || !bundle.formula) return bundle;
  return {
    ...bundle,
    formula: bundle.formula.map((e) => (places.includes(e.place) ? { ...e, item: { ...e.item, details: [...(e.item.details ?? []), text] } } : e)),
  };
}

export function withAssumption(bundle: ResultsBundle | null, assumed: boolean, places: readonly string[]): ResultsBundle | null {
  if (!assumed || bundle === null || !bundle.formula) return bundle;
  return {
    ...bundle,
    formula: bundle.formula.map((e) => (places.includes(e.place) ? { ...e, item: { ...e.item, details: [...(e.item.details ?? []), ASSUMED_REACTION_TEXT] } } : e)),
  };
}
