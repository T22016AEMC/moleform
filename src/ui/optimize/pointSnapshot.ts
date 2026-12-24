// 優化頁 C／B 用：把「改過的配方」換算成一份分析快照（任務 P8-31）。
// 換算與配方頁完全相同：小分子的平均分子量與聚合物的重複單元分析由 Worker 取得，再交給 computeFormulation；
// Workbench 的 outcome／mnById 也用這裡的 outcomeFor，所以兩邊是同一個函式。
import { computeFormulation } from '../../core/formulation/compute';
import { withEstimatedPdi } from '../../core/polymer/novolacMn';
import type { Formulation, FormulationOutcome } from '../../core/formulation/types';
import type { RepeatUnitAnalysis } from '../../core/polymer/types';
import { analyzeRepeatUnitInWorker, averageWeightOf } from '../../worker/client';
import type { AnalysisSnapshot } from '../results/analysis';
import { analysisKey } from '../polymer/model';
import { polymerMn } from './scanPoints';

/**
 * 配方 ＋ 分子量與重複單元分析 → 換算結果與各成分的 Mn（每條鏈）；Workbench 與優化頁共用。
 * 任務 P8-42 A：酚醛沒填 PDI 時 PDI 由 Mw 補成估計值；`formulation` 是補好 PDI 的計算用配方（其餘與輸入相同），
 * 分析快照存這一份，之後所有引擎請求（Tg、mol%、交聯、固化）讀到同一個 Mn。使用者的配方與存檔內容不變。
 */
export function outcomeFor(
  formulation: Formulation,
  weights: Readonly<Record<string, number | null>>,
  units: Readonly<Record<string, RepeatUnitAnalysis | null>>,
): { outcome: FormulationOutcome; mnById: Record<string, number | undefined>; formulation: Formulation } {
  const byId: Record<string, number | undefined> = {};
  const unitWeights: Record<string, number | undefined> = {};
  const fill = <C extends Formulation['solid']['components'][number] | Formulation['liquid']['components'][number]>(c: C): C => {
    if (!c.canonicalSmiles.includes('*')) return c;
    const polymer = withEstimatedPdi(c.polymer, units[analysisKey(c.canonicalSmiles, c.polymer)]);
    return polymer === c.polymer ? c : { ...c, polymer };
  };
  const effective: Formulation = {
    ...formulation,
    solid: { ...formulation.solid, components: formulation.solid.components.map(fill) },
    liquid: { ...formulation.liquid, components: formulation.liquid.components.map(fill) },
  };
  for (const c of [...effective.solid.components, ...effective.liquid.components]) {
    if (c.canonicalSmiles.includes('*')) {
      // 聚合物：整條鏈基準用 Mn、重複單元基準用 M_unit（D46）；只用於計算，不顯示（D09）
      const unit = units[analysisKey(c.canonicalSmiles, c.polymer)];
      const resolved = polymerMn(c.polymer, unit);
      byId[c.id] = resolved.mn;
      unitWeights[c.id] = resolved.unitWeight;
    } else {
      byId[c.id] = weights[c.canonicalSmiles] ?? undefined;
    }
  }
  return { outcome: computeFormulation(effective, byId, { unitWeights }), mnById: byId, formulation: effective };
}

/** 改過的配方 → 分析快照（設定沿用原快照；runId 由呼叫端給，掃描點各不相同） */
export async function snapshotFor(base: Pick<AnalysisSnapshot, 'key' | 'settings'>, formulation: Formulation, runId: number): Promise<AnalysisSnapshot> {
  const weights: Record<string, number | null> = {};
  const units: Record<string, RepeatUnitAnalysis | null> = {};
  for (const c of [...formulation.solid.components, ...formulation.liquid.components]) {
    if (c.canonicalSmiles.includes('*')) {
      const k = analysisKey(c.canonicalSmiles, c.polymer);
      if (!(k in units)) units[k] = await analyzeRepeatUnitInWorker(c.canonicalSmiles, c.polymer ?? null);
    } else if (!(c.canonicalSmiles in weights)) {
      weights[c.canonicalSmiles] = await averageWeightOf(c.canonicalSmiles);
    }
  }
  const { outcome, mnById, formulation: effective } = outcomeFor(formulation, weights, units);
  return { runId, at: new Date().toISOString(), key: `${base.key}#point-${runId}`, formulation: effective, outcome, mnById, settings: base.settings };
}
