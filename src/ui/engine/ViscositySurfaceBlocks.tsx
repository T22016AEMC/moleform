// 「溶劑與溶解」類的「黏度」與「表面張力與潤濕」兩段（任務 P8-2，PLAN 8.4–8.7；任務 P8-6 依名稱詞表改名、表面張力三組合併為範圍）：呼叫桌面版的計算引擎。
// 沿用 ResultBlock 與既有表格樣式；純網頁沒有引擎：顯示「需要桌面版與引擎」。數值由引擎計算，這裡只顯示；缺值一律顯示「資料不足」與原因，不給空白數字。
import { useMemo, type ReactNode } from 'react';
import type { Formulation } from '../../core/formulation/types';
import { SubSection } from '../results/Category';
import { plainText } from '../results/vocabulary';
import type { EngineQuantity } from './engineClient';
import { engineBusy, fmt, replyBody, unavailable, useEngineReply, useEngineStatus } from './SolventBlocks';
import { ResultItemRow, type ResultItem } from '../results/ResultList';
import { useReportProgress } from '../results/progress';
import {
  emptyAndrade,
  emptyPolymerFields,
  liquidComponents,
  polymerMolarMass,
  surfacePolymers,
  surfaceReason,
  surfaceTensionRequest,
  viscosityRequest,
  wettingRequest,
  type AndradeFields,
  type PolymerViscosityFields,
} from './viscositySurfaceRequests';


interface Props {
  /** 已延遲重算的配方（與換算結果同一份） */
  formulation: Formulation;
  /** 成分 id → 每分子質量（小分子）或 Mn（聚合物） */
  mnById?: Record<string, number | undefined>;
}

type Quantity = EngineQuantity & { reason?: string; note?: string; temperatureC?: number | null };

/** 一列「名稱、值、單位、狀態」（任務 P8-5 改為條列）；沒有值顯示「資料不足」與原因，來源放可展開處 */
function QuantityRow({ label, q, details = [], range, optional }: { label: string; q: Quantity | null | undefined; details?: (string | null | undefined)[]; range?: string; optional?: boolean }) {
  if (!q) return null;
  const missing = q.value === null;
  const item: ResultItem = {
    key: label,
    label,
    value: missing ? null : (q.value as number),
    unit: q.unit,
    status: q.status,
    ...(missing && q.reason ? { reason: q.reason } : {}),
    ...(range ? { range } : {}),
    ...(optional ? { optional: true } : {}),
    // 任務 P8-10：預估誤差
    ...(!missing && q.uncertainty ? { pm: String(Number(q.uncertainty.value.toPrecision(3))) } : {}),
    details: [q.source && q.source !== '—' ? `來源：${q.source}` : null, !missing ? q.note : null, !missing && q.uncertainty?.basis ? `預估誤差 ±${Number(q.uncertainty.value.toPrecision(3))}（${q.uncertainty.basis}）` : null, ...details],
  };
  return <ResultItemRow format={(v) => fmt(v)} item={item} />;
}

function QuantityTable({ children }: { children: ReactNode }) {
  return <ul className="result-list">{children}</ul>;
}

// ---------- 黏度 ----------

interface SolventReply {
  name: string;
  tableValue: Quantity;
  atTemperature: Quantity;
  andrade: { energyKjMol: Quantity; B: Quantity } | null;
  warnings: string[];
}

interface ThetaReply {
  status: string;
  quantities: { kTheta: Quantity; etaTheta: Quantity };
  /** 任務 P8-10：newMethod＝書缺基團改用新方法 */
  method?: string;
  bookMissing?: { description: string }[];
  reasons: Record<string, string>;
  missing: { description: string }[];
  notes?: string[];
  sumJ?: number;
  z?: number;
}

interface PolymerViscosityReply {
  theta: ThetaReply;
  markHouwink: { quantity: Quantity; warnings: string[] };
  stockmayerFixman: { quantity: Quantity };
  concentrated: { quantity: Quantity; relation: string; warnings: string[] };
}

interface ViscosityReply {
  solvents?: SolventReply[];
  mixture?: { reason: string; note: string };
  polymer?: PolymerViscosityReply;
}

interface ViscosityProps extends Props {
  /** 配方頁的分析設定 */
  temperatureText: string;
  andrade: Record<string, AndradeFields>;
  polymerId: string | null;
  fields: PolymerViscosityFields;
}

export function ViscosityBlock({ formulation, mnById = {}, temperatureText, andrade, polymerId, fields }: ViscosityProps) {
  const { bridge, status } = useEngineStatus();
  const polymers = useMemo(() => surfacePolymers(formulation), [formulation]);
  const activePolymer = polymers.find((c) => c.id === polymerId) ?? polymers[0] ?? null;
  const planned = useMemo(
    () => viscosityRequest(formulation, { temperatureText, andrade, polymerId: activePolymer?.id ?? null, mnById, polymer: fields }),
    [formulation, temperatureText, andrade, activePolymer, mnById, fields],
  );
  const ready = status?.state === 'ready';
  const { reply, busy } = useEngineReply(planned.request, ready);
  const { body, error } = replyBody(reply);
  const r = body as unknown as ViscosityReply | null;
  const mass = activePolymer ? polymerMolarMass(activePolymer, mnById) : null;
  useReportProgress('viscosity', engineBusy(bridge, status, planned.request !== null && (busy || reply === null)));

  let content;
  const off = unavailable(bridge, status);
  if (off) content = off;
  else {
    content = (
      <>
        <small>
          指定溫度：{temperatureText.trim() === '' ? '未指定' : `${temperatureText.trim()} °C`}；溶液黏度的聚合物成分：{activePolymer ? activePolymer.name || '（未命名）' : '（Solid 區沒有聚合物）'}（在配方頁的分析設定修改）
        </small>
        {activePolymer && (
          <small>
            {mass ? `本質黏度用的分子量取成分的 ${mass.basis}（公式要的是黏度平均分子量，介於 Mn 與 Mw 之間）` : '沒有分子量：只給聚合物黏度常數（KΘ）'}
            {(activePolymer.polymer?.units?.length ?? 0) > 1 ? '；共聚物只用第一種單元計算' : ''}
          </small>
        )}
        {planned.request === null ? (
          <p role="status">{plainText(planned.reason ?? '')}</p>
        ) : error ? (
          <p className="form-error" role="alert">{error}</p>
        ) : busy || r === null ? (
          <p role="status">計算中…</p>
        ) : (
          <ViscosityResult r={r} />
        )}
      </>
    );
  }
  return (
    <SubSection title="黏度">
      {content}
    </SubSection>
  );
}

function ViscosityResult({ r }: { r: ViscosityReply }) {
  return (
    <>
      {r.solvents && r.solvents.length > 0 && (
        <QuantityTable>
          {r.solvents.flatMap((s, i) => [
            <QuantityRow key={`t${i}`} label={`溶劑黏度— ${s.name}（${s.tableValue.temperatureC ?? '資料表'}${s.tableValue.temperatureC != null ? ' °C' : ''}）`} q={s.tableValue} details={['資料表的值']} />,
            <QuantityRow key={`a${i}`} label={`溶劑黏度— ${s.name}（指定溫度）`} q={s.atTemperature} details={['方法：Andrade 式（溫度依賴）']} optional />,
          ])}
        </QuantityTable>
      )}
      {r.solvents?.flatMap((s) => s.warnings).map((w) => (
        <small key={w} className="form-warning"> {plainText(w)}</small>
      ))}
      {r.mixture && (
        <p className="form-warning" role="status">
          混合溶劑黏度：缺值 — {plainText(r.mixture.reason)}
        </p>
      )}
      {r.polymer && <PolymerViscosity p={r.polymer} />}
    </>
  );
}

function PolymerViscosity({ p }: { p: PolymerViscosityReply }) {
  const theta = p.theta;
  const warnings = [...(p.markHouwink.warnings ?? []), ...(p.concentrated.warnings ?? []), ...(theta.notes ?? [])];
  return (
    <>
      <QuantityTable>
        <QuantityRow
          label="聚合物黏度常數（KΘ）"
          q={theta.quantities.kTheta}
          details={[
            theta.method === 'newMethod' ? '方法：新方法（書式 9.42 的 J 以結構計數校準，書 Table 9.4）' : '方法：Θ 條件，基團貢獻（書式 9.42 與 Table 9.3）',
            theta.missing.length > 0 ? `缺基團：${theta.missing.map((m) => m.description).join('；')}` : null,
            theta.bookMissing && theta.bookMissing.length > 0 ? `書 Table 9.3 缺基團：${theta.bookMissing.map((m) => m.description).join('；')}` : null,
          ]}
        />
        <QuantityRow label="本質黏度（Θ 條件）［η］Θ" q={theta.quantities.etaTheta} details={['書式 9.34']} />
        <QuantityRow label="本質黏度［η］" q={p.markHouwink.quantity} details={['方法：Mark–Houwink（書式 9.32）']} optional />
        <QuantityRow label="本質黏度［η］（含溶劑效應）" q={p.stockmayerFixman.quantity} details={['方法：含 B 項（書式 9.38）']} optional />
        <QuantityRow label="濃溶液黏度" q={p.concentrated.quantity} details={['書式 16.21', `濃溶液：${p.concentrated.relation}`]} optional />
      </QuantityTable>
      {Array.from(new Set(Object.values(theta.reasons))).map((w) => (
        <small key={w} className="form-warning"> {plainText(w)}</small>
      ))}
      {warnings.map((w) => (
        <small key={w} className="form-warning"> {plainText(w)}</small>
      ))}
    </>
  );
}

// ---------- 表面與潤濕 ----------

interface ParachorSet {
  key: string;
  label: string;
  parachor: Quantity;
  gamma: Quantity;
}

interface SurfaceReply {
  status: string;
  quantities: { gammaMin: Quantity; gammaMax: Quantity };
  sets: ParachorSet[];
  missing: { description: string; reason: string }[];
  reasons: Record<string, string>;
  warnings?: string[];
  notes?: string[];
  volume: { value: number; basis: string } | null;
  literature?: {
    table83?: { name?: string; guggenheim?: Quantity; reason?: string | null; status?: string };
    table87?: { name?: string; gammaS?: Quantity; negDgammaDt?: Quantity; status?: string; reason?: string };
    solventTable?: { gamma?: Quantity; temperatureC?: number; status?: string; reason?: string };
  };
}

interface WettingReply {
  status: string;
  /** owensWendt：液體與聚合物都有 γd、γp；girifalcoGood：液體沒有 γd、γp（任務 P8-11） */
  method?: 'owensWendt' | 'girifalcoGood';
  quantities: Record<'gamma12' | 'cosTheta' | 'theta' | 'adhesionTension' | 'spreadingCoefficient' | 'gammaSV' | 'gammaLV', Quantity>;
  verdict: string | null;
  reasons: string[];
  notes: string[];
  solid: { label: string; gammaD?: Quantity; gammaP?: Quantity };
  liquid: { label: string };
}

interface MaterialListReply {
  liquids: { id: string; name: string; smiles: string; table: string; hasComponents: boolean }[];
}

const PLAIN = 'component:';

/** 書的液體表（Table 8.6）的清單：配方頁選液體用（只讀清單，不是計算） */
export function useWettingLiquidList(ready: boolean): MaterialListReply['liquids'] {
  const list = useEngineReply(ready ? { path: '/wetting', body: { list: true } } : null, ready);
  return (replyBody(list.reply).body as unknown as MaterialListReply | null)?.liquids ?? [];
}

/** 液體的選擇鍵：配方的 Liquid 成分用 'component:<id>'，書的液體表用該列 id；空白＝預設（第一個 Liquid 成分，沒有時書表第一列） */
export const LIQUID_COMPONENT_PREFIX = PLAIN;

interface SurfaceProps extends Props {
  /** 配方頁的分析設定 */
  polymerId: string | null;
  liquidKey: string;
  temperatureText: string;
}

export function SurfaceWettingBlock({ formulation, polymerId, liquidKey, temperatureText }: SurfaceProps) {
  const { bridge, status } = useEngineStatus();
  const polymers = useMemo(() => surfacePolymers(formulation), [formulation]);
  const liquids = useMemo(() => liquidComponents(formulation), [formulation]);
  const ready = status?.state === 'ready';
  const tableLiquids = useWettingLiquidList(ready);
  const activePolymer = polymers.find((c) => c.id === polymerId) ?? polymers[0] ?? null;
  const defaultKey = liquids.length > 0 ? `${PLAIN}${liquids[0].id}` : tableLiquids.length > 0 ? tableLiquids[0].id : '';
  const key = liquidKey !== '' ? liquidKey : defaultKey;
  const liquidComp = key.startsWith(PLAIN) ? liquids.find((c) => `${PLAIN}${c.id}` === key) ?? null : null;
  const tableRow = !key.startsWith(PLAIN) ? tableLiquids.find((l) => l.id === key) ?? null : null;
  const liquidSmiles = liquidComp?.canonicalSmiles ?? tableRow?.smiles ?? '';

  const polymerSurface = useMemo(() => (activePolymer ? surfaceTensionRequest(activePolymer.canonicalSmiles, temperatureText) : null), [activePolymer, temperatureText]);
  const liquidSurface = useMemo(() => surfaceTensionRequest(liquidSmiles, temperatureText), [liquidSmiles, temperatureText]);
  const wetting = useMemo(() => wettingRequest(activePolymer, liquidComp, tableRow ? { materialId: tableRow.id } : null), [activePolymer, liquidComp, tableRow]);
  const polymerReply = useEngineReply(polymerSurface, ready);
  const liquidReply = useEngineReply(liquidSurface, ready);
  const wettingReply = useEngineReply(wetting.request, ready);
  const polymerBody = replyBody(polymerReply.reply);
  const liquidBody = replyBody(liquidReply.reply);
  const wettingBody = replyBody(wettingReply.reply);
  const waiting = (r: { reply: unknown; busy: boolean }, req: unknown) => req !== null && (r.busy || r.reply === null);
  useReportProgress('surface-wetting', engineBusy(bridge, status, waiting(polymerReply, polymerSurface) || waiting(liquidReply, liquidSurface) || waiting(wettingReply, wetting.request)));

  let content;
  const off = unavailable(bridge, status);
  if (off) content = off;
  else {
    content = (
      <>
        <small>
          聚合物成分：{activePolymer ? activePolymer.name || '（未命名）' : '（Solid 區沒有聚合物）'}；液體：{liquidComp ? `配方的溶劑：${liquidComp.name || '（未命名）'}` : tableRow ? `書的液體表：${tableRow.name}` : '—'}；指定溫度：{temperatureText.trim() === '' ? '預設 25 °C' : `${temperatureText.trim()} °C`}（在配方頁的分析設定修改）
        </small>
        <h4>表面張力</h4>
        <SurfaceTable label={activePolymer ? activePolymer.name || '（未命名）' : '聚合物'} reply={polymerSurface === null ? null : (polymerBody.body as unknown as SurfaceReply | null)} error={polymerBody.error} busy={polymerSurface !== null && polymerReply.busy} fallback={surfaceReason(polymers.length > 0)} />
        <SurfaceTable label={liquidComp?.name || tableRow?.name || '液體'} reply={liquidSurface === null ? null : (liquidBody.body as unknown as SurfaceReply | null)} error={liquidBody.error} busy={liquidSurface !== null && liquidReply.busy} fallback={liquidSmiles === '' ? '這個液體沒有結構（書只寫名稱），不算 Parachor' : '請選一種液體'} />
        <h4>潤濕</h4>
        {wetting.request === null ? (
          <p role="status">缺值：{plainText(wetting.reason ?? '')}</p>
        ) : wettingBody.error ? (
          <p className="form-error" role="alert">{wettingBody.error}</p>
        ) : wettingReply.busy || wettingBody.body === null ? (
          <p role="status">計算中…</p>
        ) : (
          <WettingResult r={wettingBody.body as unknown as WettingReply} />
        )}
      </>
    );
  }
  return (
    <SubSection title="表面張力與潤濕">
      {content}
    </SubSection>
  );
}

function SurfaceTable({ label, reply, error, busy, fallback }: { label: string; reply: SurfaceReply | null; error: string | null; busy: boolean; fallback: string }) {
  if (error) return <p className="form-error" role="alert">{label}：{error}</p>;
  if (reply === null) return <p role="status">表面張力— {label}：{busy ? '計算中…' : `缺值 — ${plainText(fallback)}`}</p>;
  const reasons = Array.from(new Set(Object.values(reply.reasons)));
  const lit = reply.literature;
  const lo = reply.quantities.gammaMin;
  const hi = reply.quantities.gammaMax;
  const both = lo.value !== null && hi.value !== null;
  const litText = (title: string, q: Quantity | undefined) => (q ? `${title}：${q.value === null ? `缺值${q.reason ? `（${q.reason}）` : ''}` : `${fmt(q.value)} ${q.unit}`}${q.source && q.source !== '—' ? `；來源：${q.source}` : ''}` : null);
  const details = [
    '方法：Parachor 基團加成，書的三組 Parachor 各算一次，三組結果寫成範圍',
    ...reply.sets.map((x) => `${x.label}：${x.gamma.value === null ? `缺值${x.gamma.reason ? `（${x.gamma.reason}）` : ''}` : `${fmt(x.gamma.value)} ${x.gamma.unit}`}（Parachor ${x.parachor.value === null ? '—' : fmt(x.parachor.value)}）`),
    litText('文獻對照：Guggenheim（書 Table 8.3）', lit?.table83?.guggenheim),
    litText('文獻對照：固體表面張力 γs（書 Table 8.7）', lit?.table87?.gammaS),
    litText('文獻對照：−dγs/dT（書 Table 8.7）', lit?.table87?.negDgammaDt),
    litText('文獻對照：溶劑資料表的表面張力', lit?.solventTable?.gamma),
    reply.missing.length > 0 ? `缺基團：${reply.missing.map((m) => `${m.description}（${m.reason}）`).join('；')}` : null,
    ...(reply.notes ?? []),
  ];
  const row: Quantity = both ? { ...lo, value: lo.value } : lo.value !== null ? lo : hi;
  return (
    <>
      <QuantityTable>
        <ResultItemRow
          format={(v) => fmt(v)}
          item={{
            key: `surface-${label}`,
            label: `表面張力— ${label}`,
            value: both ? (lo.value === hi.value ? fmt(lo.value as number) : `${fmt(lo.value as number)}～${fmt(hi.value as number)}`) : row.value,
            unit: row.unit,
            status: row.status,
            method: 'Parachor 法',
            ...(row.value !== null && row.uncertainty ? { pm: String(Number(row.uncertainty.value.toPrecision(3))) } : {}),
            ...(row.value === null ? { reason: [row.reason, ...reasons].filter((x): x is string => typeof x === 'string' && x !== '').join('；') || '算不出' } : {}),
            details,
          }}
        />
      </QuantityTable>
    </>
  );
}

function WettingResult({ r }: { r: WettingReply }) {
  const q = r.quantities;
  const gg = r.method === 'girifalcoGood';
  return (
    <>
      <QuantityTable>
        <QuantityRow label="固體表面能（γSV）" q={q.gammaSV} details={gg ? [] : [q.gammaSV.status === 'literature' ? '書 Table 8.7' : '新方法（書 Table 8.7 校準）：γSV ＝ γd ＋ γp']} />
        {!gg && <QuantityRow label="固體表面能的分散部分（γd）" q={r.solid.gammaD} />}
        {!gg && <QuantityRow label="固體表面能的極性部分（γp）" q={r.solid.gammaP} />}
        <QuantityRow label="液體表面張力（γLV）" q={q.gammaLV} />
        <QuantityRow label="界面張力（γ12）" q={q.gamma12} details={[gg ? '方法：Girifalco–Good（書式 8.7、8.8，書頁 233）；忽略平衡展布壓' : '方法：Owens–Wendt（書式 8.22）', gg ? '± 為與 Owens–Wendt 的平均差異' : null]} />
        <QuantityRow label="接觸角（θ）" q={q.theta} details={[q.cosTheta.value !== null ? `cosθ = ${fmt(q.cosTheta.value)}（${gg ? '書式 8.10，πeq 取 0' : '書式 8.23'}）` : null, gg ? '± 為與 Owens–Wendt 的平均差異' : null]} />
        <QuantityRow label="黏附張力" q={q.adhesionTension} details={['γLV·cosθ ≈ γS − γSL（書式 8.6）', gg ? 'γSL 用式 8.7' : null]} />
        <QuantityRow label="鋪展係數（S）" q={q.spreadingCoefficient} details={['S = γLV + γSL − γSV（Young 式）；S 為負時完全潤濕，為正時不完全潤濕', gg ? 'γSL 用式 8.7' : null]} />
      </QuantityTable>
      {r.verdict && (
        <div className="structure-notice" role="status">
          <p>
            <strong>判斷：{r.verdict}</strong>
          </p>
          <p>鋪展係數 S 為負時完全潤濕（液體鋪展）；S 為正時不完全潤濕。</p>
        </div>
      )}
      {r.reasons.map((w) => (
        <small key={w} className="form-warning"> 缺值：{plainText(w)}</small>
      ))}
      {r.notes.map((w) => (
        <small key={w} className="form-warning"> {plainText(w)}</small>
      ))}
    </>
  );
}
