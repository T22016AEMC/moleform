// 結果頁的名稱與狀態詞表（任務 P8-6，依 docs/improvements/naming-vocabulary-2026-12-04.md）。純資料與純函式，Node 即可測試；不計算任何化學量。
// 狀態只用七個詞；八類分組與反應區五段的順序、預設展開也在這裡定義，畫面只照著排。

/** 狀態詞表（全程只用這七個詞） */
export const STATUS_WORDS = ['換算值', '估算值', '文獻值', '使用者輸入', '預設值', '缺值', '不適用'] as const;
export type StatusWord = (typeof STATUS_WORDS)[number];

/** 每個狀態的意思（顯示在「來源與說明」第一行） */
export const STATUS_MEANING: Record<StatusWord, string> = {
  換算值: '由輸入直接換算（比例、體積比、鍵數等），沒有模型誤差',
  估算值: '由模型、基團加成或擬合式估算，有模型誤差',
  文獻值: '取自書、論文或資料表，未經計算',
  使用者輸入: '使用者填的數字',
  預設值: '類別預設或假設，非材料本身的值',
  缺值: '算不出；下方寫缺什麼、怎麼補',
  不適用: '這類成分不算這一項',
};

/** 程式內部各處的舊狀態字樣 → 詞表的狀態（引擎的 status、可信度分級、各卡片原本的寫法） */
const STATUS_MAP: Record<string, StatusWord> = {
  // 引擎的 status（D62）
  measured: '文獻值',
  literature: '文獻值',
  fitted: '估算值',
  predicted: '估算值',
  assumed: '預設值',
  missing: '缺值',
  user: '使用者輸入',
  // 可信度分級（core/result.ts）
  直接計算: '換算值',
  理論估算: '估算值',
  參考趨勢: '估算值',
  // 各卡片原本的寫法
  文獻: '文獻值',
  文獻對照: '文獻值',
  直接文獻值: '文獻值',
  表內Tg: '文獻值',
  類別預設: '預設值',
  資料不足: '缺值',
  未比較: '缺值',
};

/**
 * 狀態詞：已是詞表的詞就照用；舊字樣照 STATUS_MAP 對應；沒有值時為「缺值」，原因以「不適用」開頭時為「不適用」。
 * 對應不到的字樣（不應發生）在有值時當「估算值」、沒值時當「缺值」，不讓英文或舊字樣出現在畫面上。
 */
export function statusWord(raw: string | undefined, missing: boolean, reason?: string): StatusWord {
  const key = (raw ?? '').replace(/\s/g, '');
  if ((STATUS_WORDS as readonly string[]).includes(key)) return key as StatusWord;
  if (missing) return (reason ?? '').startsWith('不適用') || key === '不適用' ? '不適用' : '缺值';
  return STATUS_MAP[key] ?? '估算值';
}

// ---------- 八類 ----------

export type CategoryId = 'composition' | 'solvent' | 'thermal' | 'reaction' | 'density' | 'mechanical' | 'electrical' | 'descriptor';

export interface CategoryDef {
  id: CategoryId;
  title: string;
  /** 預設展開 */
  open: boolean;
  /** 類別標題旁的一句固定提醒（取代狀態欄的「參考趨勢」） */
  note?: string;
}

const TREND_NOTE = '本類的估算值為參考趨勢：適合比較或排序，不是定量保證';

/** 八類，依使用者 2026-11-19 決定的順序；預設展開：配方組成、熱性質、反應 */
export const CATEGORIES: readonly CategoryDef[] = [
  { id: 'composition', title: '配方組成', open: true },
  { id: 'solvent', title: '溶劑與溶解', open: false, note: TREND_NOTE },
  { id: 'thermal', title: '熱性質', open: true },
  { id: 'reaction', title: '反應', open: true, note: TREND_NOTE },
  { id: 'density', title: '密度與體積', open: false },
  { id: 'mechanical', title: '機械與吸濕', open: false },
  { id: 'electrical', title: '電性', open: false },
  { id: 'descriptor', title: '分子描述符', open: false },
];

/** 展開狀態（每台電腦各自記，不進配方檔）：沒記過的類別用預設 */
export function categoryOpenState(saved: unknown): Record<CategoryId, boolean> {
  const out = Object.fromEntries(CATEGORIES.map((c) => [c.id, c.open])) as Record<CategoryId, boolean>;
  if (saved && typeof saved === 'object' && !Array.isArray(saved)) {
    for (const c of CATEGORIES) {
      const v = (saved as Record<string, unknown>)[c.id];
      if (typeof v === 'boolean') out[c.id] = v;
    }
  }
  return out;
}

export const CATEGORY_OPEN_STORAGE_KEY = 'moleform.results.categoryOpen';

/** 標題旁的缺值提示 */
export const missingCountText = (n: number) => (n > 0 ? `${n} 項缺值` : '');

// ---------- 反應區 ----------

/** 反應區五段（順序固定） */
export const REACTION_SEGMENTS = ['反應判定', '配比', '凝膠與網路', '固化', '位點活性（Fukui 指數、pKa、位阻）'] as const;

export const GEL_NOT_COMPUTED = '此反應體系不計算凝膠點';
export const NO_REACTION_TEXT = '配方中沒有會發生的反應';

// 引擎回報「第 1 層不支援」時的原因開頭（engine/moleform_core/layer1.py 的訊息；只用來分類，不改訊息）
const SYSTEM_UNSUPPORTED_MARKERS = ['此體系的凝膠點與當量計算尚未支援', '目前只支援單一反應規則', '自反應或同類官能基', '同時含兩類反應官能基'];
const NO_PAIR_REASON = '配方中沒有反應配對';

/**
 * 凝膠與網路、配比、固化不能計算時的分類：
 * system＝反應體系本身不適用（鏈增長、自反應、多步反應、多條規則等）；none＝沒有反應配對；data＝缺資料（可以補）。
 * 只看引擎原因的固定開頭，不看成分名稱。
 */
export function unsupportedKind(reason: string): 'system' | 'none' | 'data' {
  if (reason.trim() === NO_PAIR_REASON) return 'none';
  if (SYSTEM_UNSUPPORTED_MARKERS.some((m) => reason.includes(m))) return 'system';
  return 'data';
}

// ---------- 白話化 ----------

/**
 * 名稱下方那一行的白話原因：去掉括號裡的式號、表號、決定編號、檔名、任務號、規則代號與「第 0／1 層」等內部字眼。
 * 完整原文仍放在「來源與說明」。只改顯示文字，不改內容判斷。
 */
export function plainText(text: string): string {
  const internal = /(式\s*[（(]?\d|Table\s*\d|表\s*\d|\bD\d{2}\b|\.csv|任務|規則\s+[\w.+-]+|第\s*[012]\s*層|Python|MODELS\.md|Yd,1\/2|Ym\b)/;
  let out = text;
  // 括號（全形與半形）內含內部字眼 → 整段括號移除
  for (let i = 0; i < 3; i++) out = out.replace(/[（(][^（）()]*[）)]/g, (m) => (internal.test(m) ? '' : m));
  out = out
    .replace(/第\s*1\s*層/g, '凝膠與網路計算')
    .replace(/第\s*0\s*層/g, '反應判定')
    .replace(/(書\s*)?Table\s*\d+(\.\d+)?[a-z]?/g, '書的表')
    .replace(/(書的?)?式\s*\(?\d+(\.\d+)?[a-z]?\)?/g, '書的公式')
    .replace(/\bD\d{2}\b/g, '')
    .replace(/[\w-]+\.csv/g, '資料表')
    .replace(/「配方工作台」\s*/g, '配方頁的')
    .replace(/本卡/g, '目前')
    .replace(/Solid 區/g, '固體區')
    .replace(/Liquid 區/g, '溶劑區')
    .replace(/\s{2,}/g, ' ')
    .replace(/[，、；]\s*([。；]|$)/g, '$1')
    .trim();
  return out;
}

// ---------- 結果列精簡（任務 P8-9，D77） ----------

/** 「一行方法名稱」的上限字數 */
export const METHOD_MAX_CHARS = 20;

/** 來源與說明的關鍵字 → 方法名稱（先比對到的優先；只改顯示） */
const METHOD_KEYS: readonly [RegExp, string][] = [
  [/δD 由(新方法)?折射率換算/, 'SP2008（δD 由折射率換算）'],
  [/Stefanis/, 'SP2008 基團貢獻'],
  [/Hoftyzer/, '書：HSP 基團貢獻'],
  [/Table 7\.8/, '書的聚合物表（文獻值）'],
  [/溶劑資料表|small_molecule_benchmark|Hansen 2007|Burdick/, '文獻值（溶劑資料表）'],
  [/相對 Tg 法|Simha–Boyer/, '相對 Tg 法'],
  [/k／Tg 表/, 'k／Tg 表'],
  [/新方法|本機計算描述值|RDKit 3D 描述值/, 'RDKit 3D 描述值＋文獻資料校準'],
  [/Fox 混合|Fox 式/, 'Fox 混合'],
  [/Yg|書的基團加成/, '書：基團加成'],
  [/熱膨脹|式 4\.(8|17|18|27)|CTE/, '書：熱膨脹估算'],
  [/Lichtenecker/, 'Lichtenecker 混合'],
  [/DiBenedetto|式 \(?6\.13/, '書：固化 Tg 式'],
  [/Joback/, 'Joback 基團貢獻'],
  [/經驗自由體積法|Vf ＝ 凡德瓦體積/, '經驗自由體積法'],
  [/Parachor|Sugden|Macleod/, 'Parachor 法'],
  [/Owens|Wendt|接觸角|Young/, '書：表面能與潤濕'],
  [/Andrade/, 'Andrade 式'],
  [/Mark–Houwink/, 'Mark–Houwink'],
  [/Crippen/, 'Crippen（RDKit）'],
  [/TPSA|Ertl/, 'TPSA（RDKit）'],
  [/堆積係數/, '堆積係數 k'],
  [/體積加成/, '體積加成'],
  [/極化|式 11\.8/, '書：莫耳極化'],
  [/Miller|Macosko|Flory|凝膠/, 'Miller–Macosko'],
  [/Hammett|pKa|Perrin/, 'Hammett 式（pKa）'],
];

/** 一行方法名稱（20 字以內）：明確給的優先；否則依來源與說明的關鍵字；再不然取來源第一段 */
export function methodShort(explicit: string | undefined, details: readonly string[], status: string): string {
  const cut = (s: string) => (s.length > METHOD_MAX_CHARS ? `${s.slice(0, METHOD_MAX_CHARS - 1)}…` : s);
  if (explicit && explicit.trim() !== '') return cut(explicit.trim());
  if (status === '換算值') return /反應規則|規則表/.test(details.join('；')) ? '反應規則表' : '由輸入換算';
  const text = details.join('；');
  for (const [re, name] of METHOD_KEYS) if (re.test(text)) return name;
  if (status === '使用者輸入') return '使用者輸入';
  const src = details.find((d) => d.startsWith('來源：') || d.startsWith('方法：'));
  if (!src) return '';
  return cut(src.replace(/^(來源|方法)：/, '').split(/[（(；，]/)[0].trim());
}

/** 「±預估誤差」：明確給的優先；否則從說明裡的「預估誤差 ±X 單位」取出（不含單位）。沒有時回傳 null */
/**
 * 任務 P8-10：數值的顯示位數不超過 ± 所能支撐的位數。± 取 2 位有效數字，數值四捨五入到同一個小數位；
 * ± 不是正的有限數或數值不是數字時回傳 null（照原樣顯示）。
 */
export function roundToUncertainty(value: number, pm: number): { value: string; pm: string } | null {
  if (!Number.isFinite(value) || !Number.isFinite(pm) || pm <= 0) return null;
  const decimals = Math.max(0, 1 - Math.floor(Math.log10(pm)));
  if (decimals > 12) return null;
  return { value: value.toFixed(decimals), pm: pm.toFixed(decimals) };
}

export function pmText(explicit: string | undefined, details: readonly string[]): string | null {
  if (explicit && explicit.trim() !== '') return explicit.trim();
  for (const d of details) {
    const m = /預估誤差 ±([0-9.]+(?:e-?[0-9]+)?)/.exec(d);
    if (m) return m[1];
  }
  return null;
}

/** 結果列在預設畫面的顯示方式：show＝顯示；na＝不適用（不顯示）；optional＝選用項目沒填（不顯示，區段末列出）；missing＝算不出（預設隱藏，可展開） */
export type RowVisibility = 'show' | 'na' | 'optional' | 'missing';

const OPTIONAL_HINT = /請輸入|沒有輸入|未輸入|需要輸入|由使用者輸入|未指定溫度|指定溫度/;

export function rowVisibility(word: StatusWord, missing: boolean, optional: boolean | undefined, reason: string | undefined): RowVisibility {
  if (word === '不適用') return 'na';
  if (!missing) return 'show';
  if (optional || OPTIONAL_HINT.test(reason ?? '')) return 'optional';
  return 'missing';
}
