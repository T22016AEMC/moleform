// 引擎物性列 → 結果頁八類的列（任務 P8-6，依名稱詞表）。純函式，Node 即可測試；不計算任何化學量。
// 名稱照詞表：「性質（符號）— 成分名」「性質（符號）— 配方」；同一類內成分與配方放一起（同一性質的成分列之後接配方列）。
// 合併只改顯示：密度三合一（採用值為主值，書 Va 放說明）、莫耳體積與密度同一來源、熱膨脹（Tg 以下）兩種算法為範圍、
// 介電（配方）Lichtenecker 為主值、Wiener 上下界為範圍；極化率、各方法的體積模數、混合 Tg 的「部分」收進說明。數值一律沿用引擎回傳的值。
import type { PropertyRow } from '../engine/propertyRows';
import { DEFAULT_TD_LEVEL, tdLevelText } from '../engine/propertyRequests';
import { singlePm } from '../../core/methods/catalog';
import type { ResultItem } from './ResultList';
import type { CategoryId } from './vocabulary';
import { rowLabelOf } from './layout';
import { sig } from './numberFormat';

/** 與 P8-5 的物性列相同的數字格式（6 位有效數字） */
export const fmtValue = (v: number): string => String(Number(v.toPrecision(6)));

export interface CatalogComponent {
  id: string;
  name: string;
  polymer: boolean;
  /** 多官能反應性單體／樹脂（寡聚物路徑，任務 P8-17）：成分 Tg 來自配方 Tg 的成分列；熔點只用文獻值、不給沸點 */
  oligomer?: boolean;
  /** 共聚物各單元（兩種以上才給）：SMILES 與比例文字 */
  copolymerUnits?: { smiles: string; fraction: number }[] | null;
  fractionBasis?: 'mol' | 'wt';
}

export interface CatalogInput {
  components: CatalogComponent[];
  /** 成分 id → 該成分的物性列（unitRows） */
  byComponent: Record<string, PropertyRow[] | undefined>;
  /** 配方（混合）的物性列（formulationRows）；沒有為 null */
  formulation: PropertyRow[] | null;
  /** 吸濕量的相對濕度（0–1） */
  rh: number;
  /** 任務 P8-40：分解溫度的定義（99、98、95、90、50；省略＝95）；列名依它寫「分解溫度 Td95（失重 5 %）」 */
  tdLevel?: number;
  /** 任務 P8-9：「要算哪些」有勾的列才顯示（類別、性質）；省略＝全部顯示 */
  shown?: (cat: CategoryId, prop: string) => boolean;
}

const ORIGIN_STATUS = { table: '文獻值', user: '使用者輸入', class: '預設值' } as const;

const nameOf = (c: CatalogComponent) => (c.name.trim() === '' ? '（未命名）' : c.name);

function unitNote(c: CatalogComponent): string | null {
  if (!c.copolymerUnits || c.copolymerUnits.length < 2) return null;
  const basis = c.fractionBasis === 'wt' ? 'wt%' : 'mol%';
  return `共聚物 ${c.copolymerUnits.length} 個單元：${c.copolymerUnits.map((u, i) => `單元 ${i + 1} ${u.smiles}（${Number(u.fraction.toFixed(4))} ${basis}）`).join('、')}`;
}

/** 一個引擎列 → 一列。extra.details 放在原本的來源與說明之後 */
export function rowItem(key: string, label: string, row: PropertyRow | undefined, extra: { details?: (string | null | undefined)[]; range?: string; status?: string; methodId?: string } = {}): ResultItem | null {
  if (!row) return null;
  const q = row.quantity;
  const missing = q.value === null;
  const id = extra.methodId ?? row.methodId;
  // Joback 法的 ± 來自校準結果檔（descriptor_test_errors.csv），不在這裡手打
  const joback = id === 'tb.joback' || id === 'tm.joback';
  return {
    key,
    label,
    value: missing ? null : fmtValue(q.value as number),
    unit: q.unit,
    status: extra.status ?? (row.origin && !missing ? ORIGIN_STATUS[row.origin] : q.status),
    ...(missing && row.reason ? { reason: row.reason } : {}),
    ...(extra.range ? { range: extra.range } : {}),
    ...(!missing && row.belowOnly ? { belowOnly: true, ...(row.subText ? { subText: row.subText } : {}) } : {}),
    ...(!missing && q.uncertainty && !row.belowOnly ? { pm: String(Number(q.uncertainty.value.toPrecision(3))) } : {}),
    ...(!missing && !q.uncertainty && joback && singlePm(id) !== null ? { pm: String(Number((singlePm(id) as number).toPrecision(3))) } : {}),
    ...(!missing && id ? { methodId: id } : {}),
    details: [q.source && q.source !== '—' ? `來源：${q.source}` : null, !missing ? row.reason : null, ...(!missing ? row.notes ?? [] : []), ...(extra.details ?? []), !missing ? alphaLine([row.alpha]) : null],
  };
}

const find = (rows: PropertyRow[] | undefined, key: string) => rows?.find((r) => r.key === key);
const val = (r: PropertyRow | undefined) => (r && r.quantity.value !== null ? r.quantity.value : null);

/** 兩個值 → 「小～大」（同值時只寫一個） */
export function rangeText(a: number, b: number): string {
  const lo = Math.min(a, b);
  const hi = Math.max(a, b);
  return lo === hi ? fmtValue(lo) : `${fmtValue(lo)}～${fmtValue(hi)}`;
}

/** 任務 P8-23：熱膨脹顯示線膨脹係數 β，體膨脹係數 α（＝ 3β，書式 4.9）放說明；多個值（兩種算法）寫成範圍 */
export function alphaLine(alphas: (number | undefined)[]): string | null {
  const v = alphas.filter((x): x is number => typeof x === 'number').map((x) => x * 1e6);
  if (v.length === 0) return null;
  const lo = sig(Math.min(...v));
  const hi = sig(Math.max(...v));
  return `體膨脹係數 α ＝ ${lo === hi ? lo : `${lo}–${hi}`} ppm/K（＝ 3 × 線膨脹係數，書式 4.9）`;
}

/** 熱膨脹（Tg 以下）：兩種算法都有值 → 數值寫範圍；只有一種 → 該值，另一種的缺值原因放說明 */
function glassyCteItem(key: string, label: string, a: PropertyRow | undefined, b: PropertyRow | undefined, common: (string | null)[]): ResultItem | null {
  if (!a && !b) return null;
  const va = val(a);
  const vb = val(b);
  const each = [a ? `不需 Tg 的算法：${va === null ? `缺值（${a.reason ?? '—'}）` : `${fmtValue(va)} ${a.quantity.unit}`}${a.quantity.source && a.quantity.source !== '—' ? `；來源：${a.quantity.source}` : ''}` : null,
    b ? `由 Tg 估算的算法：${vb === null ? `缺值（${b.reason ?? '—'}）` : `${fmtValue(vb)} ${b.quantity.unit}`}${b.quantity.source && b.quantity.source !== '—' ? `；來源：${b.quantity.source}` : ''}；此算法用的 Tg 是成分明細顯示的成分 Tg（沒有時用書的基團加成，算不出時用新方法）` : null];
  if (va !== null && vb !== null) {
    return { key, label, value: rangeText(va, vb), unit: (a as PropertyRow).quantity.unit, status: (a as PropertyRow).quantity.status, methodId: 'cte.glassy', details: ['兩種算法的結果寫成範圍，不替你挑主值', ...each, alphaLine([(a as PropertyRow).alpha, (b as PropertyRow).alpha]), ...common] };
  }
  const base = va !== null ? a : vb !== null ? b : a ?? b;
  const item = rowItem(key, label, base, { details: [...each, ...common] });
  return item;
}

/** 一個成分在各類的列 */
function componentItems(c: CatalogComponent, rows: PropertyRow[] | undefined, tgRow: PropertyRow | undefined, rh: number, tdLevel: number): Partial<Record<CategoryId, Record<string, ResultItem[]>>> {
  const n = nameOf(c);
  const k = (s: string) => `${c.id}-${s}`;
  const units = unitNote(c);
  // 共聚物：這些單一對象的物性只用第一種單元計算（P8-5 起照舊），說明寫明
  const firstOnly = units ? ['共聚物：此項只用第一種單元計算（各單元加權尚未提供）', units] : [];
  // 任務 P8-10：Tm、Td、熱膨脹、模數改送各單元（依單元加成或加權），不再只用第一種單元
  const perUnit = units ? ['共聚物：依各單元加成或加權（見方法說明）', units] : [];
  const out: Partial<Record<CategoryId, Record<string, ResultItem[]>>> = {};
  const put = (cat: CategoryId, prop: string, item: ResultItem | null) => {
    if (!item) return;
    const bucket = (out[cat] ??= {});
    // 任務 P8-16：成分明細的列名（不含成分名）與欄（成分 id）
    (bucket[prop] ??= []).push({ ...item, row: rowLabelOf(item.label), colId: c.id });
  };
  if (!rows) return out;

  // ---- 熱性質 ----
  if (c.polymer) {
    put('thermal', 'tg', tgRow ? rowItem(k('tg'), `玻璃轉移溫度（Tg）— ${n}`, tgRow, { details: units ? [units] : [] }) : rowItem(k('tg'), `玻璃轉移溫度（Tg）— ${n}`, { key: 'tg', label: '', quantity: { value: null, unit: 'K', source: '—', status: 'missing' }, reason: '成分 Tg 只計算配方固體區的成分：此成分不在固體區' }));
  } else if (c.oligomer) {
    put('thermal', 'tg', tgRow ? rowItem(k('tg'), `玻璃轉移溫度（Tg）— ${n}`, tgRow, {}) : rowItem(k('tg'), `玻璃轉移溫度（Tg）— ${n}`, { key: 'tg', label: '', quantity: { value: null, unit: 'K', source: '—', status: 'missing' }, reason: '成分 Tg 只計算配方固體區的成分：此成分不在固體區' }));
  } else {
    put('thermal', 'tg', rowItem(k('tg'), `玻璃轉移溫度（Tg）— ${n}`, find(rows, 'tg')));
  }
  const tm = find(rows, 'tm');
  const tf = find(rows, 'tf');
  const lit = (r: PropertyRow | undefined) => r?.quantity.status === 'literature';
  if (c.polymer) put('thermal', 'tm', rowItem(k('tm'), `熔點（Tm）— ${n}`, tm, { details: [...perUnit, tf && val(tf) !== null ? `小分子方法（Joback）的熔點：${fmtValue(val(tf) as number)} K（只供參考）` : null] }));
  else if (c.oligomer) put('thermal', 'tm', rowItem(k('tm'), `熔點（Tm）— ${n}`, tf, lit(tf) ? { details: ['多官能反應性單體／樹脂：只用文獻熔點，不用 Joback（任務 P8-17）'] } : {}));
  else put('thermal', 'tm', rowItem(k('tm'), `熔點（Tm）— ${n}`, tf, lit(tf) ? { details: ['任務 P8-10：溶劑資料表有文獻值時優先於 Joback（D72、D76）'] } : {}));
  const tb = find(rows, 'tb');
  if (c.oligomer) put('thermal', 'tb', rowItem(k('tb'), `沸點（Tb）— ${n}`, tb));
  else if (c.polymer && val(tb) === null) put('thermal', 'tb', rowItem(k('tb'), `沸點（Tb）— ${n}`, { key: 'tb', label: '', quantity: { value: null, unit: 'K', source: '—', status: 'missing' }, reason: '不適用：沸點只算小分子（含連接點 * 的重複單元不計算）' }, { details: [tb?.reason ? `原因：${tb.reason}` : null] }));
  else put('thermal', 'tb', rowItem(k('tb'), `沸點（Tb）— ${n}`, tb, { details: firstOnly }));
  put('thermal', 'td', rowItem(k('td'), `分解溫度 ${tdLevelText(tdLevel)}— ${n}`, find(rows, 'td'), { details: perUnit }));
  put('thermal', 'cte-rubbery', rowItem(k('cte-r'), `線膨脹係數 CTE（Tg 以上）— ${n}`, find(rows, 'cte-rubbery'), { details: perUnit }));
  put('thermal', 'cte-glassy', glassyCteItem(k('cte-g'), `線膨脹係數 CTE（Tg 以下）— ${n}`, find(rows, 'cte-glassy'), find(rows, 'cte-glassy-tg'), perUnit));
  put('thermal', 'fv', rowItem(k('fv'), `自由體積（Vf）— ${n}`, find(rows, 'fv'), { details: units ? ['共聚物：按莫耳分率加權各單元', units] : [] }));

  // ---- 密度與體積 ----
  put('density', 'vw', rowItem(k('vw'), `凡得瓦體積（VW）— ${n}`, find(rows, 'vw'), { details: firstOnly }));
  const used = find(rows, 'density-used');
  const book = find(rows, 'density');
  const bookVm = find(rows, 'vm');
  const bookText = (r: PropertyRow | undefined, unit: string, what: string) => (r && val(r) !== null ? `書 Va（298 K）的${what}：${fmtValue(val(r) as number)} ${unit}${units ? '（只用第一種單元）' : ''}` : null);
  // 莫耳體積：與密度同一來源（採用值）。採用值的來源沒有莫耳體積（使用者輸入的密度）→ 缺值並說明，書 Va 的值放說明
  if (used && val(used) !== null && used.vm !== undefined) {
    put('density', 'vm', {
      key: k('vm'),
      label: `莫耳體積（Vm）— ${n}`,
      value: fmtValue(used.vm),
      unit: 'cm³/mol',
      status: used.origin ? ORIGIN_STATUS[used.origin] : used.quantity.status,
      details: [`與密度同一來源：${used.quantity.source}`, bookText(bookVm, 'cm³/mol', '莫耳體積')],
    });
  } else if (used && val(used) !== null) {
    put('density', 'vm', {
      key: k('vm'),
      label: `莫耳體積（Vm）— ${n}`,
      value: null,
      unit: 'cm³/mol',
      status: 'missing',
      reason: '密度用的是你輸入的值，沒有同一來源的莫耳體積；書 Va 的值見說明',
      details: [bookText(bookVm, 'cm³/mol', '莫耳體積')],
    });
  } else {
    put('density', 'vm', rowItem(k('vm'), `莫耳體積（Vm）— ${n}`, used ? { ...used, quantity: { ...used.quantity, unit: 'cm³/mol' } } : bookVm, { details: firstOnly }));
  }
  put('density', 'density', rowItem(k('density'), `密度— ${n}`, used ?? book, { details: [used ? bookText(book, 'g/cm³', '密度') : null, units && !used ? firstOnly[0] : null] }));

  // ---- 機械與吸濕 ----
  const methodRows = (rows ?? []).filter((r) => r.key.startsWith('modulus-') && !['modulus-g', 'modulus-nu', 'modulus-e'].includes(r.key));
  const methodText = methodRows.map((r) => `${r.label.replace(/^K：/, '體積模數的算法：')}＝${val(r) === null ? `缺值（${r.reason ?? '—'}）` : `${fmtValue(val(r) as number)} GPa`}`);
  put('mechanical', 'modulus', rowItem(k('mod-k'), `體積模數（K）— ${n}`, find(rows, 'modulus'), { details: [...methodText, ...perUnit] }));
  if (c.polymer) {
    put('mechanical', 'modulus-g', rowItem(k('mod-g'), `剪切模數（G）— ${n}`, find(rows, 'modulus-g'), { details: perUnit }));
    put('mechanical', 'modulus-nu', rowItem(k('mod-nu'), `泊松比（ν）— ${n}`, find(rows, 'modulus-nu'), { details: perUnit }));
    put('mechanical', 'modulus-e', rowItem(k('mod-e'), `楊氏模數（E）— ${n}`, find(rows, 'modulus-e'), { details: perUnit }));
  }
  put('mechanical', 'moisture', rowItem(k('moisture'), `吸濕量（25 °C，相對濕度 ${Number((rh * 100).toFixed(1))}%）— ${n}`, find(rows, 'moisture'), { details: [c.polymer ? '只計算非晶區' : '小分子：以分子為單位', ...(units ? ['共聚物：各單元依質量分率加權', units] : [])] }));

  // ---- 電性 ----
  const alpha = [find(rows, 'alpha-prime'), find(rows, 'alpha')]
    .filter((r): r is PropertyRow => r !== undefined)
    .map((r) => `${r.key === 'alpha' ? '極化率 α（SI）' : '極化率 α′（體積）'}：${val(r) === null ? `缺值（${r.reason ?? '—'}）` : `${fmtValue(val(r) as number)} ${r.quantity.unit}`}`);
  // 任務 P8-8：介電常數與折射率的共聚物依各單元加權（請求送 units），不再只用第一種單元
  const weighted = units ? ['共聚物：依各單元加權', units] : [];
  put('electrical', 'refractive-index', rowItem(k('ri'), `折射率（n）— ${n}`, find(rows, 'refractive-index'), { details: weighted }));
  // 任務 P8-30：共聚物的 ε 是各單元分別算再合併，方法說明已寫在 ε 的說明欄，這裡只補單元組成
  put('electrical', 'epsilon', rowItem(k('eps'), `介電常數（ε）— ${n}`, find(rows, 'epsilon'), { details: [...alpha, ...(units ? [units] : [])] }));

  // ---- 分子描述符 ----
  put('descriptor', 'tpsa', rowItem(k('tpsa'), `極性表面積（TPSA）— ${n}`, find(rows, 'tpsa'), { details: firstOnly }));
  put('descriptor', 'logp', rowItem(k('logp'), `油水分配係數（logP）— ${n}`, find(rows, 'logp'), { details: firstOnly }));
  return out;
}

/** 配方（混合）的列 */
function formulationItems(rows: PropertyRow[], rh: number): Partial<Record<CategoryId, Record<string, ResultItem[]>>> {
  const out: Partial<Record<CategoryId, Record<string, ResultItem[]>>> = {};
  const put = (cat: CategoryId, prop: string, item: ResultItem | null) => {
    if (!item) return;
    ((out[cat] ??= {})[prop] ??= []).push(item);
  };
  const partial = find(rows, 'tg-mix-partial');
  put('thermal', 'tg', rowItem('mix-tg', '玻璃轉移溫度（Tg）— 配方', find(rows, 'tg-mix'), {
    details: ['只混固體區（催化劑／起始劑與揮發／分解成分不混入）', partial && val(partial) !== null ? `去除缺 Tg 的成分後的部分值：${fmtValue(val(partial) as number)} K（${partial.reason ?? ''}）` : null],
  }));
  put('density', 'density', rowItem('mix-density', '密度— 配方', find(rows, 'mix-density'), { details: ['只混固體區'] }));
  const lich = find(rows, 'mix-eps-lich');
  const up = val(find(rows, 'mix-eps-upper'));
  const lo = val(find(rows, 'mix-eps-lower'));
  put('electrical', 'epsilon', rowItem('mix-eps', '介電常數（ε）— 配方', lich, {
    ...(up !== null && lo !== null && val(lich) !== null && lo !== up ? { range: rangeText(lo, up) } : {}),
    details: ['主值：Lichtenecker 對數混合；範圍：Wiener 下界～上界', up !== null ? `Wiener 上界：${fmtValue(up)}` : null, lo !== null ? `Wiener 下界：${fmtValue(lo)}` : null],
  }));
  // 任務 P8-26：配方吸濕量（固化後膜）；名稱帶相對濕度，單位 g 水／100 g
  put('mechanical', 'moisture', rowItem('mix-moisture', `吸濕量（25 °C，相對濕度 ${Number((rh * 100).toFixed(1))} %）— 配方`, find(rows, 'mix-moisture'), { details: ['只計算固體區（催化劑／起始劑與揮發／分解成分不計）'] }));
  return out;
}

/** 各類的列（只回傳物性相關的五類；配方組成、溶劑、反應由各自的區塊產生） */
export function catalogItems(input: CatalogInput): Partial<Record<CategoryId, ResultItem[]>> {
  const per = input.components.map((c) => componentItems(c, input.byComponent[c.id], find(input.formulation ?? undefined, `tg-${c.id}`), input.rh, input.tdLevel ?? DEFAULT_TD_LEVEL));
  const mix = input.formulation ? formulationItems(input.formulation, input.rh) : {};
  const order: Record<string, string[]> = {
    thermal: ['tg', 'tm', 'tb', 'td', 'cte-rubbery', 'cte-glassy', 'fv'],
    density: ['vw', 'vm', 'density'],
    mechanical: ['modulus', 'modulus-g', 'modulus-nu', 'modulus-e', 'moisture'],
    electrical: ['refractive-index', 'epsilon'],
    descriptor: ['tpsa', 'logp'],
  };
  const out: Partial<Record<CategoryId, ResultItem[]>> = {};
  for (const [cat, props] of Object.entries(order) as [CategoryId, string[]][]) {
    const list: ResultItem[] = [];
    for (const p of props) {
      if (input.shown && !input.shown(cat, p)) continue;
      for (const c of per) list.push(...(c[cat]?.[p] ?? []));
      list.push(...(mix[cat]?.[p] ?? []));
    }
    out[cat] = list;
  }
  return out;
}
