// 「位點活性」（任務 P7-5，PLAN 7.3、7.3a；D38、D66；任務 P8-5 從成分詳細彈窗移到結果頁、條列顯示）。
// 計算由 Python 引擎完成（`/crosslink/site-activity`，經桌面橋接，沿用 I05 的做法）；這裡只送請求、顯示結果，不計算任何化學量。
// 兩個排序分開顯示、不合成單一分數：電子效應（pKa，附 σ 明細）與空間位阻（3D 相對可及表面積，幾何描述量、非文獻公式）。缺值顯示原因，不填數字。
import { useMemo } from 'react';
import { plainText } from '../results/vocabulary';
import { computeSiteActivityViaEngine, siteActivityBody, type SiteActivityData, type SiteRank, type SiteRow } from '../engine/crosslinkEngine';
import { useEngineCall } from './Layer1Cards';
import { useLatestCrosslinkResult } from './latestCrosslink';
import { ResultList, type ResultItem } from '../results/ResultList';
import { useReportProgress } from '../results/progress';
import {
  SITE_DETAIL_SUMMARY,
  SITE_ELECTRONIC_NOTE,
  SITE_NEEDS_RESULT_TEXT,
  SITE_NO_PKA_TEXT,
  SITE_NO_SITES_TEXT,
  SITE_NOT_RANKED_TEXT,
  SITE_POLYMER_NOTE,
  SITE_STERIC_NOTE,
  SITE_TWO_RANKINGS_NOTE,
} from './siteActivityText';

const fixed = (v: number, digits: number) => v.toFixed(digits);

const rankText = (r: SiteRank) => (r.rank === null ? `${SITE_NOT_RANKED_TEXT}${r.reason ? `（${r.reason}）` : ''}` : `${r.rank} / ${r.of}`);

/** 一個位點一列（任務 P8-5 條列）：名稱＝基團與原子、數值＝pKa 估算、狀態＝電子效應排名；σ 明細、可及表面積與位阻排名放可展開處 */
function siteItem(r: SiteRow, i: number, multiUnit: boolean): ResultItem {
  const p = r.pka;
  const where = `原子 ${r.atoms.map((a) => a + 1).join('、')}${multiUnit && r.unitIndex !== null ? `（單元 ${r.unitIndex + 1}）` : ''}`;
  const hasPka = p.applicable && p.quantity.status === 'predicted' && p.quantity.value !== null;
  const sigma = p.sigmaDetails.map(
    (d) => `${d.name}${d.position ? `（${d.position}）` : ''}：${d.column.startsWith('sigma_star') ? 'σ*' : 'σ'} = ${fixed(d.value, 2)}${d.approx ? '（書標為近似值）' : ''}；${d.source}`,
  );
  return {
    key: String(i),
    label: `pKa 估算— ${r.groupName}（${where}）`,
    value: hasPka ? fixed(p.quantity.value as number, 2) : null,
    unit: '',
    status: hasPka ? '估算值' : p.applicable ? 'missing' : '不適用',
    ...(p.applicable && !hasPka ? { reason: `pKa 缺值：${p.reason}` } : !p.applicable ? { reason: `不適用：${SITE_NO_PKA_TEXT}` } : {}),
    details: [
      `電子效應排名：${rankText(r.electronic)}`,
      `基團類別：${p.className ?? '—'}`,
      hasPka ? `${SITE_DETAIL_SUMMARY}：${p.equation?.text ?? ''}；${p.equation?.reference ?? ''}；${p.equation?.table ?? ''}` : null,
      ...(hasPka ? (sigma.length ? sigma : ['沒有取代基（Σ = 0）']) : []),
      hasPka ? `Σ = ${p.sigmaSum === null || p.sigmaSum === undefined ? '—' : fixed(p.sigmaSum, 2)}` : null,
    ],
  };
}

/** 位點暴露程度（相對可及表面積）一列：數值＝0（完全被遮蔽）到 1（完全暴露），位阻排名放說明 */
function sasaItem(r: SiteRow, i: number, multiUnit: boolean): ResultItem {
  const where = `原子 ${r.atoms.map((a) => a + 1).join('、')}${multiUnit && r.unitIndex !== null ? `（單元 ${r.unitIndex + 1}）` : ''}`;
  const ok = r.sasa.status === 'predicted' && r.sasa.relative !== null;
  return {
    key: `sasa-${i}`,
    label: `位點暴露程度（相對可及表面積）— ${r.groupName}（${where}）`,
    value: ok ? fixed(r.sasa.relative as number, 2) : null,
    status: ok ? '估算值' : 'missing',
    ...(ok ? {} : { reason: r.sasa.reason ?? '算不出' }),
    details: [`位阻排名：${rankText(r.steric)}（1 ＝ 最暴露）`, '0 ＝ 完全被遮蔽、1 ＝ 完全暴露；3D 構型的幾何描述量'],
  };
}

/** 結果頁的位點活性（任務 P8-5 從成分詳細視窗移到結果頁）：一個成分一段，讀分析時的交聯第 0 層結果 */
export function SiteActivityCard({ componentId, name }: { componentId: string; name: string }) {
  const latest = useLatestCrosslinkResult();
  const body = useMemo(() => siteActivityBody(latest, componentId), [latest, componentId]);
  const key = useMemo(() => (body === null ? null : JSON.stringify(body)), [body]);
  const state = useEngineCall<SiteActivityData>(key, () => computeSiteActivityViaEngine(body as Record<string, unknown>));
  const component = state?.kind === 'done' ? state.value.components[0] : null;
  useReportProgress(`site-${componentId}`, state?.kind === 'working');
  return (
    <div className="site-activity">
      <h4>{name}</h4>
      {body === null && <p role="status">{SITE_NEEDS_RESULT_TEXT}</p>}
      {body !== null && state === null && <p role="status">正在準備…</p>}
      {state?.kind === 'working' && <p role="status">計算中…</p>}
      {state?.kind === 'error' && (
        <p className="form-error" role="alert">
          {state.message}
        </p>
      )}
      {state?.kind === 'done' && component && (
        <>
          {component.status === 'missing' && <p className="crosslink-warn">缺值：{plainText(component.reason ?? '')}</p>}
          {component.status === 'ok' && component.sites.length === 0 && <p role="status">{plainText(component.reason ?? SITE_NO_SITES_TEXT)}</p>}
          {component.sites.length > 0 && (
            <ResultList
              label={`${name} 的位點活性`}
              items={component.sites.flatMap((r, i) => {
                const multi = new Set(component.sites.map((x) => x.unitIndex)).size > 1;
                return [siteItem(r, i, multi), sasaItem(r, i, multi)];
              })}
            />
          )}
          <details className="result-more">
            <summary>排序方法與限制</summary>
            <ul>
              <li>{SITE_TWO_RANKINGS_NOTE}</li>
              <li>{SITE_ELECTRONIC_NOTE}</li>
              <li>{SITE_STERIC_NOTE}</li>
              {component.isPolymer && <li>{SITE_POLYMER_NOTE}</li>}
              <li>
                {state.value.model}：{state.value.electronicTrend}；{state.value.stericTrend}
              </li>
            </ul>
          </details>
        </>
      )}
    </div>
  );
}
