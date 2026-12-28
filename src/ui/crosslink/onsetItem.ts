// 結果頁「反應」類的「交聯起始溫度」一列（任務 P8-39）。純資料與純函式（Node 可測）；數值都由引擎算好（judgement.onsetEstimate），這裡只排版。
// 值：「約 T ± 30 °C（硬化 180 秒）」（± 依有無催化劑、是否用實測 DSC 校正而定，由引擎給）；多個反應時取最低的一個並寫出反應名稱，其餘放點開的說明；未換算的寫「約 T °C」。
import type { CrosslinkResult, OnsetEstimate, PairJudgement } from '../../core/crosslink/types';
import type { ResultItem } from '../results/ResultList';
import type { FormulaEntry } from '../results/layout';
import { NO_REACTION_TEXT } from '../results/vocabulary';
import { cureTimeLabelOfMin } from './cureText';

export const ONSET_KEY = 'onset';
// 任務 P8-45：原本叫「交聯起始溫度」，值不變；改名點明起始溫度是約 5 % 反應時的溫度（原本獨立的「反應達 95 % 約需 X °C」一列併進它的說明）
export const ONSET_LABEL = '交聯起始溫度（約 5 % 反應）';
export const ONSET_METHOD_ID = 'reaction.onset_temperature';
export const ONSET_NOT_FULL_CURE = '開始反應不等於固化完全';
/** 任務 P8-44 B6：起始溫度是 5 % 轉化；95 % 假設一級反應 */
export const ONSET_CONVERSION_NOTE = '起始溫度是反應達 5 % 的溫度，不是固化完全；反應達 95 % 的溫度假設一級反應，轉化後段受玻璃化限制時實際會更慢';
/** 任務 P8-44 B3：pKa 不進計算 */
export const ONSET_PKA_NOTE = '酚的 pKa 沒有計入：酸性對速率的影響會隨環境與催化劑反過來（Ishii 等 1963），未加催化劑的樹脂沒有足夠公開數據。';
/** 任務 P8-47：環氧＋酚的配方濃度修正的限制 */
export const ONSET_CONC_LIMIT_NOTE = '酚越多、脂肪族 OH 越多，反應越快；方向有公開數據支持，幅度尚未用樹脂的 DSC 數據驗證。修正最多 ± 25 °C。';
/** 任務 P8-50：由起始劑分解速率算的起始溫度的限制 */
export const ONSET_RADICAL_NOTE = '未計入阻聚劑、氧氣與自動加速，實際起始溫度可能較高。';
/** 任務 P8-50：兩個反應的起始溫度怎麼比 */
export const ONSET_SIMILAR_NOTE = '兩個反應的起始溫度相差小於 ± 值時，視為差不多。';
export const ONSET_RADICAL_SOURCE = '單體常數 Ap、Ep：IUPAC 評估值（doi:10.1515/pac-2018-1108）；At、Et、f：Tefera 等 1997（甲基丙烯酸酯）或對四個公開 DSC 量測的校正值（丙烯酸酯）；起始劑 Ad、Ed：Nouryon, Initiators for Acrylics Manufacturing；逐項見 radical_monomers.csv、initiator_kinetics.csv';
const RADICAL_BASIS = '起始劑';
const PHOTO_MARK = '需照光';

const CONC_SHIFT_LIMIT = 25;
const r0 = (v: number): string => String(Math.round(v));
/** 修正量的寫法：「−9.6」「＋3.2」（負號用 −） */
const signed = (v: number): string => `${v < 0 ? '−' : '＋'}${Math.abs(v).toFixed(1)}`;
const oneDecimal = (v: number): string => String(Number(v.toFixed(1)));

/** 一個起始溫度的寫法：換算過「約 T ± 30 °C（硬化 180 秒）」；沒換算「約 T °C」 */
export function onsetText(e: Pick<OnsetEstimate, 'onsetC' | 'pmC' | 'cureTimeMin'>): string {
  return e.pmC !== null && e.pmC !== undefined ? `約 ${r0(e.onsetC)} ± ${r0(e.pmC)} °C（硬化 ${cureTimeLabelOfMin(e.cureTimeMin)}）` : `約 ${r0(e.onsetC)} °C`;
}

/** 點開的說明：DSC 起始溫度與升溫速率、催化劑用量修正後的值、恆溫換算值、活化能、出處（卡片第 10 點的順序） */
export function onsetDetailLines(name: string, j: Pick<PairJudgement, 'source' | 'onsetEstimate' | 'sameAs'>): string[] {
  const e = j.onsetEstimate;
  if (!e) return [];
  const lines: string[] = [];
  if (e.basisType === RADICAL_BASIS && e.radical && !e.userDsc) return radicalDetailLines(name, j, e);
  if (e.basisType === 'DSC') {
    lines.push(`${name}：DSC 起始溫度 ${e.dscC !== null ? r0(e.dscC) : '—'} °C${e.rateKMin !== null ? `（升溫速率 ${e.rateKMin} K/min）` : ''}`);
  } else {
    lines.push(`${name}：表中起始溫度 ${e.dscC !== null ? r0(e.dscC) : '—'} °C（${e.basisType === '恆溫' ? '恆溫實驗值' : '基準未標'}）`);
  }
  if (e.correctedC !== null) {
    const amount = e.catMolPct === null ? '' : `催化劑 ${Number(e.catMolPct.toPrecision(3))} mol%，`;
    lines.push(`催化劑用量修正後：${oneDecimal(e.correctedC)} °C（${amount}表中值對應 ${e.refMolPct} mol%）`);
  }
  if (e.isothermalC !== null) {
    lines.push(`恆溫換算值：${oneDecimal(e.isothermalC)} °C（硬化 ${cureTimeLabelOfMin(e.cureTimeMin)}；與 DSC 掃到起始溫度時的反應程度相同）`);
  }
  if (e.orthoFactor !== null && e.orthoFactor !== undefined && e.isothermalBeforeOrthoC !== null && e.isothermalBeforeOrthoC !== undefined) {
    lines.push(
      `酚的兩個鄰位都被取代（占酚 OH 的 ${Number(((e.orthoShare ?? 0) * 100).toPrecision(3))} %）：反應速率乘 ${Number(e.orthoFactor.toPrecision(3))}；套用前的恆溫值 ${oneDecimal(e.isothermalBeforeOrthoC)} °C（未加催化劑時才套用；依酚醛樹脂與環氧反應的單一公開體系估算）`,
    );
  }
  if (e.concShiftC !== null && e.concShiftC !== undefined && e.phenolOhMolKg !== null && e.phenolOhMolKg !== undefined) {
    const alcohol = e.alcoholOhMolKg ?? 0;
    const atLimit = Math.abs(e.concShiftC) >= CONC_SHIFT_LIMIT - 1e-9;
    lines.push(
      `酚 OH ${Number(e.phenolOhMolKg.toPrecision(3))} mol/kg${alcohol > 0 ? `、脂肪族 OH ${Number(alcohol.toPrecision(3))} mol/kg` : ''}，反應溫度修正 ${signed(e.concShiftC)} °C${atLimit ? `（已到修正上限 ± ${CONC_SHIFT_LIMIT} °C）` : ''}`,
    );
    lines.push(ONSET_CONC_LIMIT_NOTE);
  }
  if (e.userDsc) {
    lines.push(`依你的實測 DSC 起始溫度${e.tableOnsetC !== null && e.tableOnsetC !== undefined ? `（資料表的值是 ${r0(e.tableOnsetC)} °C，僅供對照）` : ''}：不做催化劑用量修正，也不套用鄰位取代與配方濃度的修正`);
  }
  // 任務 P8-45：原本獨立一列的「反應達 95 % 約需 X °C」併進這裡
  if (e.t95C !== null && e.t95C !== undefined) {
    lines.push(`反應達 95 % 約需 ${r0(e.t95C)}${e.pmC !== null ? ` ± ${r0(e.pmC)}` : ''} °C（硬化 ${cureTimeLabelOfMin(e.cureTimeMin)}，一級反應；恆溫溫度 ${oneDecimal(e.t95C)} °C）`);
  }
  if (e.eaKJMol !== null) lines.push(`活化能：${Number(e.eaKJMol.toPrecision(4))} kJ/mol${e.kas && e.kas.eKJMol !== null ? '（由你填的兩種升溫速率算出）' : ''}`);
  if (e.kas && e.kas.reason) lines.push(`兩種升溫速率不能用來算活化能：${e.kas.reason}；活化能改用資料表的值`);
  for (const n of e.notes) lines.push(n);
  if (j.sameAs) lines.push(sameAsLine(j.sameAs.name));
  lines.push(j.source !== '' ? `起始溫度的出處：${j.source}` : '起始溫度的出處：資料表沒有填');
  return lines;
}

/** 任務 P8-50：數值沿用另一條規則時的說明 */
const sameAsLine = (name: string): string => `溫度沿用『${name}』，兩者不能互相比較。`;

/** 任務 P8-50：由起始劑分解速率計算的起始溫度（沒有 DSC 欄位可顯示） */
function radicalDetailLines(name: string, j: Pick<PairJudgement, 'source' | 'sameAs'>, e: OnsetEstimate): string[] {
  const r = e.radical!;
  const lines: string[] = [`${name}：由起始劑分解速率計算`];
  lines.push(`起始劑：${r.initiatorName}（${r.initiatorClass}），用量 ${Number(r.concMolKg.toPrecision(3))} mol/kg 固體${r.concDefault ? '（預設值）' : ''}`);
  if (e.isothermalC !== null) lines.push(`恆溫起始溫度：${oneDecimal(e.isothermalC)} °C（硬化 ${cureTimeLabelOfMin(e.cureTimeMin)}內反應約 5 %）`);
  if (e.t95C !== null && e.t95C !== undefined) {
    lines.push(`反應達 95 % 約需 ${r0(e.t95C)}${e.pmC !== null ? ` ± ${r0(e.pmC)}` : ''} °C（硬化 ${cureTimeLabelOfMin(e.cureTimeMin)}，一級反應；恆溫溫度 ${oneDecimal(e.t95C)} °C）`);
  }
  lines.push(`活化能：${Number(r.eKJMol.toPrecision(4))} kJ/mol`);
  for (const n of e.notes) lines.push(n);
  lines.push(ONSET_RADICAL_NOTE);
  if (j.sameAs) lines.push(sameAsLine(j.sameAs.name));
  lines.push(`起始溫度的出處：${j.source !== '' ? j.source : ONSET_RADICAL_SOURCE}`);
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
    if (!j || !j.onsetEstimate || j.onsetC === null || j.catalystClass.includes(PHOTO_MARK) || j.photoOnly) continue;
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
    // 換算過的值有模型誤差（± 30／20／10 °C）＝估算值；直接用表中的值（沒換算）＝文獻值
    status: low.e.converted ? '估算值' : '文獻值',
    methodId: ONSET_METHOD_ID,
    meta: { onsetC: low.e.onsetC, pmC: low.e.pmC, reactionName: low.name, converted: low.e.converted, cureTimeMin: low.e.cureTimeMin },
    details: [
      many ? `共 ${rows.length} 個反應有起始溫度，列最低的一個：${low.name}` : null,
      ...rows.flatMap((r, i) => [many ? (i === 0 ? '— 最低的反應 —' : `— 其他反應 ${i} —`) : null, ...onsetDetailLines(r.name, r.j)]),
      ONSET_NOT_FULL_CURE,
      ONSET_CONVERSION_NOTE,
      ONSET_PKA_NOTE,
      ONSET_SIMILAR_NOTE,
    ],
  };
}

export function onsetEntries(result: CrosslinkResult): FormulaEntry[] {
  return [{ place: ONSET_KEY, item: onsetItem(result) }];
}
