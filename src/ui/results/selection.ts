// 「要算哪些」勾選（任務 P8-9 第 10a 點；PLAN 第 1b 列第 (8) 項）。純資料與純函式，Node 即可測試；不計算化學量。
// 依結果頁八類，每類若干單項；預設全勾。勾選內容存在分析設定（隨配方存檔），舊配方沒有這個欄位＝全勾（「較久」項目除外）。
// 相依項目自動計算但不顯示：勾選項需要的中間結果由 DEPENDS 帶入（計算），結果頁只顯示有勾的項目。
import { CATEGORIES, type CategoryId } from './vocabulary';

export interface SelectionItem {
  id: string;
  category: CategoryId;
  label: string;
  /** 單一結構預估超過 10 秒：標「較久」並預設不勾。目前引擎一律用 RDKit 描述值，沒有這類項目 */
  slow?: boolean;
}

export const SELECTION_ITEMS: readonly SelectionItem[] = [
  { id: 'composition.table', category: 'composition', label: '各相組成（質量、wt%、mol%、phr）與固含量' },
  { id: 'composition.volume', category: 'composition', label: '溶劑體積比例（vol%）' },
  { id: 'solvent.solubility', category: 'solvent', label: '溶解度參數與溶解性（RED、χ）' },
  { id: 'solvent.viscosity', category: 'solvent', label: '黏度' },
  { id: 'solvent.surface', category: 'solvent', label: '表面張力與潤濕' },
  { id: 'solvent.gradient', category: 'solvent', label: '表面張力梯度' },
  { id: 'solvent.coating', category: 'solvent', label: '塗佈預測（各種底材）' },
  { id: 'thermal.tg', category: 'thermal', label: '玻璃轉移溫度（成分、配方）' },
  { id: 'thermal.tmtb', category: 'thermal', label: '熔點、沸點' },
  { id: 'thermal.td', category: 'thermal', label: '分解溫度' },
  { id: 'thermal.cte', category: 'thermal', label: '線膨脹係數 CTE' },
  { id: 'thermal.fv', category: 'thermal', label: '自由體積' },
  { id: 'reaction.verdict', category: 'reaction', label: '反應判定' },
  { id: 'reaction.onset', category: 'reaction', label: '交聯起始溫度' },
  { id: 'reaction.stoich', category: 'reaction', label: '配比（理論配比、找最佳配比）' },
  { id: 'reaction.network', category: 'reaction', label: '凝膠與網路（凝膠點、交聯密度）' },
  { id: 'reaction.cure', category: 'reaction', label: '固化（固化前後 Tg、收縮）' },
  { id: 'reaction.pka', category: 'reaction', label: '位點活性（Fukui 指數、pKa、位阻）' },
  { id: 'density.vw', category: 'density', label: '凡得瓦體積' },
  { id: 'density.vm', category: 'density', label: '莫耳體積' },
  { id: 'density.density', category: 'density', label: '密度（成分、配方）' },
  { id: 'mechanical.modulus', category: 'mechanical', label: '模數（剪切、楊氏）與泊松比' },
  { id: 'mechanical.moisture', category: 'mechanical', label: '吸濕量' },
  { id: 'electrical.ri', category: 'electrical', label: '折射率' },
  { id: 'electrical.epsilon', category: 'electrical', label: '介電常數（成分、配方）' },
  { id: 'descriptor.tpsa', category: 'descriptor', label: '極性表面積（TPSA）' },
  { id: 'descriptor.logp', category: 'descriptor', label: '油水分配係數（logP）' },
];

/**
 * 相依關係：勾了左邊的項目時，右邊的中間結果也要算（不顯示）。
 * 引擎在計算左邊的項目時本來就會自己算右邊（例如固化後 Tg 的請求在引擎裡自行取得成分 Tg 與交聯密度），
 * 這份表用來決定畫面上哪些計算區塊要啟動，並列在報告。
 */
export const DEPENDS: Readonly<Record<string, readonly string[]>> = {
  'reaction.onset': ['reaction.verdict'],
  'reaction.stoich': ['reaction.verdict'],
  'reaction.network': ['reaction.verdict', 'reaction.stoich'],
  'reaction.cure': ['reaction.verdict', 'reaction.network', 'thermal.tg', 'density.density'],
  'reaction.pka': ['reaction.verdict'],
  'thermal.cte': ['thermal.tg', 'density.vw'],
  'thermal.fv': ['density.vw'],
  'density.density': ['density.vm'],
  'density.vm': ['density.vw'],
  'mechanical.modulus': ['density.density'],
  'electrical.epsilon': ['density.density'],
  'electrical.ri': ['density.density'],
  'solvent.solubility': ['density.density'],
  'solvent.surface': ['density.vm', 'density.density'],
  'solvent.gradient': ['density.density'],
  'solvent.viscosity': ['thermal.tg'],
  'solvent.coating': ['density.density'],
};

/** 存在設定裡的形式：沒勾的項目 id（新加入的項目自動算「有勾」）；undefined＝舊配方，全勾（較久項目除外） */
export type Deselected = readonly string[];

export const defaultDeselected = (): string[] => SELECTION_ITEMS.filter((i) => i.slow).map((i) => i.id);

/** 舊配方檔沒有這個欄位或格式不合 → 全勾（較久除外）；只保留認得的 id */
export function deselectedFromSaved(raw: unknown): string[] {
  if (!Array.isArray(raw)) return defaultDeselected();
  const known = new Set(SELECTION_ITEMS.map((i) => i.id));
  return raw.filter((x): x is string => typeof x === 'string' && known.has(x));
}

export const isSelected = (deselected: Deselected, id: string): boolean => !deselected.includes(id);

/** 有勾的項目加上它們的相依項目（要計算的全部） */
export function neededItems(deselected: Deselected): Set<string> {
  const out = new Set<string>();
  const stack = SELECTION_ITEMS.filter((i) => isSelected(deselected, i.id)).map((i) => i.id);
  while (stack.length) {
    const id = stack.pop() as string;
    if (out.has(id)) continue;
    out.add(id);
    for (const d of DEPENDS[id] ?? []) stack.push(d);
  }
  return out;
}

/** 某一類是否顯示（至少勾了一項） */
export const categoryShown = (deselected: Deselected, cat: CategoryId): boolean => SELECTION_ITEMS.some((i) => i.category === cat && isSelected(deselected, i.id));

/** 某一類需要計算（顯示或被相依） */
export const categoryNeeded = (deselected: Deselected, cat: CategoryId): boolean => {
  const need = neededItems(deselected);
  return SELECTION_ITEMS.some((i) => i.category === cat && need.has(i.id));
};

export const itemsOf = (cat: CategoryId): SelectionItem[] => SELECTION_ITEMS.filter((i) => i.category === cat);

export const allIds = (): string[] => SELECTION_ITEMS.map((i) => i.id);

/** 物性類（熱性質、密度、機械、電性、描述符）的列 → 勾選項目（propertyCatalog 的 prop 名稱） */
export const PROP_ITEM: Readonly<Record<string, string>> = {
  'thermal/tg': 'thermal.tg', 'thermal/tm': 'thermal.tmtb', 'thermal/tb': 'thermal.tmtb', 'thermal/td': 'thermal.td',
  'thermal/cte-rubbery': 'thermal.cte', 'thermal/cte-glassy': 'thermal.cte', 'thermal/fv': 'thermal.fv',
  'density/vw': 'density.vw', 'density/vm': 'density.vm', 'density/density': 'density.density',
  'mechanical/modulus': 'mechanical.modulus', 'mechanical/modulus-g': 'mechanical.modulus', 'mechanical/modulus-nu': 'mechanical.modulus',
  'mechanical/modulus-e': 'mechanical.modulus', 'mechanical/moisture': 'mechanical.moisture',
  'electrical/refractive-index': 'electrical.ri', 'electrical/epsilon': 'electrical.epsilon',
  'descriptor/tpsa': 'descriptor.tpsa', 'descriptor/logp': 'descriptor.logp',
};

/** 摘要卡每一格對應的勾選項目 */
export const SUMMARY_ITEM = { density: 'density.density', tg0: 'thermal.tg', tgInf: 'reaction.cure', eps: 'electrical.epsilon', gel: 'reaction.network', solubility: 'solvent.solubility' } as const;

/** 反應區五段 → 勾選項目（順序同 REACTION_SEGMENTS） */
export const REACTION_SEGMENT_ITEMS = ['reaction.verdict', 'reaction.stoich', 'reaction.network', 'reaction.cure', 'reaction.pka'] as const;

export const CATEGORY_TITLES: Readonly<Record<CategoryId, string>> = Object.fromEntries(CATEGORIES.map((c) => [c.id, c.title])) as Record<CategoryId, string>;

/** 類別列的三態（P8-28）：全勾＝all、全不勾＝none、其餘＝partial */
export type CategoryState = 'all' | 'partial' | 'none';

export function categoryState(deselected: Deselected, cat: CategoryId): { state: CategoryState; on: number; total: number } {
  const items = itemsOf(cat);
  const on = items.filter((i) => isSelected(deselected, i.id)).length;
  return { state: on === items.length ? 'all' : on === 0 ? 'none' : 'partial', on, total: items.length };
}

/** 勾類別列＝整組切換：目前不是全勾就整組勾起來，已全勾就整組取消；單項的存檔格式（deselected）不變 */
export function toggleCategory(deselected: Deselected, cat: CategoryId): string[] {
  const ids = itemsOf(cat).map((i) => i.id);
  const turnOn = categoryState(deselected, cat).state !== 'all';
  const next = new Set(deselected);
  for (const id of ids) {
    if (turnOn) next.delete(id);
    else next.add(id);
  }
  return SELECTION_ITEMS.map((i) => i.id).filter((id) => next.has(id));
}

/** 勾或取消單一項目 */
export function setItem(deselected: Deselected, id: string, on: boolean): string[] {
  const next = new Set(deselected);
  if (on) next.delete(id);
  else next.add(id);
  return SELECTION_ITEMS.map((i) => i.id).filter((x) => next.has(x));
}
