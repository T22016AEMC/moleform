// 結果頁「反應」類的硬化動力學四列（任務 P8-45）：硬化後反應程度、凝膠時間、烤完 Tg、反應到 95 % 約需。
// 數值都由引擎算好（cure_kinetics.compute_kinetics），這裡只排版與寫文字；純函式（Node 可測）加一張反應程度對時間的圖。
// 模型：反應進行 → 凝膠 → Tg 升高 → 接近硬化溫度時玻璃化 → 擴散變慢 → 反應幾乎停住。變慢只由玻璃化造成；凝膠只標示從何時開始不溶。
import type { CureKinetics } from '../engine/crosslinkEngine';
import type { ResultItem } from '../results/ResultList';
import type { FormulaEntry } from '../results/layout';
import { sig } from '../results/numberFormat';
import { cureTimeLabel } from './cureText';

export const KINETICS_METHOD_ID = 'cure.kinetics';
/** 「在 X °C 最多反應到多少」原本獨立一列，P8-45 起併入反應程度的說明；方法仍用玻璃化限制（目錄 cure.max_conversion） */
export const MAX_CONVERSION_METHOD_ID = 'cure.max_conversion';
export const KINETICS_MAX_SEC = 36000;

export const CONV_KEY = 'cure-conv';
export const GEL_TIME_KEY = 'cure-gel';
export const TG_AFTER_KEY = 'cure-tg-after';
export const T95_KEY = 'cure-t95';
export const KINETICS_PLACES = [CONV_KEY, GEL_TIME_KEY, TG_AFTER_KEY, T95_KEY] as const;

export const CONV_LABEL = '硬化後反應程度';
export const GEL_TIME_LABEL = '凝膠時間';
export const TG_AFTER_LABEL = '烤完 Tg';
export const T95_LABEL = '反應到 95 % 約需';

export const NO_GLASS_TEXT = '未計入玻璃化';
export const NEVER_GELS_AT_TEMP = '此溫度下不會凝膠';
export const T95_UNREACHABLE = '此溫度達不到';
export const KINETICS_LIMITS =
  '一級反應；玻璃化用通用參數（WLF）；沒計入升溫時間、膜厚、溶劑殘留與副反應。未加催化劑時起始溫度的 ± 30 °C 會讓反應程度的範圍很寬，填實測 DSC 可縮小。';
/** 起始溫度的 ± 只有 30 °C（未加催化劑）才會讓範圍很寬；加了催化劑（± 20）或填了實測 DSC（± 10）不寫這句 */
export function kineticsLimits(pmC: number | null | undefined): string {
  return pmC !== null && pmC !== undefined && pmC < 30 ? '一級反應；玻璃化用通用參數（WLF）；沒計入升溫時間、膜厚、溶劑殘留與副反應。' : KINETICS_LIMITS;
}

/** 反應程度的數字：10 以下取一位小數，其餘取整數 */
export function pctText(x: number): string {
  const v = x * 100;
  return v < 10 ? String(Number(v.toFixed(1))) : String(Math.round(v));
}

export function pctRangeText(r: { value: number | null; low: number | null; high: number | null }): string {
  const lo = r.low ?? r.value;
  const hi = r.high ?? r.value;
  return `約 ${pctText(r.value as number)} %（${pctText(lo as number)}–${pctText(hi as number)} %）`;
}

/** 一段時間（秒）的寫法：10 秒以下一位小數、600 秒以內整數秒、再長寫分鐘（一位小數） */
export function durationText(sec: number): string {
  if (sec < 10) return `${Number(sec.toFixed(1))} 秒`;
  if (sec < 600) return `${Math.round(sec)} 秒`;
  return `${Number((sec / 60).toFixed(1))} 分鐘`;
}

const tgText = (r: { value: number | null; low: number | null; high: number | null }): string => {
  const lo = r.low ?? r.value;
  const hi = r.high ?? r.value;
  return `約 ${Math.round(r.value as number)} °C（${Math.round(lo as number)}–${Math.round(hi as number)} °C）`;
};

/** 「已玻璃化…」一行（終點 k_eff ÷ k ＜ 0.1）；要完全固化的溫度取現有完全固化 Tg 的範圍 */
export function vitrifiedText(k: CureKinetics): string | null {
  if (!k.vitrified) return null;
  const full = k.fullCureC ? `${Math.round(Math.min(...k.fullCureC))}–${Math.round(Math.max(...k.fullCureC))} °C` : null;
  return `已玻璃化，分子難以移動，延長時間幫助很小${full ? `；要完全固化約需 ${full} 以上` : ''}`;
}

/** 反應判定的「以反應完成度 … 計算；依你的硬化條件估計約 X %」（與估算相差超過 5 個百分點時加在凝膠與網路的說明） */
export const CONVERSION_GAP_POINTS = 5;
export function conversionGapNote(settingPct: number, estimatedPct: number | null): string | null {
  if (estimatedPct === null || !Number.isFinite(settingPct) || !Number.isFinite(estimatedPct)) return null;
  if (Math.abs(settingPct - estimatedPct) <= CONVERSION_GAP_POINTS) return null;
  return `以反應完成度 ${Number(settingPct.toFixed(4))} % 計算；依你的硬化條件估計約 ${pctText(estimatedPct / 100)} %`;
}

/** 反應程度的估計值（%）；算不出為 null */
export function estimatedConversionPct(k: CureKinetics | null | undefined): number | null {
  if (!k || (k.status !== 'ok' && k.status !== 'no-glass') || !k.conversion || k.conversion.value === null) return null;
  return k.conversion.value * 100;
}

interface MaxConversionInfo {
  cureTempC: number;
  low: number;
  high: number;
  note: string;
}

function missingItems(k: CureKinetics, maxConv: MaxConversionInfo | null): FormulaEntry[] {
  const na = k.status === 'na';
  const reason = k.status === 'na' ? `不適用：${k.reason ?? ''}` : (k.reason ?? '缺值');
  const extra = maxConv ? `（${maxConvLine(maxConv)}）` : '';
  const base = (key: string, label: string): FormulaEntry => ({
    place: key,
    item: {
      key,
      label,
      value: null,
      status: na ? '不適用' : 'missing',
      reason: key === CONV_KEY ? `${reason}${extra}` : reason,
      methodId: KINETICS_METHOD_ID,
      // 任務 P8-53：沒填硬化溫度（引擎回 needs: "cureTemp"）是選填項目，不算進「目前算不出」
      ...(k.needs === 'cureTemp' ? { optional: true } : {}),
    },
  });
  return [base(CONV_KEY, CONV_LABEL), base(GEL_TIME_KEY, GEL_TIME_LABEL), base(TG_AFTER_KEY, TG_AFTER_LABEL), base(T95_KEY, T95_LABEL)];
}

function maxConvLine(m: MaxConversionInfo): string {
  if (pctText(m.low) === pctText(m.high)) {
    return `在 ${sig(m.cureTempC)} °C 最多反應到 ${pctText(m.low)} %（${m.low >= 0.9995 ? '硬化溫度高於完全固化 Tg，沒有玻璃化限制' : '玻璃化限制：Tg 追上硬化溫度後反應不再進行'}）`;
  }
  return `在 ${sig(m.cureTempC)} °C 最多反應到 ${pctText(m.low)}–${pctText(m.high)} %（玻璃化限制：Tg 追上硬化溫度後反應不再進行；範圍對應完全固化 Tg 的上限至下限）`;
}

/** 四列。k 為 null（舊引擎沒回）時不列 */
export function kineticsEntries(k: CureKinetics | null | undefined, maxConv: MaxConversionInfo | null = null): FormulaEntry[] {
  if (!k) return [];
  if (k.status === 'na' || k.status === 'missing') return missingItems(k, maxConv);
  const sec = k.cureTimeSec as number;
  const cureLabel = cureTimeLabel(sec);
  const est = '估算值';
  const noGlass = k.status === 'no-glass';
  const lines: (string | null)[] = [
    k.reactionName ? `反應：${k.reactionName}${k.onlyMainNote ? `（${k.onlyMainNote}）` : ''}` : null,
    k.onlyMainNote && !k.reactionName ? k.onlyMainNote : null,
    `範圍：恆溫起始溫度 ${Number((k.isothermalC as number).toFixed(1))} °C 加減 ${k.pmC} °C 各算一次`,
    `活化能 ${Number((k.eaKJMol as number).toPrecision(4))} kJ/mol${k.kas && k.kas.eKJMol !== null ? '（由你填的兩種升溫速率算出）' : ''}${k.userDsc ? '；起始溫度用你的實測 DSC 值' : ''}`,
    noGlass ? `${NO_GLASS_TEXT}：${k.reason ?? '缺固化前或完全固化 Tg'}，只算化學反應速率` : `玻璃化：完全固化 Tg 取下限與上限的平均 ${Math.round(k.tgInfUsedC as number)} °C`,
    maxConv ? maxConvLine(maxConv) : null,
    '變慢只由玻璃化造成；凝膠點只標示從何時開始不溶，不另外讓反應變慢',
    k.startNote ?? null,
    kineticsLimits(k.pmC),
  ];
  const vit = vitrifiedText(k);
  const conv = k.conversion as { value: number; low: number; high: number };
  const items: FormulaEntry[] = [];
  items.push({
    place: CONV_KEY,
    item: {
      key: CONV_KEY,
      label: CONV_LABEL,
      value: pctRangeText(conv),
      status: est,
      methodId: KINETICS_METHOD_ID,
      subText: `${sig(k.cureTempC as number)} °C、${cureLabel}${noGlass ? `；${NO_GLASS_TEXT}` : ''}${vit ? `\n${vit}` : ''}`,
      meta: { conversionPct: conv.value * 100, lowPct: conv.low * 100, highPct: conv.high * 100, vitrified: k.vitrified === true, glass: k.glass === true, fullCureLowC: k.fullCureC ? Math.min(...k.fullCureC) : null, fullCureHighC: k.fullCureC ? Math.max(...k.fullCureC) : null, maxConversionMethod: MAX_CONVERSION_METHOD_ID },
      chart: <KineticsCurve k={k} />,
      details: lines,
    },
  });
  // 凝膠時間
  const gel = k.gel;
  let gelValue: string | null = null;
  let gelDetail: string | null = null;
  if (gel) {
    if (gel.state === 'no-gel') gelValue = gel.text;
    else if (gel.state === 'within') gelValue = `約 ${durationText(gel.sec as number)}開始不溶`;
    else if (gel.state === 'after') gelValue = `${cureLabel}內未凝膠（約需 ${durationText(gel.sec as number)}）`;
    else gelValue = NEVER_GELS_AT_TEMP;
    if (gel.state !== 'no-gel') {
      gelDetail = `凝膠點：限量官能基轉化率 ${Number((gel.conversion * 100).toFixed(1))} %（Miller–Macosko）${
        gel.lowSec !== null && gel.highSec !== null ? `；時間範圍 ${durationText(gel.highSec)}–${durationText(gel.lowSec)}` : ''
      }`;
    }
  }
  items.push({
    place: GEL_TIME_KEY,
    item: {
      key: GEL_TIME_KEY,
      label: GEL_TIME_LABEL,
      value: gelValue,
      status: gelValue === null ? 'missing' : est,
      methodId: KINETICS_METHOD_ID,
      meta: { gelState: gel?.state ?? null, gelSec: gel && gel.state !== 'no-gel' ? gel.sec : null },
      details: ['凝膠時間：轉化率達到凝膠點的時間；凝膠只標示從何時開始不溶，不讓反應變慢', gelDetail, k.startNote ?? null],
    },
  });
  // 烤完 Tg
  items.push({
    place: TG_AFTER_KEY,
    item: k.tgAfterC
      ? {
          key: TG_AFTER_KEY,
          label: TG_AFTER_LABEL,
          value: tgText(k.tgAfterC),
          status: est,
          methodId: KINETICS_METHOD_ID,
          meta: { tgAfterC: k.tgAfterC.value },
          details: ['烤完 Tg：把硬化後的反應程度代入 Tg 與反應程度的關係（Pascault & Williams 式 4、11），範圍由起始溫度的兩次算出', vit],
        }
      : { key: TG_AFTER_KEY, label: TG_AFTER_LABEL, value: null, status: 'missing', reason: `缺值：${k.reason ?? '缺固化前或完全固化 Tg'}`, methodId: KINETICS_METHOD_ID },
  });
  // 反應到 95 % 約需
  const t95 = k.t95;
  items.push({
    place: T95_KEY,
    item: {
      key: T95_KEY,
      label: T95_LABEL,
      value: t95 ? (t95.state === 'ok' ? `約 ${durationText(t95.sec as number)}` : T95_UNREACHABLE) : null,
      status: t95 ? est : 'missing',
      methodId: KINETICS_METHOD_ID,
      meta: { t95Sec: t95 && t95.state === 'ok' ? t95.sec : null, t95State: t95?.state ?? null },
      details: [
        `反應到 95 %：限量官能基轉化率達 95 % 的時間，最長算到 ${KINETICS_MAX_SEC.toLocaleString('en-US')} 秒`,
        t95 && t95.state === 'ok' && t95.lowSec !== null && t95.highSec !== null ? `時間範圍 ${durationText(t95.highSec)}–${durationText(t95.lowSec)}` : null,
        t95 && t95.state === 'unreachable' ? `${KINETICS_MAX_SEC.toLocaleString('en-US')} 秒內到不了 95 %（${noGlass ? '反應速率太慢' : '玻璃化讓反應幾乎停住'}）` : null,
      ],
    },
  });
  return items;
}

// ---------- 反應程度對時間的圖（橫軸對數，1 秒到 36,000 秒；SVG，不使用圖表套件，樣式沿用固化曲線） ----------

const W = 520;
const H = 260;
const M = { left: 52, right: 16, top: 14, bottom: 40 };
const TICKS = [1, 10, 100, 1000]; // 10,000 不標：會和右端 36,000 疊在一起

export function KineticsCurve({ k }: { k: CureKinetics }) {
  const curve = k.curve;
  if (!curve || curve.length < 2) return null;
  const lx0 = Math.log10(1);
  const lx1 = Math.log10(KINETICS_MAX_SEC);
  const sx = (t: number) => M.left + ((Math.log10(Math.min(Math.max(t, 1), KINETICS_MAX_SEC)) - lx0) / (lx1 - lx0)) * (W - M.left - M.right);
  const sy = (x: number) => H - M.bottom - x * (H - M.top - M.bottom);
  const line = (key: 'x' | 'low' | 'high') => curve.map((p) => `${sx(p.sec).toFixed(1)},${sy(p[key]).toFixed(1)}`);
  const lo = line('low');
  const hi = line('high');
  const gel = k.gel && k.gel.state !== 'no-gel' ? k.gel : null;
  const gelSec = gel && gel.sec !== null && gel.sec >= 1 && gel.sec <= KINETICS_MAX_SEC ? gel.sec : null;
  const cureSec = k.cureTimeSec as number;
  return (
    <figure className="cure-curve">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="反應程度對時間的曲線" preserveAspectRatio="xMidYMid meet">
        <title>反應程度對時間的曲線</title>
        <rect x={M.left} y={M.top} width={W - M.left - M.right} height={H - M.top - M.bottom} className="chart-plot" />
        {[0, 25, 50, 75, 100].map((p) => (
          <g key={p}>
            <line x1={M.left} x2={W - M.right} y1={sy(p / 100)} y2={sy(p / 100)} className="chart-grid" />
            <text x={M.left - 6} y={sy(p / 100) + 4} textAnchor="end" className="chart-text">
              {p}
            </text>
          </g>
        ))}
        {TICKS.map((t) => (
          <text key={t} x={sx(t)} y={H - M.bottom + 16} textAnchor="middle" className="chart-text">
            {t.toLocaleString('en-US')}
          </text>
        ))}
        <text x={sx(KINETICS_MAX_SEC)} y={H - M.bottom + 16} textAnchor="end" className="chart-text">
          36,000
        </text>
        <text x={(M.left + W - M.right) / 2} y={H - 6} textAnchor="middle" className="chart-text">
          時間（秒，對數）
        </text>
        <text transform={`translate(14 ${(M.top + H - M.bottom) / 2}) rotate(-90)`} textAnchor="middle" className="chart-text">
          反應程度（%）
        </text>
        <polygon points={[...lo, ...hi.slice().reverse()].join(' ')} className="chart-band" />
        <polyline points={line('x').join(' ')} className="chart-line" fill="none" />
        {gel && (
          <line x1={M.left} x2={W - M.right} y1={sy(gel.conversion)} y2={sy(gel.conversion)} className="chart-grid" strokeDasharray="2 3" />
        )}
        {gelSec !== null && (
          <g>
            <line x1={sx(gelSec)} x2={sx(gelSec)} y1={M.top} y2={H - M.bottom} className="chart-current" />
            <text x={sx(gelSec) + 4} y={M.top + 12} className="chart-text">
              凝膠 {durationText(gelSec)}
            </text>
          </g>
        )}
        <g>
          <line x1={sx(cureSec)} x2={sx(cureSec)} y1={M.top} y2={H - M.bottom} className="chart-current" />
          <text x={sx(cureSec) - 4} y={H - M.bottom - 6} textAnchor="end" className="chart-text">
            硬化 {cureTimeLabel(cureSec)}
          </text>
        </g>
      </svg>
      <figcaption>
        色帶＝起始溫度 ± {k.pmC} °C 各算一次的範圍；{gel ? '虛線橫線是凝膠點的轉化率，' : ''}垂直線標出{gelSec !== null ? '凝膠與' : ''}目前的硬化時間。{k.glass ? '曲線變平是玻璃化（Tg 追上硬化溫度）。' : `${NO_GLASS_TEXT}。`}
      </figcaption>
    </figure>
  );
}
