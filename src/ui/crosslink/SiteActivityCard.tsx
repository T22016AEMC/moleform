// 「位點活性」（任務 P7-5，PLAN 7.3、7.3a；D38、D66；任務 P8-5 從成分詳細彈窗移到結果頁、條列顯示）。
// 計算由 Python 引擎完成（`/crosslink/site-activity`，經桌面橋接，沿用 I05 的做法）；這裡只送請求、顯示結果，不計算任何化學量。
// 兩個排序分開顯示、不合成單一分數：電子效應（任務 P8-14 起為 xtb 的 Fukui 指數；pKa 另列為參考值）與空間位阻（3D 相對可及表面積，幾何描述量、非文獻公式）。缺值顯示原因，不填數字。
import { useMemo } from 'react';
import { plainText } from '../results/vocabulary';
import { computeSiteActivityViaEngine, siteActivityBody, type SiteActivityData, type SiteElectronic, type SiteRank, type SiteRow } from '../engine/crosslinkEngine';
import { useEngineCall } from './Layer1Cards';
import { useLatestCrosslinkResult } from './latestCrosslink';
import type { ResultItem } from '../results/ResultList';
import { usePublishResults } from '../results/ResultsLayout';
import type { DetailEntry, ResultsBundle } from '../results/layout';
import { useReportProgress } from '../results/progress';
import {
  SITE_DETAIL_SUMMARY,
  SITE_ELECTRONIC_NOTE,
  SITE_NO_PKA_TEXT,
  SITE_NO_SITES_TEXT,
  SITE_NOT_RANKED_TEXT,
  SITE_PKA_NOTE,
  SITE_POLYMER_NOTE,
  SITE_STERIC_NOTE,
  SITE_TWO_RANKINGS_NOTE,
} from './siteActivityText';

const fixed = (v: number, digits: number) => v.toFixed(digits);

const rankText = (r: SiteRank) => (r.rank === null ? `${SITE_NOT_RANKED_TEXT}${r.reason ? `（${r.reason}）` : ''}` : `${r.rank} / ${r.of}`);

const siteWhere = (r: SiteRow, multiUnit: boolean) => `原子 ${r.atoms.map((a) => a + 1).join('、')}${multiUnit && r.unitIndex !== null ? `（單元 ${r.unitIndex + 1}）` : ''}`;

/** 電子效應一列（任務 P8-14）：數值＝Fukui 指數（親電 f(+)、親核 f(−)），狀態＝排名；角色由反應規則表導出 */
function fukuiItem(r: SiteRow, e: SiteElectronic, i: number, j: number, multiUnit: boolean): ResultItem {
  const ok = e.status === 'predicted' && e.value !== null;
  const roleText = e.role === 'electrophile' ? '親電' : e.role === 'nucleophile' ? '親核' : null;
  return {
    key: `fukui-${i}-${j}`,
    label: roleText ? `電子效應（Fukui 指數 ${e.index}，${roleText}位點）— ${r.groupName}（${siteWhere(r, multiUnit)}）` : `電子效應（Fukui 指數）— ${r.groupName}（${siteWhere(r, multiUnit)}）`,
    value: ok ? fixed(e.value as number, 3) : null,
    unit: '',
    status: ok ? '參考趨勢' : 'missing',
    ...(ok ? {} : { reason: e.reason ?? '算不出' }),
    ...(ok ? { methodId: 'site.fukui' } : {}),
    details: [
      `電子效應排名：${rankText(e)}`,
      e.direction ?? null,
      ok ? `說明：Fukui 指數（xtb GFN2-xTB）；用 ${e.index}；位點的反應原子 ${e.atoms.map((a) => a + 1).join('、')} 的值 ${e.atomValues.map((v) => fixed(v, 3)).join('、')}，取最大者` : null,
      ok && e.equivalentSites && e.equivalentSites > 1 ? `與對稱等價位點相同：有 ${e.equivalentSites} 個對稱等價的位點，共用最大的 Fukui 指數 ${fixed(e.rankValue ?? (e.value as number), 3)}（最先反應的位點，不取平均），同名次${typeof e.ownValue === 'number' && Math.abs(e.ownValue - (e.value as number)) > 1e-9 ? `；此位點自己的值 ${fixed(e.ownValue, 3)}` : ''}` : null,
    ],
  };
}

/** pKa 一列（參考值，不參與電子效應排序）：Hammett／Taft 優先，算不出用 pkasolver（任務 P8-15）；± ＝該方法在 Perrin 實驗值檢驗的平均絕對誤差；對稱等價位點共用數值 */
function siteItem(r: SiteRow, i: number, multiUnit: boolean): ResultItem {
  const p = r.pka;
  const where = siteWhere(r, multiUnit);
  const hasPka = p.applicable && p.quantity.status === 'predicted' && p.quantity.value !== null;
  const sigma = p.sigmaDetails.map(
    (d) => `${d.name}${d.position ? `（${d.position}）` : ''}：${d.column.startsWith('sigma_star') ? 'σ*' : 'σ'} = ${fixed(d.value, 2)}${d.approx ? '（書標為近似值）' : ''}；${d.source}`,
  );
  const alt =
    p.alternative && p.alternative.value !== null
      ? `${p.alternative.method === 'pkasolver' ? 'pkasolver' : 'Hammett／Taft'} 的值（參考）：${fixed(p.alternative.value, 2)}${p.alternative.uncertainty ? `（± ${fixed(p.alternative.uncertainty.value, 2)}）` : ''}`
      : null;
  const methodName = p.method === 'pkasolver' ? 'pkasolver' : p.method === 'hammett_taft' ? 'Hammett／Taft' : undefined;
  return {
    key: String(i),
    label: `pKa 估算— ${r.groupName}（${where}）`,
    value: hasPka ? fixed(p.quantity.value as number, 2) : null,
    unit: '',
    status: hasPka ? '估算值' : p.applicable ? 'missing' : '不適用',
    ...(p.applicable && !hasPka ? { reason: `pKa 缺值：${p.reason}` } : !p.applicable ? { reason: `不適用：${SITE_NO_PKA_TEXT}` } : {}),
    ...(hasPka && p.method === 'pkasolver' ? { methodId: 'pka.pkasolver' } : hasPka && p.method === 'hammett_taft' ? { methodId: 'pka.hammett_taft' } : {}),
    ...(hasPka && p.uncertainty ? { pm: fixed(p.uncertainty.value, 2) } : {}),
    details: [
      `基團類別：${p.className ?? '—'}`,
      hasPka && p.uncertainty ? p.uncertainty.text : null,
      hasPka ? `用的方法：${methodName ?? '—'}${p.uncertainty ? `，± ${fixed(p.uncertainty.value, 2)}` : ''}` : null,
      hasPka && p.symmetryNote
        ? `${p.symmetryNote}（${p.equivalentSites ?? 2} 個對稱等價位點共用第一個解離的 pKa（最低的值）${fixed(p.quantity.value as number, 2)}，代表起始反應時的酸性，不取平均${typeof p.ownValue === 'number' && Math.abs(p.ownValue - (p.quantity.value as number)) > 1e-9 ? `；第二個值（此位點自己的值）${fixed(p.ownValue, 2)}` : ''}）`
        : null,
      hasPka && p.ensembleStd !== undefined ? `pkasolver 25 個模型的標準差：${fixed(p.ensembleStd, 2)}` : null,
      hasPka && p.method === 'pkasolver' && p.fallbackReason ? `改用 pkasolver 的原因：${p.fallbackReason}` : null,
      hasPka ? `${SITE_DETAIL_SUMMARY}：${p.equation?.text ?? ''}；${p.equation?.reference ?? ''}${p.equation?.table && p.equation.table !== '—' ? `；${p.equation.table}` : ''}` : null,
      hasPka ? alt : null,
      ...(hasPka && p.method === 'hammett_taft' ? (sigma.length ? sigma : ['沒有取代基（Σ = 0）']) : []),
      hasPka && p.method === 'hammett_taft' ? `Σ = ${p.sigmaSum === null || p.sigmaSum === undefined ? '—' : fixed(p.sigmaSum, 2)}` : null,
    ],
  };
}

/** 位點暴露程度（相對可及表面積）一列：數值＝0（完全被遮蔽）到 1（完全暴露），位阻排名放說明 */
function sasaItem(r: SiteRow, i: number, multiUnit: boolean): ResultItem {
  const where = siteWhere(r, multiUnit);
  const ok = r.sasa.status === 'predicted' && r.sasa.relative !== null;
  return {
    key: `sasa-${i}`,
    label: `位點暴露程度（相對可及表面積）— ${r.groupName}（${where}）`,
    value: ok ? fixed(r.sasa.relative as number, 2) : null,
    status: ok ? '估算值' : 'missing',
    ...(ok ? { methodId: 'site.sasa' } : { reason: r.sasa.reason ?? '算不出' }),
    details: [`位阻排名：${rankText(r.steric)}（1 ＝ 最暴露）`, '0 ＝ 完全被遮蔽、1 ＝ 完全暴露；3D 構型的幾何描述量'],
  };
}

/** 一個成分的位點活性（任務 P8-16：交給結果頁版面的「成分明細 → 反應位點」，一個成分一張表：列是物性、欄是位點）。讀分析時的反應判定結果 */
export function SitePublisher({ componentId, name, order }: { componentId: string; name: string; order: number }) {
  const latest = useLatestCrosslinkResult();
  const body = useMemo(() => siteActivityBody(latest, componentId), [latest, componentId]);
  const key = useMemo(() => (body === null ? null : JSON.stringify(body)), [body]);
  const state = useEngineCall<SiteActivityData>(key, () => computeSiteActivityViaEngine(body as Record<string, unknown>));
  useReportProgress(`site-${componentId}`, state?.kind === 'working');
  const bundle = useMemo<ResultsBundle | null>(() => {
    if (state?.kind !== 'done') return null;
    const component = state.value.components[0];
    if (!component || component.sites.length === 0) return null;
    const multi = new Set(component.sites.map((x) => x.unitIndex)).size > 1;
    const limits = [SITE_TWO_RANKINGS_NOTE, SITE_ELECTRONIC_NOTE, SITE_PKA_NOTE, SITE_STERIC_NOTE, component.isPolymer ? SITE_POLYMER_NOTE : null, `${state.value.model}：${state.value.electronicTrend}；${state.value.stericTrend}`];
    const detail: DetailEntry[] = [];
    component.sites.forEach((r, i) => {
      const base = { group: 'site' as const, table: `site-${componentId}`, tableTitle: name, tableOrder: order, col: String(i), colLabel: `${r.groupName}（${siteWhere(r, multi)}）`, colOrder: i };
      r.electronic.forEach((e, j) => {
        const it = fukuiItem(r, e, i, j, multi);
        const role = e.role === 'electrophile' ? '親電' : e.role === 'nucleophile' ? '親核' : '';
        detail.push({ ...base, row: `電子效應（Fukui 指數${role ? `，${role}位點` : ''}）`, rowOrder: 10 + j, item: { ...it, details: [...(it.details ?? []), ...limits] } });
        detail.push({ ...base, row: `電子效應排名${role ? `（${role}）` : ''}`, rowOrder: 20 + j, item: { key: `erank-${i}-${j}`, label: `電子效應排名— ${r.groupName}`, value: e.rank === null ? null : `${e.rank} / ${e.of}`, status: e.rank === null ? 'missing' : '估算值', ...(e.rank === null ? {} : { methodId: 'site.fukui' }), reason: e.rank === null ? `${SITE_NOT_RANKED_TEXT}${e.reason ? `（${e.reason}）` : ''}` : undefined, details: ['排名 1 ＝ 最容易反應；只在同一成分、同一官能基類別的位點之間比較', ...limits] } });
      });
      const pk = siteItem(r, i, multi);
      detail.push({ ...base, row: 'pKa', rowOrder: 30, item: { ...pk, details: [...(pk.details ?? []), SITE_PKA_NOTE] } });
      const sa = sasaItem(r, i, multi);
      detail.push({ ...base, row: '位點暴露程度（相對可及表面積）', rowOrder: 40, item: { ...sa, details: [...(sa.details ?? []), SITE_STERIC_NOTE] } });
      detail.push({ ...base, row: '位阻排名', rowOrder: 50, item: { key: `srank-${i}`, label: `位阻排名— ${r.groupName}`, value: r.steric.rank === null ? null : `${r.steric.rank} / ${r.steric.of}`, status: r.steric.rank === null ? 'missing' : '估算值', ...(r.steric.rank === null ? {} : { methodId: 'site.sasa' }), reason: r.steric.rank === null ? rankText(r.steric) : undefined, details: ['排名 1 ＝ 最暴露', SITE_STERIC_NOTE] } });
    });
    return { detail };
  }, [state, componentId, name, order]);
  usePublishResults(`site-${componentId}`, bundle);
  // 算不出或沒有位點時，在「反應位點」組裡寫一行（不是數字）
  if (body === null) return null;
  if (state?.kind === 'working' || state === null) return <p role="status">{name}：計算中…</p>;
  if (state.kind === 'error') return <p className="form-error" role="alert">{name}：{state.message}</p>;
  const component = state.value.components[0];
  if (!component) return null;
  if (component.status === 'missing') return <p className="crosslink-warn">{name}：缺值（{plainText(component.reason ?? '')}）</p>;
  if (component.sites.length === 0) return <p className="result-plain">{name}：{plainText(component.reason ?? SITE_NO_SITES_TEXT)}</p>;
  return null;
}
