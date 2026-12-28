// 引擎回應 → 面板的列（任務 I01）。每列一定有 value／unit／source／status；算不出的項目為 missing 並附原因，不隱藏。
import type { EngineQuantity, EngineReply } from './engineClient';

/** 三位有效數字的文字（wt% 顯示用） */
const sigFigs = (v: number) => String(Number(v.toPrecision(3)));

export interface PropertyRow {
  key: string;
  label: string;
  quantity: EngineQuantity;
  /** missing 或需要補充說明時的原因／備註 */
  reason?: string;
  /** 數值的來歷（任務 P8-6，結果頁的狀態詞用）：table＝取自 k／Tg 表、user＝使用者輸入、class＝類別預設；沒有＝照 quantity.status */
  origin?: 'table' | 'user' | 'class';
  /** 與密度同一來源的莫耳體積（cm³/mol；任務 P8-6，只有成分密度列才有） */
  vm?: number;
  /** 任務 P8-20：這個值所用方法的目錄 id（引擎回傳的 methodId，或固定方法的列由這裡指定；缺值的列沒有） */
  methodId?: string;
  /** 任務 P8-23：熱膨脹列的體膨脹係數 α（K⁻¹，＝ 3 × 顯示的線膨脹係數 β）；只放說明，不當主值 */
  alpha?: number;
  /** 任務 P8-26：有值時另列在說明的幾行（每個字串一行） */
  notes?: string[];
  /** 任務 P8-51：介電常數列的來源（引擎的 epsilonMethod）與是否為書的方法或文獻值；結果頁依它決定顯示哪些介電列 */
  epsMethod?: string;
  epsFromBookOrLiterature?: boolean;
  /** 任務 P8-51：配方吸濕量列：反應配對的個數（引擎 analyze_crosslink 的 pairs；混合介電常數只在 0 個時顯示） */
  pairCount?: number;
  /** 任務 P8-42 D：固體中有沒算進混合 Tg 的成分合計 ≥ 5 wt%，這個值只是上限（畫面寫「約 X °C 以下」） */
  belowOnly?: boolean;
  /** 任務 P8-42 D：數字下方的小字（「未計入：名稱（wt%），實際會更低」） */
  subText?: string;
}

/** 固定方法的列：有值且引擎沒有帶 methodId 時，指定目錄的 id（缺值的列不指定） */
function withId(row: PropertyRow, id: string): PropertyRow {
  return row.quantity.value !== null && row.methodId === undefined ? { ...row, methodId: id } : row;
}

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => v !== null && typeof v === 'object' && !Array.isArray(v);
const isQuantity = (v: unknown): v is EngineQuantity => isObj(v) && 'value' in v && 'status' in v && 'unit' in v && 'source' in v;

// ---------- 任務 P8-3：缺值時「使用者可以怎麼補」 ----------

/** 成分密度的來源（引擎 component_density 的 source）→ 面板顯示 */
export const DENSITY_SOURCE_TEXT: Record<string, string> = {
  given: '呼叫端提供的密度',
  userK: '堆積係數 k（使用者輸入；Vm = VvdW／k，D61）',
  tableK: '堆積係數 k（k 表名稱命中；Vm = VvdW／k，D61）',
  predicted: '書 Va（莫耳體積基團表，298 K）',
  user: '使用者輸入的密度（文獻或供應商資料，非預測）',
  class: '類別預設，非材料值（D57 類別係數換算 k）',
  newMethod: 'RDKit 3D 描述值＋文獻資料校準',
  literature: '文獻值（溶劑資料表或小分子資料表）',
};
export const DENSITY_ORDER_NOTE = '成分密度取得順序：聚合物＝堆積係數 k（使用者輸入 ＞ k 表名稱命中）＞ 使用者密度 ＞ 新方法；小分子＝文獻值 ＞ 使用者密度 ＞ 新方法（書 Va 只列作對照）';
export const DENSITY_REMEDY = '可以：填寫成分密度（文獻或供應商資料）、把成分名稱改成 k 表的材料名稱、或輸入堆積係數 k';
export const TG_REMEDY = '可以：在此成分的「參考材料 A」改選其他材料，或選「手動輸入」補上 A 的重複單元 SMILES 與 A 的 Tg（錨點）';
export const DIELECTRIC_MISSING_NOTE = '成分介電常數：書的極化基團表（式 11.8）算得出用書，算不出時小分子依序用實測值（文獻值）、Bouteloup 2019 片段式模型（估算值）、描述值估算；共聚物依單元加成';
export const POLYMER_HSP_MISSING_NOTE = '書的 HSP 基團貢獻缺這些基團時，改用 Stefanis–Panayiotou（2008）基團貢獻（任務 P8-9）';

function absent(unit: string): EngineQuantity {
  return { value: null, unit, source: '—', status: 'missing' };
}

/** 缺基團清單 → 「缺基團：…」 */
export function describeMissing(missing: unknown): string | undefined {
  if (!Array.isArray(missing) || missing.length === 0) return undefined;
  const items = missing.map((m) => {
    if (!isObj(m)) return String(m);
    const where = typeof m.description === 'string' ? m.description : typeof m.element === 'string' ? m.element : '';
    const why = typeof m.reason === 'string' && m.reason !== '' ? `（${m.reason}）` : '';
    const idx = typeof m.index === 'number' ? `原子 ${m.index}：` : '';
    return `${idx}${where}${why}`;
  });
  return `缺基團：${items.join('；')}`;
}

/** 整個請求失敗（引擎錯誤、HTTP 400、橋接拒絕）時的原因 */
function failure(reply: EngineReply | undefined): string | undefined {
  if (!reply) return '尚未取得計算結果';
  if (!reply.ok) return reply.error;
  if (reply.status !== 200 || reply.body.ok !== true) {
    const errors = reply.body.errors;
    return Array.isArray(errors) && errors.length ? errors.map(String).join('；') : `計算程式回應 HTTP ${reply.status}`;
  }
  return undefined;
}

/** 缺值的原因：不適用／不支援 → 引擎訊息；否則缺基團清單；再不然引擎訊息 */
function bodyReason(body: Obj, missing?: unknown): string | undefined {
  const message = typeof body.message === 'string' ? body.message : undefined;
  if (body.notApplicable === true || body.unsupported === true) return message;
  return describeMissing(missing ?? body.missing) ?? message;
}

function rowFrom(key: string, label: string, q: unknown, unit: string, reply: EngineReply | undefined, reasonIfMissing: () => string | undefined): PropertyRow {
  const failed = failure(reply);
  if (failed !== undefined || !isQuantity(q)) return { key, label, quantity: absent(unit), reason: failed ?? '計算程式沒有回傳此項' };
  if (q.status === 'missing' || q.value === null) return { key, label, quantity: q, reason: reasonIfMissing() ?? '計算程式沒有說明原因' };
  return { key, label, quantity: q, ...(typeof q.methodId === 'string' ? { methodId: q.methodId } : {}) };
}

export type UnitReplies = Partial<Record<string, EngineReply>>;

function bodyOf(reply: EngineReply | undefined): Obj {
  return reply && reply.ok && isObj(reply.body) ? reply.body : {};
}

/** 成分類型（任務 P8-17）：引擎 /joback 回報的 componentKind 是 oligomer（多官能反應性單體／樹脂，走寡聚物路徑） */
export function isOligomerReply(replies: UnitReplies): boolean {
  return bodyOf(replies['/joback']).componentKind === 'oligomer';
}

/** 單一對象（聚合物單元／小分子）的所有物性列 */
export function unitRows(replies: UnitReplies, polymer: boolean): PropertyRow[] {
  const rows: PropertyRow[] = [];
  const get = (path: string) => replies[path];
  const of = (path: string) => bodyOf(get(path));

  const vw = of('/vw');
  rows.push(withId(rowFrom('vw', 'VW（van der Waals 體積）', vw.quantity, 'cm³/mol', get('/vw'), () => bodyReason(vw)), 'vw.book'));

  if (polymer) {
    const tg = of('/tg');
    rows.push(withNotes(rowFrom('tg', 'Tg', tg.quantity, 'K', get('/tg'), () => bodyReason(tg)), [methodText(tg.method), typeof tg.methodNote === 'string' ? tg.methodNote : '']));
  } else {
    rows.push({
      key: 'tg',
      label: 'Tg',
      quantity: { value: null, unit: 'K', source: 'D56', status: 'missing' },
      reason: '不適用：小分子不計算 Tg，熔點與沸點見下（D56）',
    });
  }

  rows.push(...p6bRows(replies, polymer));

  const vm = of('/vm');
  rows.push(withId(rowFrom('vm', 'Vm（莫耳體積，298 K）', vm.quantity, 'cm³/mol', get('/vm'), () => bodyReason(vm)), 'density.book_va'));
  // 算不出時引擎只回 quantity（缺值）；密度沿用同一個原因
  const density = vm.density ?? (isQuantity(vm.quantity) ? { ...vm.quantity, unit: 'g/cm³' } : undefined);
  rows.push(withId(rowFrom('density', '密度（書 Va，298 K）', density, 'g/cm³', get('/vm'), () => bodyReason(vm)), 'density.book_va'));
  // 任務 P8-3：與配方混合密度同一順序的「採用值」（有送 /mixture-density 單一成分請求時才有）
  if (get('/mixture-density')) rows.push(usedDensityRow(get('/mixture-density')));

  // 任務 P8-23：結果頁顯示線膨脹係數 β ＝ α ÷ 3（一般規格書的 CTE）；體膨脹係數 α（E ÷ V，式 4.9）只放說明，計算照舊用 α
  const cte = of('/cte');
  const cq = isObj(cte.quantities) ? cte.quantities : {};
  const cteReason = () => bodyReason(cte);
  const withAlpha = (row: PropertyRow, alphaQ: unknown): PropertyRow =>
    isQuantity(alphaQ) && typeof alphaQ.value === 'number' && row.quantity.value !== null ? { ...row, alpha: alphaQ.value } : row;
  rows.push(withAlpha(withId(rowFrom('cte-rubbery', 'CTE β（線膨脹，橡膠態）', cq.rubberyBeta, 'K⁻¹', get('/cte'), cteReason), 'cte.rubbery'), cq.rubberyAlpha));
  rows.push(withAlpha(withId(rowFrom('cte-glassy', 'CTE β（線膨脹，玻璃態，式 4.8b）', cq.glassyBeta, 'K⁻¹', get('/cte'), cteReason), 'cte.glassy'), cq.glassyAlpha));
  rows.push(
    withAlpha(
      withId(
        rowFrom('cte-glassy-tg', 'CTE β（線膨脹，玻璃態，由 Tg，式 4.27）', cq.glassyFromTgBeta, 'K⁻¹', get('/cte'), () => {
          const gt = isObj(cte.glassyFromTg) ? cte.glassyFromTg : {};
          return cteReason() ?? (typeof gt.message === 'string' ? gt.message : '缺 Tg，無法由 Tg 估算');
        }),
        'cte.glassy',
      ),
      cq.glassyFromTgAlpha,
    ),
  );

  // 任務 P8-51：結果頁的 Tg 以下熱膨脹只用相似結構修正的單一值（上面三列保留給既有測試與資料，不在結果頁顯示）
  rows.push(withAlpha(withId(rowFrom('cte-glassy-similar', 'CTE β（線膨脹，玻璃態）', cq.glassyBetaSimilar, 'K⁻¹', get('/cte'), cteReason), 'cte.glassy'), cq.glassyAlphaSimilar));

  const fv = of('/free-volume');
  rows.push(withId(rowFrom('fv', '自由體積 Vf（使用者定義經驗法）', fv.quantity, 'cm³/mol', get('/free-volume'), () => bodyReason(fv, fv.components)), 'fv.empirical'));

  const de = of('/dielectric');
  const dq = isObj(de.quantities) ? de.quantities : {};
  const dielectric = isObj(de.dielectric) ? de.dielectric : {};
  const refraction = isObj(de.refraction) ? de.refraction : {};
  const epsReason = () => bodyReason(de, dielectric.missing) ?? (typeof dielectric.message === 'string' ? dielectric.message : undefined);
  const alphaReason = () => bodyReason(de, refraction.missing) ?? (typeof refraction.message === 'string' ? refraction.message : undefined);
  const epsNote = typeof de.epsilonNote === 'string' ? de.epsilonNote : '';
  const epsReason2 = () => (typeof de.epsilonReason === 'string' ? de.epsilonReason : undefined) ?? epsReason();
  const epsRow = withNotes(rowFrom('epsilon', '介電常數 ε', dq.epsilon, '', get('/dielectric'), epsReason2), dq.epsilon && isObj(dq.epsilon) && dq.epsilon.value !== null ? [methodText(de.epsilonMethod), epsNote] : []);
  rows.push({ ...epsRow, ...(typeof de.epsilonMethod === 'string' ? { epsMethod: de.epsilonMethod } : {}), epsFromBookOrLiterature: de.epsilonFromBookOrLiterature === true });
  // 任務 P8-8（D07 補註 2）：折射率（新方法；小分子有文獻值時用文獻值）
  const riNote = typeof de.refractiveIndexNote === 'string' ? de.refractiveIndexNote : '';
  rows.push(withNotes(rowFrom('refractive-index', '折射率 n', dq.refractiveIndex, '', get('/dielectric'), () => bodyReason(de)), isObj(dq.refractiveIndex) && dq.refractiveIndex.value !== null ? [methodText(de.refractiveIndexMethod), riNote] : []));
  rows.push(rowFrom('alpha-prime', '極化率 α′（體積）', dq.alphaPrime, 'Å³', get('/dielectric'), alphaReason));
  rows.push(rowFrom('alpha', '極化率 α（SI）', dq.alpha, 'J⁻¹ C² m²', get('/dielectric'), alphaReason));

  const jb = of('/joback');
  const jq = isObj(jb.quantities) ? jb.quantities : {};
  const tfReason = () => (jb.tfUnavailable ? '表 III 沒有此分子基團的 Tfi，Tf 算不出' : undefined);
  // 任務 P8-17：寡聚物路徑（多官能反應性單體／樹脂）不用 Joback，引擎回 tbReason／tfReason
  const own = (k: 'tbReason' | 'tfReason') => (typeof jb[k] === 'string' ? (jb[k] as string) : undefined);
  rows.push(rowFrom('tb', 'Tb（沸點，Joback）', jq.tb, 'K', get('/joback'), () => own('tbReason') ?? bodyReason(jb)));
  rows.push(rowFrom('tf', 'Tf（熔點，Joback）', jq.tf, 'K', get('/joback'), () => own('tfReason') ?? bodyReason(jb) ?? tfReason()));

  const tl = of('/tpsa-logp');
  const tq = isObj(tl.quantities) ? tl.quantities : {};
  rows.push(withId(rowFrom('tpsa', 'TPSA', tq.tpsa, 'Å²', get('/tpsa-logp'), () => bodyReason(tl)), 'tpsa.ertl'));
  const capped = tl.capped === true && typeof tl.note === 'string' ? tl.note : undefined;
  const logp = withId(rowFrom('logp', 'LogP（Crippen）', tq.logP, '', get('/tpsa-logp'), () => bodyReason(tl)), 'logp.crippen');
  rows.push(capped && !logp.reason ? { ...logp, reason: capped } : logp);
  return rows;
}

const strings = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : []);

/** 引擎回報的方法（任務 P8-8）→ 說明文字 */
export function methodText(method: unknown): string {
  if (method === 'book') return '方法：書的方法';
  if (method === 'newMethod') return '方法：RDKit 3D 描述值＋文獻資料校準';
  if (method === 'publicTg') return '方法：公開資料的相似結構';
  if (method === 'literature') return '方法：文獻值';
  // 任務 P8-44：分解溫度的三種公開值
  if (method === 'publicMeasured') return '方法：公開實測值（FAA 報告 Table A-1，氮氣、10 °C/min）';
  if (method === 'phenolicPublic') return '方法：酚醛公開值（3 筆公開值的平均，條件不一）';
  if (method === 'curedEpoxy') return '方法：環氧網路公開值（4 筆公開值的平均，條件不一）';
  if (method === 'bouteloup2019') return '方法：Bouteloup & Mathieu 2019 片段式 Kirkwood–Fröhlich 模型';
  return '';
}

/** 有備註或警告時併入列的說明（不覆蓋原有的缺值原因） */
function withNotes(row: PropertyRow, notes: string[]): PropertyRow {
  const extra = notes.filter((n) => n !== '');
  if (extra.length === 0) return row;
  return { ...row, reason: [row.reason, ...extra].filter((x): x is string => typeof x === 'string' && x !== '').join('；') };
}

/**
 * 吸濕量列（任務 P6B；任務 P8-27 起聚合物與小分子共用）：Table 18.14 基團加成，單位 g 水／100 g。
 * 聚合物名稱寫「非晶區」；小分子以分子為單位，名稱不寫。
 */
function moistureRow(replies: UnitReplies, polymer: boolean): PropertyRow {
  const get = (path: string) => replies[path];
  // 非聚合物沒有送 /moisture ＝ Liquid 區成分：溶劑不計吸濕（結果頁不顯示不適用的列）
  if (!polymer && replies['/moisture'] === undefined) {
    return { key: 'moisture', label: '吸濕量（25 °C）', quantity: { value: null, unit: 'g 水／100 g', source: '—', status: 'missing' }, reason: '不適用：Liquid 區成分不計吸濕' };
  }
  const mo = bodyOf(get('/moisture'));
  const rh = typeof mo.rh === 'number' ? mo.rh : undefined;
  const moReason = () => {
    const items = Array.isArray(mo.missingValues) ? mo.missingValues.filter(isObj).map((m) => String(m.reason ?? '')) : [];
    return items.length ? items.join('；') : bodyReason(mo);
  };
  return withId(
    withNotes(rowFrom('moisture', `吸濕量（25 °C，RH ${rh ?? '—'}${polymer ? '，非晶區' : ''}）`, mo.quantity, 'g 水／100 g', get('/moisture'), moReason), [
      ...strings(mo.warnings),
    ]),
    'moisture.book',
  );
}

/** 任務 P8-40：分解溫度說明裡的「五個值」與起點（引擎 /td 的 quantity.levels、t0K；沒有時回傳空字串） */
export function tdLevelsText(quantity: unknown): string {
  if (!isObj(quantity) || !isObj(quantity.levels)) return '';
  const lv = quantity.levels;
  const parts = [99, 98, 95, 90, 50].flatMap((x) => {
    const e = lv[String(x)];
    return isObj(e) && typeof e.tdC === 'number' && Number.isFinite(e.tdC) ? [`Td${x} ${Number(e.tdC.toFixed(1))} °C`] : [];
  });
  if (parts.length === 0) return '';
  const t0 = typeof quantity.t0K === 'number' && Number.isFinite(quantity.t0K) ? `；換算的起點是書的半分解溫度 Td,1/2 ${Number((quantity.t0K - 273.15).toFixed(1))} °C（書的數據約 3 K/min）` : '';
  return `各失重點（TdX：升溫到剩下 X % 重量時的溫度，氮氣，10 °C/min）：${parts.join('、')}${t0}`;
}

/** Tm、Td、吸濕性、體積／彈性模數（任務 P6B）。小分子的 Tm、Td、模數顯示不適用與原因，不隱藏；吸濕量小分子也算（任務 P8-27） */
function p6bRows(replies: UnitReplies, polymer: boolean): PropertyRow[] {
  if (!polymer) {
    const na = (key: string, label: string, unit: string, reason: string): PropertyRow => ({
      key,
      label,
      quantity: { value: null, unit, source: '—', status: 'missing' },
      reason,
    });
    return [
      na('tm', 'Tm（結晶熔點）', 'K', '不適用：小分子的熔點見 Tf（Joback，D56）'),
      na('td', '分解溫度 TdX', 'K', '不適用：只針對聚合物重複單元（Yd,1/2 基團貢獻）'),
      moistureRow(replies, false),
      na('modulus', '體積模數 K／剪切模數 G／泊松比 ν／楊氏模數 E', 'GPa', '不適用：只針對聚合物重複單元'),
    ];
  }
  const get = (path: string) => replies[path];
  const of = (path: string) => bodyOf(get(path));
  const rows: PropertyRow[] = [];

  const tm = of('/tm');
  // 任務 P8-10：可結晶判斷與方法（書 ＞ 新方法）寫進說明；判為不能結晶或判斷不出時引擎回「不適用」（結果頁不顯示）
  const cr = isObj(tm.crystallizable) ? tm.crystallizable : null;
  const crText = cr && typeof cr.reason === 'string' ? `可結晶判斷：${cr.reason}` : '';
  rows.push(withNotes(rowFrom('tm', 'Tm（結晶熔點，Ym）', tm.quantity, 'K', get('/tm'), () => bodyReason(tm)), [methodText(tm.method), typeof tm.methodNote === 'string' ? tm.methodNote : '', crText, ...strings(tm.warnings), typeof tm.notes === 'string' ? tm.notes : '']));

  const td = of('/td');
  // 任務 P8-40：分解溫度改成 TdX（升溫到剩下 X % 重量時的溫度，氮氣、10 °C/min），名稱依設定；說明一律列出五個值與換算的起點
  const tdLevel = typeof td.tdLevel === 'number' ? td.tdLevel : 95;
  rows.push(withNotes(rowFrom('td', `分解溫度 Td${tdLevel}（失重 ${100 - tdLevel} %）`, td.quantity, 'K', get('/td'), () => bodyReason(td)), [tdLevelsText(td.quantity), methodText(td.method), typeof td.methodNote === 'string' ? td.methodNote : '', ...strings(td.warnings), typeof td.notes === 'string' ? td.notes : '']));

  rows.push(moistureRow(replies, true));

  rows.push(...modulusRows(get('/modulus')));
  return rows;
}

const reasonOf = (q: unknown): string | undefined => (isObj(q) && typeof q.reason === 'string' && q.reason !== '' ? q.reason : undefined);

/** 彈性模數（任務 P6E）：K（各方法的平均或單一方法）、G、ν、E，加上各方法的 K 值。缺值顯示 missing 與原因 */
function modulusRows(reply: EngineReply | undefined): PropertyRow[] {
  const mod = bodyOf(reply);
  const moduli = isObj(mod.moduli) ? mod.moduli : {};
  const warnings = strings(mod.warnings);
  const notes = typeof mod.notes === 'string' ? mod.notes : '';
  const rows: PropertyRow[] = [];
  const bulk = isObj(moduli.bulk) ? moduli.bulk : {};
  const basis = typeof bulk.basis === 'string' ? bulk.basis : '';
  const bulkNote = isObj(moduli.bulk) && moduli.bulk.value !== null ? [methodText(moduli.bulk.method), typeof moduli.bulk.note === 'string' && moduli.bulk.note !== basis ? moduli.bulk.note : ''] : [];
  rows.push(withId(withNotes(rowFrom('modulus', '體積模數 K', moduli.bulk, 'GPa', reply, () => reasonOf(moduli.bulk) ?? bodyReason(mod)), [basis, ...bulkNote, ...warnings, notes]), 'modulus.bulk'));
  const noteOf = (q: unknown): string[] => (isObj(q) && q.value !== null ? [methodText(q.method), typeof q.note === 'string' ? q.note : ''] : []);
  rows.push(withId(withNotes(rowFrom('modulus-g', '剪切模數 G（Hartmann，U_H 書中暫定）', moduli.shear, 'GPa', reply, () => reasonOf(moduli.shear) ?? bodyReason(mod)), noteOf(moduli.shear)), 'modulus.shear'));
  rows.push(withId(withNotes(rowFrom('modulus-nu', '泊松比 ν（Table 13.2）', moduli.poisson, '', reply, () => reasonOf(moduli.poisson) ?? bodyReason(mod)), noteOf(moduli.poisson)), 'modulus.poisson_young'));
  rows.push(withId(withNotes(rowFrom('modulus-e', '楊氏模數 E（Table 13.2）', moduli.young, 'GPa', reply, () => reasonOf(moduli.young) ?? bodyReason(mod)), noteOf(moduli.young)), 'modulus.poisson_young'));
  const methods = Array.isArray(mod.methods) ? mod.methods.filter(isObj) : [];
  for (const m of methods) {
    const id = typeof m.id === 'string' ? m.id : 'method';
    const value = typeof m.value === 'number' ? m.value : null;
    const q: EngineQuantity = {
      value,
      unit: 'GPa',
      source: typeof m.equation === 'string' ? m.equation : '—',
      status: value === null ? 'missing' : 'predicted',
    };
    const why = [typeof m.reason === 'string' ? m.reason : undefined, describeMissing(m.missing)].filter((x): x is string => typeof x === 'string' && x !== '').join('；');
    rows.push(rowFrom(`modulus-${id}`, `K：${typeof m.name === 'string' ? m.name : id}`, q, 'GPa', reply, () => (why === '' ? undefined : why)));
  }
  return rows;
}

export interface FormulationReplies {
  tgMixing?: EngineReply;
  density?: EngineReply;
  dielectric?: EngineReply;
  /** 任務 P8-26：配方吸濕量（固體成分質量分率加權） */
  moisture?: EngineReply;
  /** 質量分率不完整等原因造成沒有送出混合密度／混合介電請求 */
  mixReason?: string | null;
}

/** 配方（混合）的物性列：成分 Tg、混合 Tg、混合密度、混合介電 */
export function formulationRows(r: FormulationReplies): PropertyRow[] {
  const rows: PropertyRow[] = [];

  const tgFailed = failure(r.tgMixing);
  const tg = bodyOf(r.tgMixing);
  const comps = Array.isArray(tg.components) ? tg.components.filter(isObj) : [];
  const model = isObj(tg.quantity) && typeof tg.quantity.source === 'string' ? tg.quantity.source : '—';
  if (tgFailed === undefined) {
    for (const c of comps) {
      const name = typeof c.name === 'string' ? c.name : '成分';
      const value = typeof c.tgK === 'number' ? c.tgK : null;
      const shownFlags = Array.isArray(c.flags) ? c.flags.filter((f): f is string => typeof f === 'string' && !/參考趨勢|待使用者審|待審/.test(f)) : [];
      const flags = shownFlags.length ? `（${shownFlags.join('、')}）` : '';
      rows.push({
        key: `tg-${String(c.id)}`,
        label: `成分 Tg：${name}`,
        quantity: { value, unit: 'K', source: value === null ? '—' : typeof c.tgModel === 'string' ? c.tgModel : model, status: value === null ? 'missing' : 'predicted' },
        ...(value === null ? { reason: componentTgMissingReason(c) } : componentTgNote(c, flags)),
        ...(value !== null && typeof c.methodId === 'string' ? { methodId: c.methodId } : {}),
      });
      // 任務 P8-4：採用表內值或相對 Tg 法時，書的基團加成算得出只列為對照，不進混合 Tg
      const book = isObj(c.bookComparison) ? c.bookComparison : null;
      if (book && typeof book.tgK === 'number') {
        rows.push({
          key: `tg-book-${String(c.id)}`,
          label: `成分 Tg（書的基團加成，對照）：${name}`,
          quantity: { value: book.tgK, unit: 'K', source: typeof book.model === 'string' ? book.model : '書的基團加成', status: 'predicted' },
          reason: '只列為對照，不進混合 Tg',
        });
      }
    }
  }
  const sources = Array.isArray(tg.componentSources) ? tg.componentSources.filter(isObj) : [];
  const sourceNote = sources.length ? `各成分採用的 Tg：${sources.map((x) => `${String(x.name)}＝${String(x.label)}${x.status === 'ok' ? '' : '（缺值）'}`).join('、')}` : '';
  const partial = isObj(tg.partial) ? tg.partial : null;
  const messages = Array.isArray(tg.messages) ? tg.messages.map(String).join('；') : undefined;
  const mixRow = rowFrom('tg-mix', '混合 Tg（Fox）', tg.quantity, 'K', r.tgMixing, () => [messages ?? '算不出', sourceNote].filter((x) => x !== '').join('；'));
  // 任務 P8-42 D：固體中沒算進混合 Tg 的成分（催化劑與標記為揮發的除外）合計 ≥ 5 wt% → 只給上限
  const unaccounted = Array.isArray(tg.unaccounted) ? tg.unaccounted.filter(isObj) : [];
  const upperOnly = tg.belowOnly === true && mixRow.quantity.value !== null && unaccounted.length > 0;
  const mixShown: PropertyRow = upperOnly
    ? {
        ...mixRow,
        belowOnly: true,
        subText: `未計入：${unaccounted.map((x) => `${String(x.name)}（${typeof x.wtPct === 'number' ? sigFigs(x.wtPct) : '?'} wt%）`).join('、')}，實際會更低`,
      }
    : mixRow;
  rows.push(withId(mixShown.reason === undefined && sourceNote !== '' ? { ...mixShown, reason: sourceNote } : mixShown, 'tg.fox_mix'));
  if (partial && typeof partial.tgK === 'number' && isObj(tg.quantity)) {
    rows.push({
      key: 'tg-mix-partial',
      label: '混合 Tg（部分，非完整配方）',
      quantity: { value: partial.tgK, unit: 'K', source: String(tg.quantity.source ?? '—'), status: 'predicted' },
      reason: `去除缺 Tg 的成分後只混：${Array.isArray(partial.included) ? partial.included.join('、') : ''}`,
    });
  }

  // 沒有送出請求（質量分率不完整等）時，以原因當作失敗
  const densReply: EngineReply | undefined = r.mixReason ? { ok: false, error: r.mixReason } : r.density;
  const dielReply: EngineReply | undefined = r.mixReason ? { ok: false, error: r.mixReason } : r.dielectric;
  const dens = bodyOf(densReply);
  const densQ = isObj(dens.quantities) ? dens.quantities : {};
  if (failure(densReply) === undefined) rows.push(...componentDensityRows(dens));
  rows.push(withId(rowFrom('mix-density', '混合密度（體積加成）', densQ.density, 'g/cm³', densReply, () => withRemedy(mixingReason(dens), dens)), 'density.volume_mix'));

  const diel = bodyOf(dielReply);
  const dielQ = isObj(diel.quantities) ? diel.quantities : {};
  const dielReason = () => [mixingReason(diel), DIELECTRIC_MISSING_NOTE].filter((x): x is string => typeof x === 'string' && x !== '').join('；');
  rows.push(withId(rowFrom('mix-eps-lich', '混合介電 ε（Lichtenecker）', dielQ.lichtenecker, '', dielReply, dielReason), 'epsilon.lichtenecker'));
  rows.push(withId(rowFrom('mix-eps-upper', '混合介電 ε（Wiener 上界）', dielQ.wienerUpper, '', dielReply, dielReason), 'epsilon.lichtenecker'));
  rows.push(withId(rowFrom('mix-eps-lower', '混合介電 ε（Wiener 下界）', dielQ.wienerLower, '', dielReply, dielReason), 'epsilon.lichtenecker'));

  // 任務 P8-26：配方吸濕量 ＝ Σ（固體成分質量分率 × 成分吸濕量）；成分的值、未涵蓋基團、反應基團的說明放在列的說明
  const moistReply: EngineReply | undefined = r.mixReason ? { ok: false, error: r.mixReason } : r.moisture;
  const moist = bodyOf(moistReply);
  const moistComps = Array.isArray(moist.components) ? moist.components.filter(isObj) : [];
  const compText = moistComps.map((c) => `${String(c.name)}（質量分率 ${Number((Number(c.massFraction) * 100).toFixed(2))} %）＝${typeof c.value === 'number' ? `${Number(c.value.toPrecision(4))} g 水／100 g` : `算不出（${typeof c.reason === 'string' ? c.reason : '—'}）`}`);
  const moistRow = rowFrom('mix-moisture', '吸濕量（25 °C，配方）', moist.quantity, 'g 水／100 g', moistReply, () => (typeof moist.reason === 'string' ? moist.reason : bodyReason(moist)));
  // 任務 P8-51：用固化後的結構；列出實際計入的反應（同一規則只算一次）
  const cured = Array.isArray(moist.curedReactions) ? moist.curedReactions.filter(isObj).map((x) => (typeof x.label === 'string' ? x.label : String(x.ruleId))) : [];
  rows.push(
    withId(
      {
        ...moistRow,
        ...(typeof moist.pairCount === 'number' ? { pairCount: moist.pairCount } : {}),
        notes: [compText.length ? `各成分的吸濕量與質量分率：${compText.join('；')}` : '', cured.length ? `固化後結構計入的反應：${cured.join('、')}` : '', ...strings(moist.warnings)].filter((x) => x !== ''),
      },
      'moisture.book',
    ),
  );
  return rows;
}

/** 單一對象的成分密度採用值（k ＞ 書 Va ＞ 使用者密度 ＞ 類別預設） */
function usedDensityRow(reply: EngineReply | undefined): PropertyRow {
  const label = '密度（採用值，依取得順序）';
  const failed = failure(reply);
  if (failed !== undefined) return { key: 'density-used', label, quantity: absent('g/cm³'), reason: failed };
  const row = componentDensityRows(bodyOf(reply), 'density-used-')[0];
  if (!row) return { key: 'density-used', label, quantity: absent('g/cm³'), reason: '計算程式沒有回傳此項' };
  return { ...row, key: 'density-used', label, reason: [row.reason, DENSITY_ORDER_NOTE].filter((x): x is string => typeof x === 'string' && x !== '').join('；') };
}

/** 成分 Tg 缺值：原因＋可以怎麼補（有參考材料 A 但算不出時用引擎的 remedy）；沒指定 A 時附上提示 */
function componentTgMissingReason(c: Obj): string {
  const why = typeof c.missingReason === 'string' ? c.missingReason : '算不出';
  if (isObj(c.fallback)) return `${why}。${typeof c.fallback.remedy === 'string' ? c.fallback.remedy : TG_REMEDY}`;
  return typeof c.hint === 'string' ? `${why}；${c.hint}` : why;
}

const fmtC = (v: unknown) => (typeof v === 'number' ? `${Number(v.toFixed(2))} °C` : '—');

/** 堆積係數 k 的來源（相對 Tg 法各單元；任務 P8-5）→ 白話 */
export const PACKING_K_SOURCE_TEXT: Record<string, string> = {
  user: '使用者輸入',
  table: '表內（k／Tg 表）',
  class: '類別預設，非材料值',
};

/** 相對 Tg 法各單元用的 k 與來源：「PS 單元 k = 0.5988（類別預設，非材料值）」；沒有 k 時寫 Vm 的來源 */
export function unitKText(units: unknown, side: string): string {
  const list = Array.isArray(units) ? units.filter(isObj) : [];
  if (list.length === 0) return '';
  const parts = list.map((u) => {
    const label = typeof u.label === 'string' ? u.label : '單元';
    if (typeof u.packingK === 'number') {
      const src = typeof u.packingKSource === 'string' ? PACKING_K_SOURCE_TEXT[u.packingKSource] ?? u.packingKSource : '來源不明';
      return `${label} k = ${Number(u.packingK.toPrecision(4))}（${src}）`;
    }
    return `${label} 沒有 k（${typeof u.vmLabel === 'string' ? u.vmLabel : 'Vm 缺值'}）`;
  });
  return `${side}各單元的堆積係數 k：${parts.join('、')}`;
}

/** 成分 Tg 有值時的說明（白話）：採用哪個來源、用了哪個 A、A 的 Tg、Δf、Δα 來源、警示 */
function componentTgNote(c: Obj, flags: string): { reason?: string; origin?: 'table' } {
  if (c.tgSource === 'table' && isObj(c.tableTg)) {
    const t = c.tableTg;
    const range = typeof t.lowerC === 'number' && t.lowerC !== t.upperC;
    const parts = [
      `採用 k／Tg 表的值：「${String(t.material)}」Tg ${String(t.raw)} °C（組成沒改，不估算）`,
      range ? `數值欄與混合 Tg 取範圍中點 ${fmtC(t.tgC)}` : '',
    ];
    return { reason: parts.filter((x) => x !== '').join('；'), origin: 'table' };
  }
  if (c.tgMethod === 'bondiRelativeTg' && isObj(c.relativeTg)) {
    const rt = c.relativeTg;
    const ref = isObj(rt.reference) ? rt.reference : {};
    const tgA = isObj(rt.tgA) ? rt.tgA : {};
    const aName = typeof ref.name === 'string' && ref.name !== '' ? `「${ref.name}」` : '';
    const aFrom = ref.mode === 'table' ? '從 k／Tg 表選' : '手動輸入';
    const tgAFrom = tgA.source === 'table' ? `由 k／Tg 表帶出${typeof tgA.raw === 'string' && tgA.raw.includes('–') ? `，原文 ${tgA.raw} °C，取範圍中點` : ''}` : '你輸入的錨點';
    const parts = [
      `採用相對 Tg 法：參考材料 A${aName}（${aFrom}）`,
      `A 的 Tg ${fmtC(tgA.tgC)}（${tgAFrom}）`,
      unitKText(rt.aUnits, 'A '),
      unitKText(rt.bUnits, '本成分（B）'),
      typeof rt.deltaF === 'number' ? `Δf = ${Number(rt.deltaF.toPrecision(4))}` : '',
      typeof rt.alphaLabel === 'string' ? (rt.alphaLabel.includes('Δα') ? rt.alphaLabel : `Δα：${rt.alphaLabel}`) : '',
      ...strings(rt.warnings),
      '未做分子量修正',
    ];
    return { reason: parts.filter((x) => x !== '').join('；') };
  }
  if (c.tgSource === 'copolymerFox') {
    // 任務 P8-29：共聚物各單元分別算 Tg 再以 Fox 式合併；tgNote 已列出各單元的質量分率、Tg 與方法
    const parts = [typeof c.tgNote === 'string' ? c.tgNote : '', typeof c.tgUncertaintyReason === 'string' ? c.tgUncertaintyReason : '', flags ? `可信度標記${flags}` : ''].filter((x) => x !== '');
    return { reason: parts.join('；') };
  }
  if (c.tgSource === 'newMethod') {
    const parts = [
      '方法：新方法（書的基團加成算不出）',
      typeof c.tgNote === 'string' ? c.tgNote : '',
      typeof c.bookMissingReason === 'string' ? `書的基團加成：${c.bookMissingReason}` : '',
      flags ? `可信度標記${flags}` : '',
    ].filter((x) => x !== '');
    return { reason: parts.join('；') };
  }
  const label = c.tgSource === 'publicTg' ? '方法：公開資料的相似結構' : c.tgSource === 'book' ? (typeof c.tgSourceLabel === 'string' ? `方法：${c.tgSourceLabel}` : '方法：書的基團加成') : '';
  const parts = [label, typeof c.tgNote === 'string' ? c.tgNote : '', flags ? `可信度標記${flags}` : '', typeof c.hint === 'string' ? c.hint : ''].filter((x) => x !== '');
  return parts.length ? { reason: parts.join('；') } : {};
}

/** 混合密度缺值時附上「可以怎麼補」（引擎的 remedy；沒有就用通用說明） */
function withRemedy(why: string | undefined, body: Obj): string | undefined {
  if (why === undefined) return undefined;
  const missing = Array.isArray(body.missing) ? body.missing.filter(isObj) : [];
  const remedies = Array.from(new Set(missing.map((m) => (typeof m.remedy === 'string' ? m.remedy : '')).filter((x) => x !== '')));
  return [why, ...(remedies.length ? remedies : missing.length ? [DENSITY_REMEDY] : [])].join('；');
}

/** 每個成分的密度與實際用的來源（k 表／使用者 k／書 Va／使用者密度／類別預設） */
export function componentDensityRows(body: Obj, keyPrefix = 'density-'): PropertyRow[] {
  const comps = Array.isArray(body.components) ? body.components.filter(isObj) : [];
  const missing = Array.isArray(body.missing) ? body.missing.filter(isObj) : [];
  return comps.map((c, i) => {
    const name = typeof c.name === 'string' ? c.name : `成分 ${i + 1}`;
    const value = typeof c.density === 'number' ? c.density : null;
    const src = typeof c.densitySource === 'string' ? c.densitySource : null;
    const sourceText = src === null ? '—' : DENSITY_SOURCE_TEXT[src] ?? src;
    const label = `成分密度：${name}`;
    if (value === null) {
      const m = missing.find((x) => x.index === i);
      const why = m && typeof m.reason === 'string' ? m.reason : '算不出';
      const remedy = m && typeof m.remedy === 'string' ? m.remedy : DENSITY_REMEDY;
      return { key: `${keyPrefix}${i}`, label, quantity: { value: null, unit: 'g/cm³', source: '—', status: 'missing' }, reason: `${why}；${remedy}` };
    }
    const units = Array.isArray(c.units) ? c.units.filter(isObj) : [];
    const notes = [
      typeof c.detail === 'string' ? c.detail : '',
      typeof c.userDensitySource === 'string' ? `來源：${c.userDensitySource}` : '',
      units.length > 1 ? `共聚物：${units.map((u) => `單元 ${String(u.index)}（x = ${typeof u.molFraction === 'number' ? Number(u.molFraction.toPrecision(4)) : '—'}，${typeof u.source === 'string' ? DENSITY_SOURCE_TEXT[u.source] ?? u.source : '—'}）`).join('、')}，按莫耳分率加權 Σx·M ÷ Σx·Vm` : '',
      typeof c.densitySourceLabel === 'string' && src === 'newMethod' ? '方法：新方法' : '',
      ...strings(c.densityNotes),
    ].filter((x) => x !== '');
    const origin = src === 'user' || src === 'given' ? 'user' : src === 'class' ? 'class' : src === 'literature' ? 'table' : undefined;
    return {
      key: `${keyPrefix}${i}`,
      label,
      quantity: { value, unit: 'g/cm³', source: sourceText, status: 'predicted' },
      ...(notes.length ? { reason: notes.join('；') } : {}),
      ...(origin ? { origin } : {}),
      ...(typeof c.vm === 'number' ? { vm: c.vm } : {}),
      ...(typeof c.methodId === 'string' ? { methodId: c.methodId } : {}),
    };
  });
}

function mixingReason(body: Obj): string | undefined {
  return typeof body.message === 'string' ? body.message : describeMissing(body.missing);
}
