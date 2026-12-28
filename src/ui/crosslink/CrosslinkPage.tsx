// 結果頁的「反應」類（任務 016、017、P7-3、P7-5；任務 P8-6 把原本的四個區塊合成一類，分五段：反應判定 → 配比 → 凝膠與網路 → 固化 → 位點活性）。
// 標題與說明不把反應寫死成交聯：反應規則表含交聯、鏈延長、封端、鏈增長、自反應等；不支援凝膠計算的反應體系寫明不計算，不留空。
// 依 D09，畫面不顯示各成分的官能基數量、當量與分子量；判定只依結構與反應規則表的計數（D17）。計算由引擎完成，反應原子標記圖由 Worker 的 RDKit.js 繪製。
import { REACTION_SEGMENT_ITEMS } from '../results/selection';
import { useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { MESSAGE_PENDING_REVIEW, PAIR_KIND_LABEL, type CrosslinkComponent, type CrosslinkResult, type MotifHit, type PairResult, type Verdict } from '../../core/crosslink/types';
import { DEFAULT_MARK_COLOR } from '../../core/crosslink/draw';
import { pairedGroupIds } from '../../core/crosslink/pairedGroups';
import type { Formulation } from '../../core/formulation/types';
import { analyzeCrosslinkViaEngine, crosslinkComponentsOf } from '../engine/crosslinkEngine';
import { cureTimeLabelOfMin, cureTimeMinOf, dscCalibrationOf } from './cureText';
import { onsetDetailLines, onsetEntries, onsetText } from './onsetItem';
import type { ResultItem } from '../results/ResultList';
import { usePublishResults } from '../results/ResultsLayout';
import type { FormulaEntry, ResultsBundle } from '../results/layout';
import { useReportProgress } from '../results/progress';
import { NO_REACTION_TEXT, plainText, unsupportedKind } from '../results/vocabulary';
import { CurePublisher } from './CureCard';
import { conversionGapNote } from './kineticsItems';
import { layer1Problem, Layer1Publisher, parseNumber, ScanSection, useLayer1, type ScanSettingsInput } from './Layer1Cards';
import { setLatestCrosslinkResult } from './latestCrosslink';
import './crosslink.css';

const RECALC_DELAY_MS = 300;

/** 反應判定的白話（不出現內部層次名稱） */
export const VERDICT_TEXT: Record<Verdict, string> = {
  network: '會反應，具形成網路的結構條件',
  chain: '會反應，具鏈延長的結構條件（不形成網路）',
  capping: '會反應，具封端／接枝的結構條件（不形成網路）',
  undetermined: '無法判定（聚合物缺少分子量）',
  catalyst: '催化劑觸發的反應（催化劑不計當量，不判定網路）',
  none: '沒有反應配對', // 任務 P8-46：只是引擎沒給判定文字時的備用；「不會反應」只由引擎在真的沒有反應基團時寫
};

/** 任務 P8-46：反應位置圖上淡色標記的圖說 */
export const MOTIF_LEGEND = '淡色標記：認得但尚未計入的反應基團。';

/** 配方的成分（Solid 與 Liquid），只取反應分析需要的欄位 */
export const componentsOf: (f: Formulation | null) => CrosslinkComponent[] = crosslinkComponentsOf;

/** 分析設定的硬化溫度（°C）：留空或不合規定（設定面板另有提示）為 null＝沒設定，反應判定不比較溫度（任務 P8-21） */
export function cureTempOf(text: string): number | null {
  if (text.trim() === '') return null;
  const v = parseNumber(text);
  return Number.isFinite(v) && v > -273.15 && v <= 2000 ? v : null;
}

/** theme.css 的強調色（反應原子標記用） */
function accentColor(): string {
  try {
    return getComputedStyle(document.documentElement).getPropertyValue('--color-accent').trim() || DEFAULT_MARK_COLOR;
  } catch {
    return DEFAULT_MARK_COLOR;
  }
}

type State =
  | { kind: 'empty' }
  | { kind: 'working' }
  | { kind: 'error'; message: string }
  | { kind: 'done'; result: CrosslinkResult; svgs: Record<string, string> };

/** 會改變反應計算結果的輸入（配方頁的分析設定） */
export interface CrosslinkSettings {
  conversionText: string;
  cureTempText: string;
  /** 任務 P8-45：硬化時間（秒；原本是分鐘）；舊專案檔沒有這欄用 3600（升級前的 60 分鐘） */
  cureTimeSecText?: string;
  /** 任務 P8-44 B5：實測 DSC 校正（選填）；舊專案檔沒有這三欄＝不校正 */
  dscOnsetText?: string;
  dscRateText?: string;
  dscRuleId?: string;
  /** 任務 P8-45：第二組 DSC（選填） */
  dscOnset2Text?: string;
  dscRate2Text?: string;
  /** 任務 P8-40：分解溫度的定義（99、98、95、90、50）；舊專案檔沒有這欄用 95 */
  tdLevel?: number;
  scanOptionIndex: number;
  scanMinText: string;
  scanMaxText: string;
  scanPointsText: string;
  /** 「要算哪些」沒勾的項目（任務 P8-9）：沒勾的反應段不顯示（需要的中間結果照算） */
  deselected?: readonly string[];
}

/**
 * 反應（任務 P8-16：交給結果頁版面）。反應判定、凝膠與網路、配比、固化交給配方物性與成分明細；
 * 找最佳配比顯示在優化頁（scanSlot），設定也在優化頁（scanSettings，改了直接重算）。
 */
export function ReactionCategoryContent({ formulation, settings, scanSlot = null, scanSettings, quiet = false }: { formulation: Formulation | null; settings: CrosslinkSettings; scanSlot?: HTMLElement | null; scanSettings: ScanSettingsInput; quiet?: boolean }) {
  const components = useMemo(() => componentsOf(formulation), [formulation]);
  const cureTempC = useMemo(() => cureTempOf(settings.cureTempText), [settings.cureTempText]);
  const cureTimeMin = useMemo(() => cureTimeMinOf(settings.cureTimeSecText), [settings.cureTimeSecText]);
  // 任務 P8-39：催化劑用量修正要用各成分的質量，配方的用量改了也要重算反應判定
  const amountsKey = useMemo(() => JSON.stringify(formulation === null ? null : [formulation.solid.unit, formulation.solid.components.map((c) => [c.id, c.amount, c.isResin === true])]), [formulation]);
  const dscOnset = useMemo(() => dscCalibrationOf(settings.dscOnsetText, settings.dscRateText, settings.dscRuleId, settings.dscOnset2Text, settings.dscRate2Text), [settings.dscOnsetText, settings.dscRateText, settings.dscRuleId, settings.dscOnset2Text, settings.dscRate2Text]);
  const key = useMemo(() => JSON.stringify({ components, cureTempC, cureTimeMin, amountsKey, dscOnset }), [components, cureTempC, cureTimeMin, amountsKey, dscOnset]);
  const [state, setState] = useState<State>({ kind: 'empty' });

  useEffect(() => {
    if (components.length === 0) {
      setState({ kind: 'empty' });
      return;
    }
    let cancelled = false;
    setState((s) => (s.kind === 'done' ? s : { kind: 'working' }));
    const timer = setTimeout(() => {
      void analyzeCrosslinkViaEngine(components, accentColor(), cureTempC, { cureTimeMin, formulation, dscOnset }).then((outcome) => {
        if (cancelled) return;
        setState(outcome.ok ? { kind: 'done', result: outcome.value.result, svgs: outcome.value.svgs } : { kind: 'error', message: outcome.error });
      });
    }, RECALC_DELAY_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // components 與硬化溫度由 key 決定內容；key 不變時不重算
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  useReportProgress('layer0', state.kind === 'working');
  useEffect(() => {
    // 任務 P8-31：優化頁掃描點的重算（quiet）不動這個共用狀態（分子工具與成分彈窗的反應原子標記讀它）
    if (!quiet) setLatestCrosslinkResult(state.kind === 'done' ? state.result : null);
  }, [state, quiet]);

  const bundle = useMemo<ResultsBundle | null>(() => {
    if (state.kind === 'error') return { formula: [{ place: 'verdict', item: { key: 'verdict', label: '反應判定', value: null, status: 'missing', reason: `無法完成反應分析：${state.message}` } }] };
    return null;
  }, [state]);
  usePublishResults('reaction-error', bundle);
  if (state.kind !== 'done') return null;
  return <ReactionParts result={state.result} svgs={state.svgs} formulation={formulation} settings={settings} scanSlot={scanSlot} scanSettings={scanSettings} />;
}

function ReactionParts({ result, svgs, formulation, settings, scanSlot, scanSettings }: { result: CrosslinkResult; svgs: Record<string, string>; formulation: Formulation | null; settings: CrosslinkSettings; scanSlot: HTMLElement | null; scanSettings: ScanSettingsInput }) {
  const l = useLayer1(result, formulation, settings);
  const problem = layer1Problem(l);
  const waiting = l.prepState !== null && l.prepState.kind === 'working';
  const assumed = result.reactionJudgement?.assumed === true;
  // 任務 P8-45：硬化動力學估算的反應程度與「反應完成度」設定差超過 5 個百分點時，凝膠與網路的說明加一行
  const [estimatedPct, setEstimatedPct] = useState<number | null>(null);
  const conversionNote = useMemo(() => (l.convValid ? conversionGapNote(l.conv, estimatedPct) : null), [l.convValid, l.conv, estimatedPct]);
  const show = (i: number) => !(settings.deselected ?? []).includes(REACTION_SEGMENT_ITEMS[i]);
  const verdict = useMemo<ResultsBundle | null>(() => (show(0) ? { formula: [{ place: 'verdict', item: verdictItem(result, svgs) }, ...pairDetailEntries(result)] } : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [result, svgs, settings.deselected]);
  // 任務 P8-39：交聯起始溫度（「要算哪些」有勾才顯示）
  const onset = useMemo<ResultsBundle | null>(() => ((settings.deselected ?? []).includes('reaction.onset') ? null : { formula: onsetEntries(result) }), [result, settings.deselected]);
  usePublishResults('onset', onset);
  usePublishResults('verdict', verdict);
  return (
    <>
      {!waiting && (show(1) || show(2)) && <Layer1Publisher l={l} problem={problem} formulation={formulation} showStoich={show(1)} showNetwork={show(2)} assumed={assumed} conversionNote={conversionNote} />}
      {show(3) && <CurePublisher result={result} formulation={formulation} tempText={settings.cureTempText} tdLevel={settings.tdLevel} assumed={assumed} onEstimate={setEstimatedPct} />}
      {scanSlot && show(1) && createPortal(waiting ? <p role="status">計算中…</p> : problem !== null ? <p className="structure-notice">{unsupportedKind(problem) === 'data' ? `無法計算：${problem}` : '此反應體系不計算配比，沒有最佳配比可找。'}</p> : <ScanSection l={l} s={scanSettings} />, scanSlot)}
    </>
  );
}

/** 反應判定一列：值是白話結論；會發生的反應、不參與的成分、反應位置圖放在點開的說明 */
export function verdictItem(result: CrosslinkResult, svgs: Record<string, string>): ResultItem {
  const pending = result.pendingReview.rules.length > 0 || result.pendingReview.groups.length > 0;
  const shown = result.components.filter((c) => svgs[c.id]);
  return {
    key: 'verdict',
    label: '反應判定',
    // 任務 P8-21：有溫度與催化劑判定時，一句話寫判定（每個配對的細節在「反應細節」）
    // 任務 P8-46：沒有配對時由引擎依三種情況寫（缺搭配成分／尚未支援的反應基團／沒有反應基團，不會反應）；只有第 3 種可以寫「不會反應」
    value: result.reactionJudgement?.text ?? VERDICT_TEXT[result.verdict],
    status: '換算值',
    methodId: result.reactionJudgement && result.pairs.length > 0 ? 'reaction.temperature_check' : 'reaction.rule_table',
    // 優化頁「問題提示」讀這些欄位：沒有配對、或有配對但另有缺搭配的官能基
    // 只放「缺少搭配成分：…」那一種（已寫成「配方有…但程式還沒支援」或「可能自行聚合」的不再建議）
    meta: { unpairedKind: result.reactionJudgement?.unpaired?.kind ?? null, missingPartners: JSON.stringify((result.reactionJudgement?.unpaired?.missing ?? []).filter((m) => m.clause.startsWith('缺少搭配成分')).map((m) => ({ group: m.groupName, needs: m.needs, component: m.componentName }))) },
    chart:
      shown.length > 0 ? (
        <div className="verdict-figures">
          <p className="crosslink-notes">
            反應位置：以強調色標出參與反應的原子；編號是各單元內的原子編號（與成分詳細視窗一致）。圖上的 * 是重複單元的連接點。
            {(result.reactiveMotifs ?? []).length > 0 ? MOTIF_LEGEND : ''}
          </p>
          {shown.map((c) => (
            <ReactionComponent key={c.id} c={c} svgs={svgs} paired={pairedGroupIds(result, c.id)} motifs={result.reactiveMotifs?.find((m) => m.componentId === c.id)?.motifs ?? []} />
          ))}
        </div>
      ) : undefined,
    details: [
      result.reactionJudgement ? `結構判定：${VERDICT_TEXT[result.verdict]}` : null,
      result.reactionJudgement ? `硬化溫度：${result.reactionJudgement.cureTempC === null ? '未設定（只判斷催化劑，不比較溫度）' : `${result.reactionJudgement.cureTempC} °C`}` : null,
      ...(result.reactionJudgement?.unpaired?.notes ?? []),
      ...(result.pairs.length === 0
        ? [`${NO_REACTION_TEXT}（沒有可配對的反應官能基）`]
        : result.pairs.map((p) => `會發生的反應：${p.b && !p.self ? `${p.a.name} × ${p.b.name}` : `${p.a.name}（自反應）`}—${p.reactionLabel}：${PAIR_KIND_LABEL[p.kind]}；催化劑：${p.catalyst.message}；溫度：${p.temperature}；反應規則：${p.ruleId}`)),
      `不參與反應的成分：${result.nonParticipants.length === 0 ? '（無）' : result.nonParticipants.map((n) => n.name).join('、')}`,
      ...result.warnings.map((w) => `提醒：${plainText(w)}`),
      pending ? MESSAGE_PENDING_REVIEW : null,
      `方法：${plainText(result.modelName)}`,
      '依結構與反應規則表的官能基計數判定，不判斷反應會不會實際發生',
    ],
  };
}

/** 反應細節（任務 P8-21）：每個配對一列，列出判定、所用起始溫度與它代表什麼、出處、備註、催化劑是否已加入與命中的成分 */
export function pairDetailEntries(result: CrosslinkResult): FormulaEntry[] {
  return result.pairs.flatMap((p, i) => (p.judgement ? [{ place: 'rxn-pair', sub: i, item: pairDetailItem(p, i) }] : []));
}

function pairDetailItem(p: PairResult, i: number): ResultItem {
  const j = p.judgement!;
  const c = p.catalyst;
  const who = p.b && !p.self ? `${p.a.name} × ${p.b.name}` : `${p.a.name}（自反應）`;
  const est = j.onsetEstimate ?? null;
  const onset =
    j.onsetC === null
      ? '沒有起始溫度資料'
      : `${j.onsetKind === 'catalyzed' ? '有催化' : '無催化'}時的起始溫度 ${est ? onsetText(est) : `${j.onsetC} °C`}${j.basis !== '' ? `：${j.basis}` : ''}`;
  const catalyst =
    j.catalystRole === '不需'
      ? '催化劑：這個反應不需要催化劑'
      : `催化劑：${j.catalystRole === '必需' ? '必需' : '可加速'}「${j.catalystClass}」；${j.catalystAdded ? `已加入（${j.catalystHits.map((h) => h.name).join('、')}）` : j.photoOnly ? `配方沒有這一類成分，但有光酸產生劑（${(j.photoHits ?? []).map((h) => h.name).join('、')}），照光後才會產生酸` : `配方沒有這一類成分${j.catalystNote ? `；${j.catalystNote}` : ''}`}`;
  return {
    key: `rxn-pair-${p.ruleId}-${i}`,
    label: `反應配對— ${j.reactionName}`,
    value: j.text,
    status: '換算值',
    methodId: 'reaction.temperature_check',
    // 任務 P8-31：優化頁的建議規則（A1）讀這些欄位
    meta: { level: j.level, text: j.text, reactionName: j.reactionName, catalystRole: j.catalystRole, catalystClass: j.catalystClass, catalystAdded: j.catalystAdded || j.photoOnly === true, onsetC: j.onsetC, onsetPmC: j.onsetPmC ?? null, cureTempC: j.cureTempC },
    details: [
      `成分：${who}`,
      `判定：${j.text}`,
      `硬化溫度：${j.cureTempC === null ? '未設定' : `${j.cureTempC} °C`}`,
      `起始溫度：${onset}`,
      ...(est ? onsetDetailLines(j.reactionName, j) : []).filter((l) => !l.startsWith('起始溫度的出處：')),
      `硬化時間：${cureTimeLabelOfMin(j.cureTimeMin ?? 60)}`,
      catalyst,
      c.categoryNote ?? null,
      // 不用「出處：」開頭：結果頁的說明會把這種通用開頭的行收進「計算方法」頁，而這裡的出處是每條規則各自的
      j.source !== '' ? `起始溫度的出處：${j.source}` : '起始溫度的出處：資料表沒有填',
      j.notes !== '' ? `備註：${j.notes}` : null,
      `審核狀態：${j.reviewStatus}`,
      `反應規則：${p.ruleId}`,
    ],
  };
}

/** 一個成分一組：共聚物的各單元在同一組內，標比例；沒有反應位點的單元寫明 */
function ReactionComponent({ c, svgs, paired, motifs }: { c: CrosslinkResult['components'][number]; svgs: Record<string, string>; paired: string[]; motifs: MotifHit[] }) {
  const units = c.units && c.units.length > 1 ? c.units : null;
  const count = units ? units.length : 1;
  const title = units ? `${c.name}（共聚物，${count} 個單元）` : c.isPolymer ? `${c.name}（聚合物，重複單元）` : c.name;
  const hasSites = (k: number) => {
    const groups = units ? units[k].groups : c.groups;
    return groups.some((g) => paired.includes(g.groupId) && g.sites.length > 0) || motifs.some((m) => (units ? (m.unitSites?.[k] ?? []).length > 0 : m.sites.length > 0));
  };
  const figures = Array.from({ length: count }, (_, k) => {
    const svg = svgs[k === 0 ? c.id : `${c.id}#${k}`];
    if (!svg) return null;
    const caption = units ? `單元 ${k + 1}：${Number((units[k].molFraction * 100).toFixed(2))} mol%` : c.isPolymer ? '重複單元' : '';
    return (
      <figure key={k} className="crosslink-figure">
        <div className="crosslink-svg" role="img" aria-label={`${c.name}${units ? ` 單元 ${k + 1}` : ''} 的反應位置圖`} dangerouslySetInnerHTML={{ __html: svg }} />
        <figcaption>
          {caption}
          {units && !hasSites(k) ? <><br />此單元沒有參與反應的位點</> : null}
        </figcaption>
      </figure>
    );
  });
  const ends = [1, 2].flatMap((n) => {
    const svg = svgs[`${c.id}@end${n}`];
    return svg
      ? [
          <figure key={`end${n}`} className="crosslink-figure">
            <div className="crosslink-svg" role="img" aria-label={`${c.name} 端基 ${n} 的反應位置圖`} dangerouslySetInnerHTML={{ __html: svg }} />
            <figcaption>端基 {n}</figcaption>
          </figure>,
        ]
      : [];
  });
  return (
    <div className="reaction-component">
      <h4>{title}</h4>
      <div className="reaction-units">
        {figures}
        {ends}
      </div>
    </div>
  );
}
