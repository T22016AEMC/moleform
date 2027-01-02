// 「黏度」與「表面與潤濕」卡片的引擎請求（任務 P8-2）：介面狀態（配方、使用者輸入的欄位）→ 請求本文。
// 只搬運資料，不計算任何物性；黏度、Parachor、Owens–Wendt 都在 Python 引擎端算（D62）。
import type { Component, Formulation } from '../../core/formulation/types';
import { isValidDensity } from '../../core/formulation/types';
import { copolymerVolumeFields, isPolymerSmiles, userDensityFields, type EngineRequest } from './propertyRequests';
import type { PlannedRequest } from './solventRequests';
import { substrateOf, type CoatingSettings } from '../workbench/coatingSettings';

import type { AndradeInputs, PolymerSolutionInputs } from '../../core/formulation/types';

/** 一種溶劑的 Andrade 參數（式 16.15a）輸入方式（任務 P8-16 起存在成分上） */
export type AndradeFields = AndradeInputs;

export const emptyAndrade: AndradeFields = { mode: 'none', b: '', e: '', t1: '', v1: '', t2: '', v2: '' };

/** 聚合物溶液的選填材料數值（任務 P8-16 起存在成分上）；濃度 c 不再讓使用者填，由配方用量算 */
export type PolymerViscosityFields = PolymerSolutionInputs;

export const emptyPolymerFields: PolymerViscosityFields = { mhK: '', mhA: '', mhSource: '', mhSolvent: '', mhTemperature: '', b: '', concK: '' };

/** 溶液物性一律以 25 °C 計算（任務 P8-16；硬化相關的計算照舊用硬化溫度） */
export const SOLUTION_TEMPERATURE_C = 25;

/** 文字 → 數字；空白或不是有限數字回傳 null */
export function parseNumber(text: string): number | null {
  const t = text.trim();
  if (t === '') return null;
  const v = Number(t);
  return Number.isFinite(v) ? v : null;
}

/** 聚合物的分子量：Mw（使用者輸入）優先，其次 Mn（換算結果）；回傳值與依據 */
export function polymerMolarMass(c: Component, mnById: Record<string, number | undefined>): { value: number; basis: 'Mw' | 'Mn' } | null {
  const mw = c.polymer?.mwInput;
  if (typeof mw === 'number' && Number.isFinite(mw) && mw > 0) return { value: mw, basis: 'Mw' };
  const mn = mnById[c.id];
  if (typeof mn === 'number' && Number.isFinite(mn) && mn > 0) return { value: mn, basis: 'Mn' };
  return null;
}

/** 可選為「聚合物」的成分：Solid 區含連接點（*）的重複單元 */
export function surfacePolymers(formulation: Formulation): Component[] {
  return formulation.solid.components.filter((c) => isPolymerSmiles(c.canonicalSmiles));
}

/** 有結構的 Liquid 成分（黏度與表面張力的溶劑） */
export function liquidComponents(formulation: Formulation): Component[] {
  return formulation.liquid.components.filter((c) => c.canonicalSmiles.trim() !== '');
}

function andradeBody(f: AndradeFields): Record<string, unknown> | null {
  if (f.mode === 'be') {
    const b = parseNumber(f.b);
    const e = parseNumber(f.e);
    return b !== null && b > 0 && e !== null ? { B: b, energyKjMol: e } : null;
  }
  if (f.mode === 'points') {
    const t1 = parseNumber(f.t1);
    const v1 = parseNumber(f.v1);
    const t2 = parseNumber(f.t2);
    const v2 = parseNumber(f.v2);
    if (t1 === null || t2 === null || v1 === null || v2 === null || v1 <= 0 || v2 <= 0 || t1 === t2) return null;
    return { points: [{ temperatureC: t1, viscosityMPas: v1 }, { temperatureC: t2, viscosityMPas: v2 }] };
  }
  return null;
}

export interface ViscosityInputs {
  polymerId: string | null;
  mnById: Record<string, number | undefined>;
  /** 配方的溶液濃度 c（g/cm³，聚合物質量 ÷ 溶液體積；換算值）；算不出為 null */
  concentration: number | null;
  /** 任務 P8-25：Liquid 各成分的質量（g），混合溶劑黏度要換算莫耳分率；算不出（缺用量）時為 null */
  liquidMasses?: Readonly<Record<string, number | null>> | null;
  /**
   * 任務 P8-36：溶液黏度（25 °C）要的成分質量（g）與密度（g/cm³）；有給才送全部固體成分（solids）並在溶劑附名稱與密度。
   * masses 為 null（配方沒有完整的質量）或某成分缺值時，引擎會回缺值並寫明哪個成分缺用量或密度。
   */
  solution?: { masses: Readonly<Record<string, number | null | undefined>> | null; densities: Readonly<Record<string, number | null | undefined>> | null };
}

const nameOf = (c: Pick<Component, 'name'>): string => (c.name.trim() === '' ? '（未命名）' : c.name);

/** 溶液黏度請求的一個固體成分（任務 P8-36）：結構、單元、分子量、質量、密度；聚合物的 Mark–Houwink K、a 有填才送 */
export function solidBody(c: Component, inputs: ViscosityInputs): Record<string, unknown> {
  const sol = inputs.solution;
  const polymer = isPolymerSmiles(c.canonicalSmiles);
  const mass = polymer ? polymerMolarMass(c, inputs.mnById) : null;
  const f = c.solutionViscosity ?? emptyPolymerFields;
  const k = parseNumber(f.mhK);
  const a = parseNumber(f.mhA);
  const m = sol?.masses?.[c.id];
  const d = sol?.densities?.[c.id];
  return {
    label: nameOf(c),
    smiles: c.canonicalSmiles,
    ...(polymer && (c.polymer?.units?.length ?? 0) > 1 ? { units: c.polymer!.units, ...(c.polymer!.fractionBasis ? { fractionBasis: c.polymer!.fractionBasis } : {}) } : {}),
    ...(polymer ? copolymerVolumeFields(c) : {}),
    ...(mass ? { molarMass: mass.value } : {}),
    massG: typeof m === 'number' && Number.isFinite(m) ? m : null,
    density: typeof d === 'number' && Number.isFinite(d) ? d : null,
    ...(polymer && isValidDensity(c.density) ? { userDensity: c.density } : {}),
    ...(polymer && k !== null && k > 0 && a !== null && a > 0 ? { markHouwink: { K: k, a } } : {}),
    // 任務 P8-41：Solid 區的小分子填了 Andrade 參數時，算成液體混合物的一員（單體放 Solid 區或 Liquid 區結果相同）
    ...(!polymer ? (() => { const ad = andradeBody(c.andrade ?? emptyAndrade); return ad ? { andrade: ad } : {}; })() : {}),
  };
}

/**
 * 黏度（POST /viscosity，任務 P8-16）：溶劑區的每種溶劑（各自的 Andrade 參數，成分設定的進階區）＋一個聚合物的溶液黏度；
 * 溫度一律 25 °C；每種溶劑附質量 massG（任務 P8-25，混合黏度的莫耳分率）；Mark–Houwink K、a、B、濃溶液 K 取自該聚合物成分的進階區（選填）；濃度由配方算。
 */
export function viscosityRequest(formulation: Formulation, inputs: ViscosityInputs): PlannedRequest {
  const liquids = liquidComponents(formulation);
  const polymer = surfacePolymers(formulation).find((c) => c.id === inputs.polymerId) ?? null;
  if (liquids.length === 0 && polymer === null) return { request: null, reason: 'Liquid 區沒有溶劑，Solid 區也沒有聚合物成分' };
  const body: Record<string, unknown> = { temperatureC: SOLUTION_TEMPERATURE_C };
  if (liquids.length > 0) {
    body.solvents = liquids.map((c) => {
      const a = andradeBody(c.andrade ?? emptyAndrade);
      const m = inputs.liquidMasses?.[c.id];
      const d = inputs.solution?.densities?.[c.id];
      return {
        smiles: c.canonicalSmiles,
        ...(a ? { andrade: a } : {}),
        ...(typeof m === 'number' && Number.isFinite(m) ? { massG: m } : {}),
        // 任務 P8-36：溶液黏度的溶劑成分（名稱、密度；使用者填的密度也送，溶解性提醒的混合 HSP 與結果頁溶解性同一組）
        ...(inputs.solution ? { name: nameOf(c), density: typeof d === 'number' && Number.isFinite(d) ? d : null, ...userDensityFields(c) } : {}),
      };
    });
  }
  if (inputs.solution && liquids.length > 0) body.solids = formulation.solid.components.map((c) => solidBody(c, inputs));
  if (polymer !== null) {
    const f = polymer.solutionViscosity ?? emptyPolymerFields;
    const mass = polymerMolarMass(polymer, inputs.mnById);
    const k = parseNumber(f.mhK);
    const a = parseNumber(f.mhA);
    const bTerm = parseNumber(f.b);
    const ck = parseNumber(f.concK);
    const cc = inputs.concentration;
    const mhTemp = parseNumber(f.mhTemperature);
    body.polymer = {
      smiles: polymer.canonicalSmiles,
      // 任務 P8-10：共聚物送各單元（KΘ 依單元加成）
      ...((polymer.polymer?.units?.length ?? 0) > 1 ? { units: polymer.polymer!.units, ...(polymer.polymer!.fractionBasis ? { fractionBasis: polymer.polymer!.fractionBasis } : {}) } : {}),
      ...(mass ? { molarMass: mass.value } : {}),
      ...(k !== null && a !== null
        ? { markHouwink: { K: k, a, source: f.mhSource, ...(mhTemp !== null ? { temperatureC: mhTemp } : {}), ...(f.mhSolvent.trim() !== '' ? { solvent: f.mhSolvent } : {}) } }
        : {}),
      ...(bTerm !== null ? { B: bTerm } : {}),
      ...(ck !== null ? { concentrated: { K: ck, ...(cc !== null ? { concentration: cc } : {}) } } : {}),
    };
  }
  return { request: { path: '/viscosity', body }, reason: null };
}

/**
 * 溶液濃度 c（任務 P8-16）：聚合物質量 ÷ 溶液體積（全部成分的質量 ÷ 密度相加，理想混合）；單位 g/cm³。
 * 任一成分缺質量或密度 → null（不猜）。masses 可以是 g 或同一基準的比例（c 只看比值）。
 */
export function solutionConcentration(polymerId: string, masses: Readonly<Record<string, number | null | undefined>>, densities: Readonly<Record<string, number | null | undefined>>): number | null {
  const ids = Object.keys(masses);
  const mp = masses[polymerId];
  if (typeof mp !== 'number' || !Number.isFinite(mp) || mp <= 0 || ids.length === 0) return null;
  let volume = 0;
  for (const id of ids) {
    const m = masses[id];
    const d = densities[id];
    if (typeof m !== 'number' || !Number.isFinite(m) || m < 0) return null;
    if (m === 0) continue;
    if (typeof d !== 'number' || !Number.isFinite(d) || d <= 0) return null;
    volume += m / d;
  }
  return volume > 0 ? mp / volume : null;
}

/**
 * 表面張力梯度（POST /surface-gradient，任務 P8-41）：配方的全部成分（Solid 區與 Liquid 區），每個成分附結構、區別、質量與密度；
 * 聚合物（含連接點）附單元，引擎取固體表面能 γSV。質量或密度缺值時送 null，引擎回缺值並寫明哪個成分缺。
 */
export function surfaceGradientRequest(
  formulation: Formulation,
  masses: Readonly<Record<string, number | null | undefined>> | null,
  densities: Readonly<Record<string, number | null | undefined>> | null,
): EngineRequest | null {
  const list = [
    ...formulation.solid.components.map((c) => ({ c, zone: 'solid' as const })),
    ...formulation.liquid.components.map((c) => ({ c, zone: 'liquid' as const })),
  ];
  if (list.length === 0) return null;
  if (formulation.liquid.components.length === 0) return null; // 任務 P8-53：沒有 Liquid 成分（溶劑）時不送請求，也不列這兩列
  const finite = (v: number | null | undefined): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
  return {
    path: '/surface-gradient',
    body: {
      components: list.map(({ c, zone }) => {
        const polymer = isPolymerSmiles(c.canonicalSmiles);
        return {
          name: nameOf(c),
          smiles: c.canonicalSmiles,
          zone,
          massG: finite(masses?.[c.id]),
          density: finite(densities?.[c.id]),
          ...(polymer ? {} : userDensityFields(c)),
          ...(polymer && (c.polymer?.units?.length ?? 0) > 1 ? { units: c.polymer!.units, ...(c.polymer!.fractionBasis ? { fractionBasis: c.polymer!.fractionBasis } : {}) } : {}),
        };
      }),
    },
  };
}

/** 液體的選擇：配方的 Liquid 成分，或書 Table 8.6 的液體（surface_energy.csv 的 id） */
export type LiquidChoice = { kind: 'component'; id: string } | { kind: 'table'; materialId: string; smiles: string };

/** 任務 P11-3：小分子的表面張力，用和混合計算相同的端點（POST /surface-gradient）單獨問一個成分；用量不影響單一成分的值 */
export function liquidSurfaceRequest(c: Component, density: number | null | undefined): EngineRequest | null {
  if (c.canonicalSmiles.trim() === '') return null;
  return { path: '/surface-gradient', body: { components: [{ name: nameOf(c), smiles: c.canonicalSmiles, zone: 'liquid', massG: 1, density: typeof density === 'number' && Number.isFinite(density) ? density : null, ...userDensityFields(c) }] } };
}

/** 聚合物的表面張力（POST /surface-tension）：一個結構一份請求。任務 P8-52：共聚物附全部單元（引擎的聚合物 γ 依單元合併） */
export function surfaceTensionRequest(smiles: string, polymer?: Pick<Component, 'polymer'> | null): EngineRequest | null {
  if (smiles.trim() === '') return null;
  const p = polymer?.polymer;
  const multi = isPolymerSmiles(smiles) && (p?.units?.length ?? 0) > 1;
  return { path: '/surface-tension', body: { smiles, temperatureC: SOLUTION_TEMPERATURE_C, ...(multi ? { units: p!.units, ...(p!.fractionBasis ? { fractionBasis: p!.fractionBasis } : {}) } : {}) } };
}

/** 任務 P11-4：送出液體的密度時，液體表面張力和成分明細用同一個值（25 °C）。潤濕（POST /wetting）：聚合物（固體）與液體；物質用 SMILES 或 surface_energy.csv 的 id，由引擎對應書的表 */
export function wettingRequest(polymer: Component | null, liquid: Component | null, table: { materialId: string } | null, density?: number | null): PlannedRequest {
  if (polymer === null) return { request: null, reason: surfaceReason(false) };
  if (liquid === null && table === null) return { request: null, reason: '請選一種液體' };
  return {
    request: {
      path: '/wetting',
      body: {
        solid: {
          smiles: polymer.canonicalSmiles,
          ...((polymer.polymer?.units?.length ?? 0) > 1 ? { units: polymer.polymer!.units, ...(polymer.polymer!.fractionBasis ? { fractionBasis: polymer.polymer!.fractionBasis } : {}) } : {}),
        },
        liquid: table !== null ? { materialId: table.materialId } : { smiles: (liquid as Component).canonicalSmiles, ...(typeof density === 'number' && Number.isFinite(density) ? { density, ...userDensityFields(liquid as Component) } : {}) } },
    },
    reason: null,
  };
}

export function surfaceReason(hasPolymer: boolean): string {
  return hasPolymer ? '請選一個聚合物成分' : 'Solid 區沒有聚合物成分（需要含連接點 * 的重複單元）';
}

/**
 * 塗佈預測（POST /coating，任務 P11-1）：配方的全部成分、勾選的底材與選填的實測值。沒勾底材或沒有成分時不送。
 * 標成「會揮發或分解」的成分不留在乾膜裡。密度不論使用者輸入或計算值，都是成分密度那一條路徑的採用值。
 */
export function coatingRequest(
  formulation: Formulation,
  masses: Readonly<Record<string, number | null | undefined>> | null,
  densities: Readonly<Record<string, number | null | undefined>> | null,
  coating: CoatingSettings,
  filmTgC: number | null,
  filmTgUpperOnly = false,
): EngineRequest | null {
  const list = [
    ...formulation.solid.components.map((c) => ({ c, zone: 'solid' as const })),
    ...formulation.liquid.components.map((c) => ({ c, zone: 'liquid' as const })),
  ];
  if (list.length === 0 || coating.substrates.length === 0) return null;
  const finite = (v: number | null | undefined): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
  const opt = (key: string, text: string | undefined): Record<string, number> => {
    const v = parseNumber(text ?? '');
    return v === null ? {} : { [key]: v };
  };
  return {
    path: '/coating',
    body: {
      components: list.map(({ c, zone }) => {
        const polymer = isPolymerSmiles(c.canonicalSmiles);
        return {
          name: nameOf(c),
          smiles: c.canonicalSmiles,
          zone,
          massG: finite(masses?.[c.id]),
          density: finite(densities?.[c.id]),
          ...(polymer ? {} : userDensityFields(c)),
          ...(c.volatileFlag ? { volatile: true } : {}),
          ...(polymer && (c.polymer?.units?.length ?? 0) > 1 ? { units: c.polymer!.units, ...(c.polymer!.fractionBasis ? { fractionBasis: c.polymer!.fractionBasis } : {}) } : {}),
        };
      }),
      substrates: coating.substrates.map((id) => {
        const f = coating.inputs[id];
        const s = substrateOf(id);
        return {
          id,
          ...opt('waterDeg', f?.water),
          ...opt('diiodoDeg', f?.diiodo),
          ...opt('solutionDeg', f?.solution),
          ...(s?.metal ? {} : opt('refractiveIndex', f?.n)),
          ...(s?.layerLabel ? opt('layerNm', f?.layer) : {}),
        };
      }),
      ...opt('filmNm', coating.filmNmText),
      ...opt('bakeC', coating.bakeText),
      ...opt('filmRefractiveIndex', coating.filmNText),
      ...opt('solutionGamma', coating.solutionGammaText),
      ...(filmTgC !== null ? { filmTgC, ...(filmTgUpperOnly ? { filmTgUpperOnly: true } : {}) } : {}),
    },
  };
}
