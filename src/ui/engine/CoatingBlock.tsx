// 塗佈預測（任務 P11-1）：引擎 /coating 的回覆 → 結果頁「塗佈預測」表（列是項目、欄是底材）。數值由引擎計算，這裡只整理文字。
import { useMemo } from 'react';
import type { Formulation } from '../../core/formulation/types';
import type { ResultItem } from '../results/ResultList';
import { usePublishResults } from '../results/ResultsLayout';
import type { DetailEntry, ResultsBundle } from '../results/layout';
import { sig } from '../results/numberFormat';
import { useReportProgress } from '../results/progress';
import { plainText } from '../results/vocabulary';
import { substrateOf, type CoatingSettings } from '../workbench/coatingSettings';
import { engineBusy, replyBody, useEngineStatus } from './SolventBlocks';
import { useEngineBatch } from './ViscositySurfaceBlocks';
import { coatingRequest } from './viscositySurfaceRequests';
import type { EngineRequest } from './propertyRequests';

interface Split {
  gamma: number;
  gammaD: number;
  gammaP: number;
}
type Missing = { reason: string };
type SpreadState = 'full' | 'partial' | 'none';
type FilmState = 'stable' | 'metastable' | 'unstable';

interface SubstrateReply {
  id: string;
  name: string;
  metal: boolean;
  note: string;
  surface: Partial<Split> & { basis: 'angles' | 'components' | 'water' | 'water_hmds' | 'none' | 'user'; source: string; waterDeg: number | null; diiodoDeg: number | null; reason?: string };
  spreading: null | Missing | { state: SpreadState; theta: number; measured?: boolean; theoryTheta?: number | null; ratio?: number | null };
  stability: null | Missing | { state: FilmState; hamakerTop: number; spreadingCoefficient: number; vdwDecides: boolean; layerNm: number | null };
  adhesion: Missing | { dry: number; inWater: number; gammaInterface: number };
}

export interface CoatingReply {
  filmNm: number;
  film: (Split & { n?: number; eps?: number }) | null;
  filmReason: string | null;
  solution: Split | null;
  solutionGammaUser: boolean;
  skipped: string[];
  /** flows = null：配方 Tg 只有上限（有成分未計入），判斷不了 */
  bake: { bakeC: number; filmTgC: number; flows: boolean | null } | null;
  components: { name: string; solvent: boolean; inFilm: boolean; gamma: number; polarFraction: number; splitBasis: string }[];
  substrates: SubstrateReply[];
}

const isMissing = (x: object): x is Missing => 'reason' in x && typeof (x as Missing).reason === 'string';
const splitText = (s: Split) => `${sig(s.gamma)} mN/m（分散 ${sig(s.gammaD)}、極性 ${sig(s.gammaP)}）`;

export const SPREAD_TEXT: Record<SpreadState, string> = { full: '完全鋪展', partial: '部分潤濕', none: '不潤濕' };
export const FILM_TEXT: Record<FilmState, string> = { stable: '穩定', metastable: '介穩', unstable: '不穩定' };
const FILM_MEANING: Record<FilmState, string> = {
  stable: '有顆粒或針孔時，孔不會自己變大',
  metastable: '沒有缺陷時不會破；有顆粒或針孔時，孔會變大',
  unstable: '沒有缺陷也可能自己破；膜越厚，過程越慢',
};
/** 列名與順序 */
export const COATING_ROWS = ['底材表面能', '底材表面能的分散部分', '底材表面能的極性部分', '溶液鋪展', '溶液接觸角', '回縮與針孔', '乾燥附著功', '水中附著功'] as const;

function surfaceStatus(s: SubstrateReply['surface']): string {
  if (s.basis === 'user') return 'user';
  if (s.basis === 'water' || s.basis === 'water_hmds') return 'predicted';
  return s.source.startsWith('查不到') || s.source.startsWith('假設') ? 'assumed' : 'literature';
}

const bakeText = (b: NonNullable<CoatingReply['bake']>): string =>
  b.flows === null
    ? `軟烤 ${sig(b.bakeC)} °C；配方 Tg 低於 ${sig(b.filmTgC)} °C，有成分未計入，無法判斷膜會不會流動`
    : `軟烤 ${sig(b.bakeC)} °C ${b.flows ? '不低於' : '低於'}配方 Tg ${sig(b.filmTgC)} °C，${b.flows ? '膜會流動' : '膜不流動，來不及回縮'}`;

/** 表格上方的一行：膜與溶液的表面能、膜厚、軟烤時膜會不會流動 */
export function coatingTitle(r: CoatingReply): string {
  const film = r.film ? `乾膜表面能 ${splitText(r.film)}` : `乾膜表面能算不出：${plainText(r.filmReason ?? '')}`;
  const sol = r.solution ? `；溶液表面張力 ${splitText(r.solution)}${r.solutionGammaUser ? '，總值是你輸入的' : ''}` : '';
  // 任務 P11-2：軟烤和配方 Tg 的比較對每種底材都一樣，寫在這裡，不在每一格重複
  const bake = r.bake ? `；${bakeText(r.bake)}` : '';
  return `${film}${sol}；膜厚 ${sig(r.filmNm)} nm${bake}`;
}

/** 一種底材的八格；不適用或不列的項目不在回傳裡 */
export function substrateItems(r: CoatingReply, s: SubstrateReply): Partial<Record<(typeof COATING_ROWS)[number], ResultItem>> {
  const key = (k: string) => `coat-${k}-${s.id}`;
  const miss = (k: string, label: string, reason: string): ResultItem => ({ key: key(k), label: `${label}— ${s.name}`, value: null, status: 'missing', reason: plainText(reason) });
  const out: Partial<Record<(typeof COATING_ROWS)[number], ResultItem>> = {};
  const [TOTAL, DISP, POLAR, SPREAD, ANGLE, FILM, DRY, WET] = COATING_ROWS;
  const angle = (v: number | null) => (v === null ? null : `${sig(v)}°`);
  const sf = s.surface;
  const surfaceDetails = [
    `數據：${sf.source}`,
    sf.waterDeg !== null ? `水接觸角 ${angle(sf.waterDeg)}${sf.diiodoDeg !== null ? `、二碘甲烷接觸角 ${angle(sf.diiodoDeg)}` : ''}` : null,
    s.note || null,
  ];
  for (const [row, v, k] of [[TOTAL, sf.gamma, 'g'], [DISP, sf.gammaD, 'd'], [POLAR, sf.gammaP, 'p']] as const) {
    out[row] =
      v === undefined
        ? miss(k, row, sf.reason ?? '算不出')
        : { key: key(k), label: `${row}— ${s.name}`, value: v, unit: 'mN/m', status: surfaceStatus(sf), methodId: sf.basis === 'water' || sf.basis === 'water_hmds' ? 'surface.substrate_water' : 'surface.substrate', details: surfaceDetails };
  }
  const sp = s.spreading;
  if (sp !== null) {
    if (isMissing(sp)) {
      out[SPREAD] = miss('spread', SPREAD, sp.reason);
      out[ANGLE] = miss('angle', ANGLE, sp.reason);
    } else {
      const common = {
        status: sp.measured ? 'user' : 'predicted',
        methodId: 'wetting.coating',
        details: [
          sp.measured ? `你輸入的接觸角；理論值 ${sp.theoryTheta === null || sp.theoryTheta === undefined ? '算不出' : `${sig(sp.theoryTheta)}°`}` : null,
          sp.ratio !== null && sp.ratio !== undefined ? `實測與理論的附著功比例 ${sig(sp.ratio)}（只適用這種底材與表面處理）` : null,
          r.solution ? `溶液表面張力 ${splitText(r.solution)}${r.solutionGammaUser ? '，總值是你輸入的' : ''}` : null,
        ],
      };
      out[SPREAD] = { key: key('spread'), label: `${SPREAD}— ${s.name}`, value: SPREAD_TEXT[sp.state], ...common };
      out[ANGLE] = { key: key('angle'), label: `${ANGLE}— ${s.name}`, value: sp.theta, unit: '°', ...common };
    }
  }
  const st = s.stability;
  if (st !== null) {
    out[FILM] = isMissing(st)
      ? miss('film', FILM, st.reason)
      : {
          key: key('film'),
          label: `${FILM}— ${s.name}`,
          value: FILM_TEXT[st.state],
          status: 'predicted',
          methodId: 'coating.stability',
          brief: [
            FILM_MEANING[st.state],
            ...(r.bake ? [bakeText(r.bake)] : []),
          ],
          details: [
            `膜厚 ${sig(r.filmNm)} nm${st.layerNm !== null ? `；底材表層 ${sig(st.layerNm)} nm，下面是矽` : ''}`,
            `最上層的 Hamaker 常數 ${sig(st.hamakerTop * 1e20)} ×10⁻²⁰ J（正值讓膜變薄，負值讓膜穩定）${st.vdwDecides ? '' : '，小於計算誤差，改看鋪展係數'}`,
            `乾膜在底材上的鋪展係數 ${sig(st.spreadingCoefficient)} mN/m（小於 0 代表膜傾向縮回）`,
            r.film?.n !== undefined && r.film.eps !== undefined ? `乾膜折射率 ${sig(r.film.n)}、介電常數 ${sig(r.film.eps)}` : null,
          ],
        };
  } else if (s.metal) {
    out[FILM] = { key: key('film'), label: `${FILM}— ${s.name}`, value: null, status: '不適用', reason: '不適用：金屬與導電底材不算這一項' };
  }
  const ad = s.adhesion;
  if (isMissing(ad)) {
    out[DRY] = miss('dry', DRY, ad.reason);
    out[WET] = miss('wet', WET, ad.reason);
  } else {
    const details = [`膜與底材的界面張力 ${sig(ad.gammaInterface)} mN/m`, '不含化學鍵'];
    out[DRY] = { key: key('dry'), label: `${DRY}— ${s.name}`, value: ad.dry, unit: 'mN/m', status: 'predicted', methodId: 'coating.adhesion', details };
    out[WET] = {
      key: key('wet'),
      label: `${WET}— ${s.name}`,
      value: ad.inWater < 0 ? `${sig(ad.inWater)} mN/m（會自己分離）` : ad.inWater,
      ...(ad.inWater < 0 ? {} : { unit: 'mN/m' }),
      status: 'predicted',
      methodId: 'coating.adhesion',
      details: [...details, '數字越大，泡水或顯影時越不容易分離'],
    };
  }
  return out;
}

export function coatingBundle(r: CoatingReply): ResultsBundle {
  const title = coatingTitle(r);
  const comps = r.components.map((c) => `${c.name}（${c.inFilm ? '留在膜裡' : '會揮發'}）：表面張力 ${sig(c.gamma)} mN/m，極性占 ${sig(c.polarFraction * 100, 3, true)} %（${c.splitBasis}）`);
  if (r.skipped.length > 0) comps.push(`未計入：${r.skipped.join('、')}（沒有結構）`);
  const detail: DetailEntry[] = [];
  r.substrates.forEach((s, si) => {
    const items = substrateItems(r, s);
    COATING_ROWS.forEach((row, ri) => {
      const item = items[row];
      if (!item) return;
      const more = ri >= 3 && item.value !== null ? { ...item, details: [...(item.details ?? []), ...comps] } : item;
      detail.push({ group: 'coating', table: 'main', tableTitle: title, row, rowOrder: ri, col: s.id, colLabel: s.name, colOrder: si, item: more });
    });
  });
  return { formula: [], detail };
}

/** 引擎沒有回覆或拒絕時：每種底材一格缺值，寫明原因 */
function failedBundle(ids: readonly string[], reason: string): ResultsBundle {
  return {
    formula: [],
    detail: ids.map((id, i) => {
      const name = substrateOf(id)?.name ?? id;
      return { group: 'coating', table: 'main', row: '溶液鋪展', rowOrder: 3, col: id, colLabel: name, colOrder: i, item: { key: `coat-spread-${id}`, label: `溶液鋪展— ${name}`, value: null, status: 'missing', reason } };
    }),
  };
}

interface Props {
  formulation: Formulation;
  masses: Record<string, number | null> | null;
  /** null＝成分密度還沒算完 */
  densities: Record<string, number | null> | null;
  coating: CoatingSettings;
  filmTgC: number | null;
  /** 有成分沒算進配方 Tg：filmTgC 只是上限 */
  filmTgUpperOnly: boolean;
}

export function CoatingPublisher({ formulation, masses, densities, coating, filmTgC, filmTgUpperOnly }: Props) {
  const { bridge, status } = useEngineStatus();
  const ready = status?.state === 'ready';
  const wait = densities === null;
  const requests = useMemo<Record<string, EngineRequest | null>>(() => {
    const out: Record<string, EngineRequest | null> = {};
    if (!wait) out.coating = coatingRequest(formulation, masses, densities, coating, filmTgC, filmTgUpperOnly);
    return out;
  }, [wait, formulation, masses, densities, coating, filmTgC, filmTgUpperOnly]);
  const any = Object.values(requests).some((r) => r !== null);
  const replies = useEngineBatch(requests, ready && !wait);
  useReportProgress('coating', engineBusy(bridge, status, wait || (any && replies === null)));
  const bundle = useMemo<ResultsBundle | null>(() => {
    if (replies === null || !any) return null;
    const { body, error } = replyBody(replies.coating ?? null);
    return body ? coatingBundle(body as unknown as CoatingReply) : failedBundle(coating.substrates, error ?? '算不出');
  }, [replies, any, coating.substrates]);
  usePublishResults('coating', bundle);
  return null;
}
