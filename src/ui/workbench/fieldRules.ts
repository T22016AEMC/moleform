// 使用者輸入欄位的範圍、預設值與「用在哪些結果」（任務 P8-9，卡片第 12–13 點）。純資料與純函式，Node 即可測試；不計算化學量。
// 畫面上每個欄位下方的灰字「用在：…」與紅字錯誤都由這份表產生；報告附整張表。
// custom＝範圍由 Claude Code 依物理意義自訂（卡片沒有指定），報告的表標「Claude Code 自訂」。

export type FieldKey =
  | 'conversion' | 'cureTemp' | 'cureTime' | 'dscOnset' | 'dscRate' | 'dscOnset2' | 'dscRate2' | 'scanRange' | 'scanPoints' | 'rh' | 'tdLevel' | 'solubility'
  | 'viscosityTemp' | 'andradeB' | 'andradeE' | 'andradeT' | 'andradeEta' | 'mhK' | 'mhA' | 'sfB' | 'concK' | 'concC' | 'surfaceTemp'
  | 'amount' | 'density' | 'packingK' | 'refTg' | 'refK' | 'mn' | 'pdi' | 'copolymerFractions' | 'target' | 'crystallizable' | 'componentKind'
  | 'coatFilmNm' | 'coatBake' | 'coatFilmN' | 'coatGamma' | 'coatWater' | 'coatDiiodo' | 'coatSolution' | 'coatSubN' | 'coatLayer';

export interface FieldRule {
  label: string;
  unit: string;
  /** 預設值；沒有預設時寫「留空＝不計算 …」 */
  defaultText: string;
  rangeText: string;
  usedIn: readonly string[];
  /** 數值範圍（含端點）；沒有時由專用檢查處理 */
  min?: number;
  max?: number;
  /** 不含端點（例如 0 < k < 1） */
  exclusive?: boolean;
  integer?: boolean;
  custom?: boolean;
  /** 分析設定的「常用」（直接顯示）或「進階」（預設收合） */
  tier?: 'common' | 'advanced';
  /** 這個欄位影響的「要算哪些」項目（第 10a 點）；至少一項有勾才顯示這個欄位。省略＝成分欄位，一律顯示 */
  items?: readonly string[];
}

export const FIELD_RULES: Record<FieldKey, FieldRule> = {
  conversion: { items: ['reaction.stoich', 'reaction.network', 'reaction.cure'], label: '反應完成度', unit: '%', defaultText: '100', rangeText: '0–100', min: 0, max: 100, tier: 'common', usedIn: ['凝膠與網路（成鍵數、殘留官能基、溶膠分率、交聯密度）', '找最佳配比', '固化'] },
  cureTemp: { items: ['reaction.cure'], label: '硬化溫度', unit: '°C', defaultText: '留空＝不算硬化後的反應程度、凝膠時間與烤完 Tg', rangeText: '20–350', min: 20, max: 350, tier: 'common', usedIn: ['硬化後反應程度', '凝膠時間', '烤完 Tg', '反應到 95 % 約需'] },
  // 任務 P8-45：單位改為秒（原本是分鐘）；從膜到達硬化溫度開始算，不含升溫時間
  cureTime: { items: ['reaction.verdict', 'reaction.onset', 'reaction.cure'], label: '硬化時間', unit: '秒', defaultText: '180', rangeText: '1–36000', min: 1, max: 36000, tier: 'common', usedIn: ['交聯起始溫度', '反應判定', '硬化後反應程度', '凝膠時間', '烤完 Tg', '反應到 95 % 約需'] },
  // 任務 P8-44 B5：實測 DSC 校正（選填，預設收合）；起始溫度空白＝不校正，升溫速率空白用 10
  dscOnset: { items: ['reaction.verdict', 'reaction.onset', 'reaction.cure'], label: 'DSC 起始溫度', unit: '°C', defaultText: '留空＝不校正（用資料表的起始溫度）', rangeText: '30–400', min: 30, max: 400, tier: 'advanced', usedIn: ['交聯起始溫度', '硬化後反應程度', '反應判定'] },
  dscRate: { items: ['reaction.verdict', 'reaction.onset', 'reaction.cure'], label: 'DSC 升溫速率', unit: '°C/min', defaultText: '10', rangeText: '0.5–50', min: 0.5, max: 50, tier: 'advanced', usedIn: ['交聯起始溫度', '硬化後反應程度', '反應判定'] },
  // 任務 P8-45：第二組（選填，兩格一起填）：由兩種升溫速率算出這個配方自己的活化能
  dscOnset2: { items: ['reaction.verdict', 'reaction.onset', 'reaction.cure'], label: '第二個 DSC 起始溫度', unit: '°C', defaultText: '留空＝活化能用資料表的值', rangeText: '30–400', min: 30, max: 400, tier: 'advanced', usedIn: ['活化能', '交聯起始溫度', '硬化後反應程度'] },
  dscRate2: { items: ['reaction.verdict', 'reaction.onset', 'reaction.cure'], label: '第二個升溫速率', unit: '°C/min', defaultText: '留空＝活化能用資料表的值', rangeText: '0.5–50，與第一個至少相差 2 倍', min: 0.5, max: 50, tier: 'advanced', usedIn: ['活化能', '交聯起始溫度', '硬化後反應程度'] },
  rh: { items: ['mechanical.moisture'], label: '使用環境濕度', unit: '', defaultText: '70 %', rangeText: '30、50、70、90、100 %（書的吸濕表有的濕度）', tier: 'common', usedIn: ['吸濕量'] },
  tdLevel: { items: ['thermal.td', 'reaction.cure'], label: '分解溫度定義', unit: '', defaultText: 'Td95（失重 5 %）', rangeText: 'Td99、Td98、Td95、Td90、Td50', tier: 'common', usedIn: ['分解溫度', '完全固化 Tg 與分解溫度比較'] },
  solubility: { items: ['solvent.solubility'], label: '溶解性的聚合物與溶劑', unit: '', defaultText: '第一個聚合物成分；配方的溶劑區', rangeText: '選單', tier: 'common', usedIn: ['溶解度參數（溶劑）', '溶解度參數距離 Ra', '相對距離 RED', 'χ', '溶解性判斷'] },
  scanRange: { items: ['reaction.stoich'], label: '找最佳配比的當量比範圍', unit: '', defaultText: '留空＝自動（包含目前配方的當量比）', rangeText: '0.1–10，起點小於終點', min: 0.1, max: 10, tier: 'advanced', usedIn: ['找最佳配比'] },
  scanPoints: { items: ['reaction.stoich'], label: '找最佳配比的點數', unit: '', defaultText: '留空＝自動', rangeText: '3–101 的整數', min: 3, max: 101, integer: true, tier: 'advanced', usedIn: ['找最佳配比'] },
  viscosityTemp: { items: ['solvent.viscosity'], label: '黏度的指定溫度', unit: '°C', defaultText: '留空＝不計算指定溫度的溶劑黏度', rangeText: '−50–300', min: -50, max: 300, custom: true, tier: 'advanced', usedIn: ['溶劑黏度（指定溫度）'] },
  andradeB: { items: ['solvent.viscosity'], label: 'Andrade 的 B', unit: 'mPa·s', defaultText: '留空＝不計算', rangeText: '大於 0、不超過 10⁴', min: 0, max: 1e4, exclusive: true, custom: true, tier: 'advanced', usedIn: ['溶劑黏度（指定溫度）'] },
  andradeE: { items: ['solvent.viscosity'], label: 'Andrade 的 Eη', unit: 'kJ/mol', defaultText: '留空＝不計算', rangeText: '1–100', min: 1, max: 100, custom: true, tier: 'advanced', usedIn: ['溶劑黏度（指定溫度）'] },
  andradeT: { items: ['solvent.viscosity'], label: 'Andrade 的溫度', unit: '°C', defaultText: '留空＝不計算', rangeText: '−50–300，兩個溫度不同', min: -50, max: 300, custom: true, tier: 'advanced', usedIn: ['溶劑黏度（指定溫度）'] },
  andradeEta: { items: ['solvent.viscosity'], label: 'Andrade 的黏度', unit: 'mPa·s', defaultText: '留空＝不計算', rangeText: '大於 0、不超過 10⁶', min: 0, max: 1e6, exclusive: true, custom: true, tier: 'advanced', usedIn: ['溶劑黏度（指定溫度）'] },
  mhK: { items: ['solvent.viscosity'], label: 'Mark–Houwink 的 K', unit: 'cm³/g', defaultText: '留空＝不計算', rangeText: '大於 0、不超過 10', min: 0, max: 10, exclusive: true, custom: true, tier: 'advanced', usedIn: ['本質黏度［η］'] },
  mhA: { items: ['solvent.viscosity'], label: 'Mark–Houwink 的 a', unit: '', defaultText: '留空＝不計算', rangeText: '0–2', min: 0, max: 2, custom: true, tier: 'advanced', usedIn: ['本質黏度［η］'] },
  sfB: { items: ['solvent.viscosity'], label: 'Stockmayer–Fixman 的 B', unit: '', defaultText: '留空＝不計算', rangeText: '0 以上、不超過 10⁶', min: 0, max: 1e6, custom: true, tier: 'advanced', usedIn: ['本質黏度［η］（含溶劑效應）'] },
  concK: { items: ['solvent.viscosity'], label: '濃溶液的 K', unit: '', defaultText: '留空＝不計算', rangeText: '大於 0', min: 0, max: Number.MAX_VALUE, exclusive: true, custom: true, tier: 'advanced', usedIn: ['濃溶液黏度'] },
  concC: { items: ['solvent.viscosity'], label: '濃溶液的濃度 c', unit: '', defaultText: '留空＝不計算', rangeText: '大於 0', min: 0, max: Number.MAX_VALUE, exclusive: true, custom: true, tier: 'advanced', usedIn: ['濃溶液黏度'] },
  surfaceTemp: { items: ['solvent.surface'], label: '表面張力的指定溫度', unit: '°C', defaultText: '留空＝25 °C', rangeText: '−50–300', min: -50, max: 300, custom: true, tier: 'advanced', usedIn: ['表面張力（聚合物、液體）'] },
  amount: { label: '用量', unit: '依該區單位', defaultText: '必填', rangeText: '大於 0', min: 0, max: Number.MAX_VALUE, exclusive: true, usedIn: ['配方組成', '混合密度、混合 Tg、混合介電常數', '溶解性（體積分率）', '反應與凝膠點'] },
  density: { label: '密度', unit: 'g/cm³', defaultText: '留空＝依結構（文獻值或新方法）', rangeText: '0.5–3.0', min: 0.5, max: 3.0, usedIn: ['密度、莫耳體積', '混合密度', '溶劑體積比例', '混合溶劑的體積分率', '固化收縮'] },
  packingK: { label: '堆積係數 k', unit: '', defaultText: '留空＝k 表或新方法', rangeText: '大於 0、小於 1', min: 0, max: 1, exclusive: true, custom: true, usedIn: ['密度、莫耳體積', '相對 Tg 法'] },
  refTg: { label: '參考材料 A 的 Tg', unit: '°C', defaultText: '留空＝k／Tg 表的值', rangeText: '−150–500', min: -150, max: 500, custom: true, usedIn: ['成分 Tg（相對 Tg 法）', '配方 Tg', '固化前後 Tg'] },
  refK: { label: '參考材料 A 的堆積係數 k', unit: '', defaultText: '留空＝k／Tg 表的值', rangeText: '大於 0、小於 1', min: 0, max: 1, exclusive: true, custom: true, usedIn: ['成分 Tg（相對 Tg 法）'] },
  mn: { label: 'Mn（或由 Mw、DP 換算的 Mn）', unit: 'g/mol', defaultText: '必填（Mw、Mn、DP 擇一）', rangeText: '不小於一個重複單元的分子量、不大於 10⁷', min: 0, max: 1e7, usedIn: ['配方組成（mol%）', 'Tg 的分子量修正', '凝膠點與網路', '黏度'] },
  pdi: { label: 'PDI（Mw ÷ Mn）', unit: '', defaultText: '2', rangeText: '1 以上（Mw ≥ Mn）', min: 1, max: Number.MAX_VALUE, usedIn: ['配方組成（mol%）', '凝膠點與網路'] },
  copolymerFractions: { label: '共聚物各單元比例', unit: '%', defaultText: '必填', rangeText: '合計 100 ± 0.1 %', usedIn: ['共聚物的密度、Tg、折射率、介電常數、溶解度參數', '配方組成（mol%）'] },
  crystallizable: { label: '可結晶', unit: '', defaultText: '自動（依書的結晶條件由結構判斷）', rangeText: '自動／是／否', usedIn: ['熔點 Tm'] },
  componentKind: { label: '成分類型', unit: '', defaultText: '自動（同一種反應性官能基 ≥ 2 個且分子量 ≥ 250 g/mol＝寡聚物）', rangeText: '自動／小分子／寡聚物', usedIn: ['成分 Tg', '配方 Tg', '固化前後 Tg', '熔點、沸點'] },
  // 任務 P11-1：塗佈預測
  coatFilmNm: { items: ['solvent.coating'], label: '膜厚', unit: 'nm', defaultText: '100', rangeText: '1–100000', min: 1, max: 100000, tier: 'common', usedIn: ['回縮與針孔'] },
  coatBake: { items: ['solvent.coating'], label: '軟烤溫度', unit: '°C', defaultText: '留空＝不比較軟烤溫度與 Tg', rangeText: '−50–500', min: -50, max: 500, tier: 'common', usedIn: ['回縮與針孔'] },
  coatFilmN: { items: ['solvent.coating'], label: '乾膜折射率', unit: '', defaultText: '留空＝由成分計算', rangeText: '1–3', min: 1, max: 3, tier: 'advanced', usedIn: ['回縮與針孔'] },
  coatGamma: { items: ['solvent.coating'], label: '溶液表面張力', unit: 'mN/m', defaultText: '留空＝由成分計算', rangeText: '5–100', min: 5, max: 100, tier: 'advanced', usedIn: ['溶液鋪展'] },
  coatWater: { items: ['solvent.coating'], label: '水接觸角', unit: '°', defaultText: '留空＝用內建值', rangeText: '0–180', min: 0, max: 180, tier: 'advanced', usedIn: ['底材表面能', '溶液鋪展', '回縮與針孔', '附著功'] },
  coatDiiodo: { items: ['solvent.coating'], label: '二碘甲烷接觸角', unit: '°', defaultText: '留空＝用內建值', rangeText: '0–180', min: 0, max: 180, tier: 'advanced', usedIn: ['底材表面能', '溶液鋪展', '回縮與針孔', '附著功'] },
  coatSolution: { items: ['solvent.coating'], label: '配方接觸角', unit: '°', defaultText: '留空＝用理論值', rangeText: '0–180', min: 0, max: 180, tier: 'advanced', usedIn: ['溶液鋪展'] },
  coatSubN: { items: ['solvent.coating'], label: '底材折射率', unit: '', defaultText: '留空＝用內建值', rangeText: '1–5', min: 1, max: 5, tier: 'advanced', usedIn: ['回縮與針孔'] },
  coatLayer: { items: ['solvent.coating'], label: '底材表層厚度', unit: 'nm', defaultText: '留空＝用內建值', rangeText: '0–100000', min: 0, max: 100000, tier: 'advanced', usedIn: ['回縮與針孔'] },
  target: { label: '目標 Solid Content', unit: '%', defaultText: '留空＝溶劑用量手動輸入', rangeText: '大於 0、小於 100', min: 0, max: 100, exclusive: true, usedIn: ['溶劑區用量', '配方組成'] },
};

export const usedInText = (key: FieldKey): string => `用在：${FIELD_RULES[key].usedIn.join('、')}`;

const num = (text: string): number => (text.trim() === '' ? Number.NaN : Number(text.trim().replace(/，/g, ',').replace(/,/g, '')));

/** 依表檢查一個數字欄位；空白回 null（空白的意思寫在 defaultText），不合法回錯誤原因 */
export function checkField(key: FieldKey, text: string | undefined): string | null {
  const r = FIELD_RULES[key];
  if (text === undefined || text.trim() === '') return null;
  const v = num(text);
  if (!Number.isFinite(v)) return `${r.label}必須是數字`;
  if (r.integer && !Number.isInteger(v)) return `${r.label}必須是整數（${r.rangeText}）`;
  if (r.min !== undefined && r.max !== undefined) {
    const bad = r.exclusive ? !(v > r.min && v < r.max) : !(v >= r.min && v <= r.max);
    if (bad) return `${r.label}超出範圍：${r.rangeText}${r.unit && !r.unit.startsWith('依') ? ` ${r.unit}` : ''}`;
  }
  return null;
}

/** 當量比範圍：兩端各自 0.1–10，且起點小於終點 */
export function checkScanRange(minText: string, maxText: string): string | null {
  const a = checkField('scanRange', minText);
  if (a) return a;
  const b = checkField('scanRange', maxText);
  if (b) return b;
  if (minText.trim() !== '' && maxText.trim() !== '' && !(num(minText) < num(maxText))) return '當量比範圍：起點必須小於終點';
  return null;
}

/** Mn：不小於一個重複單元的分子量、不大於 10⁷ */
export function checkMn(mn: number | null, unitMass: number | null): string | null {
  if (mn === null || !Number.isFinite(mn)) return null;
  if (unitMass !== null && mn < unitMass) return `Mn（${Math.round(mn)} g/mol）小於一個重複單元的分子量（${Number(unitMass.toFixed(2))} g/mol）`;
  if (mn > 1e7) return 'Mn 不得大於 10⁷ g/mol';
  return null;
}

/** 共聚物各單元比例合計 100 ± 0.1 % */
export function checkFractions(fractions: readonly number[]): string | null {
  if (fractions.length < 2) return null;
  if (fractions.some((f) => !Number.isFinite(f) || f <= 0)) return '共聚物各單元比例必須是大於 0 的數字';
  const sum = fractions.reduce((s, f) => s + f, 0);
  return Math.abs(sum - 100) <= 0.1 ? null : `共聚物各單元比例合計 ${Number(sum.toFixed(3))}%，必須是 100 ± 0.1 %`;
}

export interface FieldError {
  key: FieldKey;
  /** 畫面上的欄位位置（成分名稱等），用在「分析」停用的說明 */
  where: string;
  message: string;
}

/** 欄位是否顯示：它「用在」的項目至少一項有勾（第 14 點）；沒有 items 的欄位一律顯示 */
export function fieldShown(key: FieldKey, deselected: readonly string[]): boolean {
  const items = FIELD_RULES[key].items;
  return !items || items.some((id) => !deselected.includes(id));
}
