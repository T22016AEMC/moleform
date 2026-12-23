// 結果頁「反應」類的「交聯起始溫度」一列（任務 P8-39）。純資料與純函式（Node 可測）；數值都由引擎算好（judgement.onsetEstimate），這裡只排版。
// 值：「約 T ± 15 °C（硬化 t 分鐘）」；多個反應時取最低的一個並寫出反應名稱，其餘放點開的說明；未換算的寫「約 T °C」。
import type { CrosslinkResult, OnsetEstimate, PairJudgement } from '../../core/crosslink/types';
import type { ResultItem } from '../results/ResultList';
import type { FormulaEntry } from '../results/layout';
import { NO_REACTION_TEXT } from '../results/vocabulary';

export const ONSET_KEY = 'onset';
export const ONSET_LABEL = '交聯起始溫度';
export const ONSET_METHOD_ID = 'reaction.onset_temperature';
export const ONSET_NOT_FULL_CURE = '開始反應不等於固化完全';
const PHOTO_MARK = '需照光';

const r0 = (v: number): string => String(Math.round(v));
const minutes = (v: number): string => String(Number(v.toFixed(2)));
const oneDecimal = (v: number): string => String(Number(v.toFixed(1)));

/** 一個起始溫度的寫法：換算過「約 T ± 15 °C（硬化 t 分鐘）」；沒換算「約 T °C」 */
export function onsetText(e: Pick<OnsetEstimate, 'onsetC' | 'pmC' | 'cureTimeMin'>): string {
  return e.pmC !== null && e.pmC !== undefined ? `約 ${r0(e.onsetC)} ± ${r0(e.pmC)} °C（硬化 ${minutes(e.cureTimeMin)} 分鐘）` : `約 ${r0(e.onsetC)} °C`;
}

/** 點開的說明：DSC 起始溫度與升溫速率、催化劑用量修正後的值、恆溫換算值、活化能、出處（卡片第 10 點的順序） */
export function onsetDetailLines(name: string, j: Pick<PairJudgement, 'source' | 'onsetEstimate'>): string[] {
  const e = j.onsetEstimate;
  if (!e) return [];
  const lines: string[] = [];
  if (e.basisType === 'DSC') {
    lines.push(`${name}：DSC 起始溫度 ${r0(e.dscC)} °C${e.rateKMin !== null ? `（升溫速率 ${e.rateKMin} K/min）` : ''}`);
  } else {
    lines.push(`${name}：表中起始溫度 ${r0(e.dscC)} °C（${e.basisType === '恆溫' ? '恆溫實驗值' : '基準未標'}）`);
  }
  if (e.correctedC !== null) {
    const amount = e.catMolPct === null ? '' : `催化劑 ${Number(e.catMolPct.toPrecision(3))} mol%，`;
    lines.push(`催化劑用量修正後：${oneDecimal(e.correctedC)} °C（${amount}表中值對應 ${e.refMolPct} mol%）`);
  }
  if (e.isothermalC !== null) {
    lines.push(`恆溫換算值：${oneDecimal(e.isothermalC)} °C（硬化 ${minutes(e.cureTimeMin)} 分鐘；與 DSC 掃到起始溫度時的反應程度相同）`);
  }
  if (e.eaKJMol !== null) lines.push(`活化能：${e.eaKJMol} kJ/mol`);
  for (const n of e.notes) lines.push(n);
  lines.push(j.source !== '' ? `起始溫度的出處：${j.source}` : '起始溫度的出處：資料表沒有填');
  return lines;
}

interface Row {
  name: string;
  j: PairJudgement;
  e: OnsetEstimate;
}

/** 配方裡每個反應的起始溫度（同一規則、同樣的名稱與數值只列一次；需照光的不列入；沒有起始溫度的不列入） */
function rowsOf(result: CrosslinkResult): Row[] {
  const seen = new Set<string>();
  const out: Row[] = [];
  for (const p of result.pairs) {
    const j = p.judgement;
    if (!j || !j.onsetEstimate || j.onsetC === null || j.catalystClass.includes(PHOTO_MARK)) continue;
    const key = `${j.reactionName}|${j.onsetEstimate.kind}|${j.onsetEstimate.onsetC}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ name: j.reactionName, j, e: j.onsetEstimate });
  }
  return out;
}

/** 「交聯起始溫度」一列；沒有配對時「不適用」、有配對但都沒有起始溫度資料時缺值 */
export function onsetItem(result: CrosslinkResult): ResultItem {
  const rows = rowsOf(result).sort((a, b) => a.e.onsetC - b.e.onsetC);
  if (rows.length === 0) {
    const judged = result.pairs.some((p) => p.judgement);
    return {
      key: ONSET_KEY,
      label: ONSET_LABEL,
      value: null,
      status: judged ? 'missing' : '不適用',
      reason: judged ? '缺資料：這些反應的起始溫度資料表沒有值（或需照光），不列起始溫度' : `不適用：${NO_REACTION_TEXT}`,
      methodId: ONSET_METHOD_ID,
    };
  }
  const low = rows[0];
  const many = rows.length > 1;
  return {
    key: ONSET_KEY,
    label: ONSET_LABEL,
    value: `${many ? `${low.name}：` : ''}${onsetText(low.e)}`,
    // 換算過的值有模型誤差（± 15 °C）＝估算值；直接用表中的值（沒換算）＝文獻值
    status: low.e.converted ? '估算值' : '文獻值',
    methodId: ONSET_METHOD_ID,
    meta: { onsetC: low.e.onsetC, pmC: low.e.pmC, reactionName: low.name, converted: low.e.converted, cureTimeMin: low.e.cureTimeMin },
    details: [
      many ? `共 ${rows.length} 個反應有起始溫度，列最低的一個：${low.name}` : null,
      ...rows.flatMap((r, i) => [many ? (i === 0 ? '— 最低的反應 —' : `— 其他反應 ${i} —`) : null, ...onsetDetailLines(r.name, r.j)]),
      ONSET_NOT_FULL_CURE,
    ],
  };
}

export function onsetEntries(result: CrosslinkResult): FormulaEntry[] {
  return [{ place: ONSET_KEY, item: onsetItem(result) }];
}
