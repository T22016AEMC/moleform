// 結果頁的「反應」類（任務 016、017、P7-3、P7-5；任務 P8-6 把原本的四個區塊合成一類，分五段：反應判定 → 配比 → 凝膠與網路 → 固化 → 位點活性）。
// 標題與說明不把反應寫死成交聯：反應規則表含交聯、鏈延長、封端、鏈增長、自反應等；不支援凝膠計算的反應體系寫明不計算，不留空。
// 依 D09，畫面不顯示各成分的官能基數量、當量與分子量；判定只依結構與反應規則表的計數（D17）。計算由引擎完成，反應原子標記圖由 Worker 的 RDKit.js 繪製。
import { REACTION_SEGMENT_ITEMS } from '../results/selection';
import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { MESSAGE_PENDING_REVIEW, PAIR_KIND_LABEL, type CrosslinkComponent, type CrosslinkResult, type Verdict } from '../../core/crosslink/types';
import { DEFAULT_MARK_COLOR } from '../../core/crosslink/draw';
import { pairedGroupIds } from '../../core/crosslink/pairedGroups';
import type { Formulation } from '../../core/formulation/types';
import { analyzeCrosslinkViaEngine } from '../engine/crosslinkEngine';
import { ResultList } from '../results/ResultList';
import { useReportProgress } from '../results/progress';
import { GEL_NOT_COMPUTED, NO_REACTION_TEXT, plainText, REACTION_SEGMENTS, unsupportedKind } from '../results/vocabulary';
import { CureSegmentBody } from './CureCard';
import { layer1Problem, NetworkSegmentBody, StoichSegmentBody, useLayer1 } from './Layer1Cards';
import { SiteActivityCard } from './SiteActivityCard';
import { setLatestCrosslinkResult } from './latestCrosslink';
import './crosslink.css';

const RECALC_DELAY_MS = 300;

/** 反應判定的白話（不出現內部層次名稱） */
export const VERDICT_TEXT: Record<Verdict, string> = {
  network: '會反應，具形成網路的結構條件（是否凝膠與交聯程度見「凝膠與網路」）',
  chain: '會反應，具鏈延長的結構條件（不形成網路）',
  capping: '會反應，具封端／接枝的結構條件（不形成網路）',
  undetermined: '無法判定（聚合物缺少分子量）',
  catalyst: '催化劑觸發的反應（催化劑不計當量，不判定網路）',
  none: '不會反應',
};

/** 配方的成分（Solid 與 Liquid），只取反應分析需要的欄位 */
function componentsOf(f: Formulation | null): CrosslinkComponent[] {
  if (!f) return [];
  return [...f.solid.components, ...f.liquid.components]
    .filter((c) => c.canonicalSmiles.trim() !== '')
    .map((c) => ({
      id: c.id,
      name: c.name.trim() || c.canonicalSmiles,
      canonicalSmiles: c.canonicalSmiles,
      ...(c.molfile ? { molfile: c.molfile } : {}),
      category: c.category,
      ...(c.polymer ? { polymer: c.polymer } : {}),
    }));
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
  scanOptionIndex: number;
  scanMinText: string;
  scanMaxText: string;
  scanPointsText: string;
  /** 「要算哪些」沒勾的項目（任務 P8-9）：沒勾的反應段不顯示（需要的中間結果照算） */
  deselected?: readonly string[];
}

function Segment({ index, children }: { index: number; children: ReactNode }) {
  return (
    <div className="result-segment" data-segment={REACTION_SEGMENTS[index]}>
      <h3>
        {index + 1}. {REACTION_SEGMENTS[index]}
      </h3>
      {children}
    </div>
  );
}

/** 某段不能計算時的一列：反應體系不適用／沒有反應 → 不適用；缺資料 → 缺值並寫怎麼補 */
function NotComputed({ label, reason, systemText }: { label: string; reason: string; systemText: string }) {
  const kind = unsupportedKind(reason);
  const text = kind === 'system' ? systemText : kind === 'none' ? `${NO_REACTION_TEXT}，不計算` : reason;
  return (
    <ResultList
      label={label}
      items={[
        {
          key: `${label}-na`,
          label,
          value: null,
          status: kind === 'data' ? 'missing' : '不適用',
          reason: kind === 'data' ? text : `不適用：${text}`,
          details: [`原因：${reason}`],
        },
      ]}
    />
  );
}

export function ReactionCategoryContent({ formulation, settings }: { formulation: Formulation | null; settings: CrosslinkSettings }) {
  const components = useMemo(() => componentsOf(formulation), [formulation]);
  const key = useMemo(() => JSON.stringify(components), [components]);
  const [state, setState] = useState<State>({ kind: 'empty' });

  useEffect(() => {
    if (components.length === 0) {
      setState({ kind: 'empty' });
      return;
    }
    let cancelled = false;
    setState((s) => (s.kind === 'done' ? s : { kind: 'working' }));
    const timer = setTimeout(() => {
      void analyzeCrosslinkViaEngine(components, accentColor()).then((outcome) => {
        if (cancelled) return;
        setState(outcome.ok ? { kind: 'done', result: outcome.value.result, svgs: outcome.value.svgs } : { kind: 'error', message: outcome.error });
      });
    }, RECALC_DELAY_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // components 由 key 決定內容；key 不變時不重算
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  useReportProgress('layer0', state.kind === 'working');
  useEffect(() => {
    setLatestCrosslinkResult(state.kind === 'done' ? state.result : null);
  }, [state]);

  if (state.kind === 'empty') return <p className="structure-placeholder">配方裡還沒有成分。請先在配方頁加入成分。</p>;
  if (state.kind === 'working') return <p role="status">分析中…</p>;
  if (state.kind === 'error') {
    return (
      <div className="error" role="alert">
        <p>無法完成反應分析：{state.message}</p>
      </div>
    );
  }
  return <ReactionSegments result={state.result} svgs={state.svgs} formulation={formulation} settings={settings} />;
}

function ReactionSegments({ result, svgs, formulation, settings }: { result: CrosslinkResult; svgs: Record<string, string>; formulation: Formulation | null; settings: CrosslinkSettings }) {
  const l = useLayer1(result, formulation, settings);
  const problem = layer1Problem(l);
  const waiting = l.prepState !== null && l.prepState.kind === 'working';
  const show = (i: number) => !(settings.deselected ?? []).includes(REACTION_SEGMENT_ITEMS[i]);
  const siteComponents = (formulation ? [...formulation.solid.components, ...formulation.liquid.components] : []).filter((c) => c.canonicalSmiles.trim() !== '');
  return (
    <>
      {show(0) && <Segment index={0}>
        <VerdictSegment result={result} svgs={svgs} />
      </Segment>}
      {show(1) && <Segment index={1}>
        {waiting ? <p role="status">計算中…</p> : problem !== null ? <NotComputed label="理論配比" reason={problem} systemText="此反應體系不計算理論配比與配比掃描" /> : <StoichSegmentBody l={l} settings={settings} />}
      </Segment>}
      {show(2) && <Segment index={2}>
        {waiting ? <p role="status">計算中…</p> : problem !== null ? <NotComputed label="凝膠點（轉化率）" reason={problem} systemText={GEL_NOT_COMPUTED} /> : <NetworkSegmentBody l={l} />}
      </Segment>}
      {show(3) && <Segment index={3}>
        <CureSegmentBody result={result} formulation={formulation} tempText={settings.cureTempText} />
      </Segment>}
      {show(4) && <Segment index={4}>
        {siteComponents.length === 0 ? <p className="structure-placeholder">配方裡還沒有成分。</p> : siteComponents.map((c) => <SiteActivityCard key={c.id} componentId={c.id} name={c.name || '（未命名）'} />)}
      </Segment>}
    </>
  );
}

function VerdictSegment({ result, svgs }: { result: CrosslinkResult; svgs: Record<string, string> }) {
  const pending = result.pendingReview.rules.length > 0 || result.pendingReview.groups.length > 0;
  const shown = result.components.filter((c) => svgs[c.id]);
  return (
    <>
      {pending && (
        <p className="structure-notice crosslink-pending" role="status">
          {MESSAGE_PENDING_REVIEW}
        </p>
      )}
      {result.warnings.length > 0 && (
        <ul className="form-issues" aria-label="警告">
          {result.warnings.map((w) => (
            <li key={w} className="form-warning" role="status">
              {plainText(w)}
            </li>
          ))}
        </ul>
      )}
      <ResultList
        label="反應判定"
        items={[
          {
            key: 'verdict',
            label: '反應判定（是否反應、能否形成網路）',
            value: VERDICT_TEXT[result.verdict],
            status: '換算值',
            details: [`方法：${plainText(result.modelName)}`, '依結構與反應規則表的官能基計數判定，不判斷反應會不會實際發生'],
          },
        ]}
      />
      <h4>會發生的反應</h4>
      {result.pairs.length === 0 ? (
        <p className="structure-placeholder">{NO_REACTION_TEXT}（沒有可配對的反應官能基）。</p>
      ) : (
        <ResultList
          label="會發生的反應"
          items={result.pairs.map((p) => ({
            key: `${p.ruleId}-${p.a.componentId}-${p.b?.componentId ?? ''}`,
            label: p.b && !p.self ? `${p.a.name} × ${p.b.name}` : `${p.a.name}（自反應）`,
            value: `${p.reactionLabel}：${PAIR_KIND_LABEL[p.kind]}`,
            status: '換算值',
            ...(p.catalyst.status === 'missing' ? { reason: p.catalyst.message } : {}),
            details: [`催化劑：${p.catalyst.message}`, `溫度：${p.temperature}`, `反應規則：${p.ruleId}`],
          }))}
        />
      )}
      <h4>不參與反應的成分</h4>
      {result.nonParticipants.length === 0 ? (
        <p className="result-plain">（無）</p>
      ) : (
        <ul>
          {result.nonParticipants.map((n) => (
            <li key={n.id}>{n.name}</li>
          ))}
        </ul>
      )}
      {shown.length > 0 && (
        <>
          <h4>反應位置（結構圖）</h4>
          <p className="crosslink-notes">以強調色標出參與反應的原子；編號是各單元內的原子編號（與成分詳細視窗一致）。圖上的 * 是重複單元的連接點。</p>
          {shown.map((c) => (
            <ReactionComponent key={c.id} c={c} svgs={svgs} paired={pairedGroupIds(result, c.id)} />
          ))}
        </>
      )}
    </>
  );
}

/** 一個成分一組：共聚物的各單元在同一組內，標比例；沒有反應位點的單元寫明 */
function ReactionComponent({ c, svgs, paired }: { c: CrosslinkResult['components'][number]; svgs: Record<string, string>; paired: string[] }) {
  const units = c.units && c.units.length > 1 ? c.units : null;
  const count = units ? units.length : 1;
  const title = units ? `${c.name}（共聚物，${count} 個單元）` : c.isPolymer ? `${c.name}（聚合物，重複單元）` : c.name;
  const hasSites = (k: number) => {
    const groups = units ? units[k].groups : c.groups;
    return groups.some((g) => paired.includes(g.groupId) && g.sites.length > 0);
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
