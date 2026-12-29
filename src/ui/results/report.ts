// 匯出報告（任務 P9-1）：把這次分析的快照與結果頁已發布的列整理成報告資料（純函式，Node 即可測試）。
// 一定用結果頁同一組函式（withCuredDensity、formulaModel、labelTdBeforeCure、detailTables、cellText、methodOf），
// 所以報告上的數字文字和畫面逐字相同，不另外取位數。PDF 與 CSV 都從這份資料產生。
import { methodOf } from '../../core/methods/catalog';
import { UNIFIED_NOTE } from '../../core/result';
import type { Component, Formulation, FormulationOutcome } from '../../core/formulation/types';
import { UNIT_SUFFIX } from '../formulation/model';
import { rhText } from '../workbench/AnalysisSettingsPanel';
import { tdLevelText } from '../engine/propertyRequests';
import type { AnalysisSettings } from './analysis';
import { cellParts, cellText } from './explain';
import { DETAIL_GROUPS, detailTables, formulaModel, withCuredDensity, type DetailEntry, type FormulaEntry } from './layout';
import type { ResultItem } from './ResultList';
import { labelTdBeforeCure } from './ResultsLayout';

export const REPORT_TITLE = 'MoleForm 配方報告';
export const UNNAMED_FORMULATION = '未命名配方';
/** 成分明細表每張表最多幾個成分欄 */
export const DETAIL_COLS_PER_TABLE = 5;
export const NAME_MAX_CHARS = 60;

// ---------- 檔名 ----------

/** 配方名稱 → 檔名的一段：`\ / : * ? " < > |` 與控制字元換成 `_`，去掉結尾的點與空白，最多 60 字；沒有名稱用「未命名配方」 */
export function sanitizeNamePart(name: string): string {
  // eslint-disable-next-line no-control-regex
  const replaced = name.replace(/[\\/:*?"<>|\u0000-\u001f\u007f]/g, '_');
  const trimEnd = (s: string) => s.replace(/[.\s]+$/u, '');
  const cut = trimEnd([...trimEnd(replaced.trimStart())].slice(0, NAME_MAX_CHARS).join(''));
  return cut === '' ? UNNAMED_FORMULATION : cut;
}

const pad2 = (n: number) => String(n).padStart(2, '0');

/** `MoleForm_配方名稱_YYYYMMDD-HHmm`（不含副檔名；時間用本機時間） */
export function reportFileBase(name: string, now: Date): string {
  const stamp = `${now.getFullYear()}${pad2(now.getMonth() + 1)}${pad2(now.getDate())}-${pad2(now.getHours())}${pad2(now.getMinutes())}`;
  return `MoleForm_${sanitizeNamePart(name)}_${stamp}`;
}

/** 分析時間：年月日時分 */
export function dateTimeText(iso: string): string {
  const d = new Date(iso);
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日 ${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}

// ---------- 報告資料 ----------

/** 一格：畫面文字與 CSV 要的各欄 */
export interface ReportCell {
  /** 畫面上的文字（cellText） */
  text: string;
  /** 色點的詞（文獻值、估算值、換算值、預設值、使用者輸入；缺值、不適用） */
  status: string;
  value: string;
  pm: string;
  unit: string;
  /** 方法名稱（方法目錄）；沒有為空字串 */
  method: string;
}

export interface ReportPropertyRow extends ReportCell {
  label: string;
  /** 數值下方的小字（subText） */
  subText?: string;
}

export interface ReportComponent {
  name: string;
  smiles: string;
  /** 畫結構圖用的來源（Molfile 或 SMILES） */
  drawSource: string;
  polymer: boolean;
  /** 共聚物的各單元與比例；不是共聚物為 null */
  units: { smiles: string; ratioText: string }[] | null;
  amountText: string;
  wtText: string;
  /** 使用者填的分子量（「Mw 60000 g/mol」）；沒填為空字串 */
  mwText: string;
}

export interface ReportDetailTable {
  title?: string;
  cols: { id: string; label: string }[];
  rows: { label: string; cells: ReportCell[] }[];
}

export interface ReportData {
  title: string;
  formulationName: string;
  analyzedAt: string;
  version: string;
  note: string;
  composition: { id: 'solid' | 'liquid'; title: string; components: ReportComponent[] }[];
  conditions: { label: string; value: string }[];
  properties: { id: string; title: string; rows: ReportPropertyRow[] }[];
  /** 「目前算不出：甲、乙」；沒有就是空字串 */
  missingLine: string;
  details: { id: string; title: string; tables: ReportDetailTable[] }[];
}

export interface ReportInput {
  formulation: Formulation;
  outcome: FormulationOutcome;
  settings: Pick<AnalysisSettings, 'cureTempText' | 'cureTimeSecText' | 'conversionText' | 'rh' | 'tdLevel'>;
  /** 分析時間（ISO） */
  at: string;
  version: string;
  /** 結果頁已發布的列（ResultsTap 交出的那一批） */
  formula: readonly FormulaEntry[];
  detail: readonly DetailEntry[];
}

const STATUS_NONE = '';

function cellOf(item: ResultItem | undefined): ReportCell {
  if (!item) return { text: '—', status: '不適用', value: '', pm: '', unit: '', method: '' };
  const t = cellText(item);
  const p = cellParts(item);
  return { text: t.text, status: t.word, value: p.value, pm: p.pm, unit: p.unit, method: methodOf(item.methodId)?.name ?? STATUS_NONE };
}

function numberText(n: number): string {
  return String(Number(n.toPrecision(6)));
}

function amountOf(c: Component, area: 'solid' | 'liquid', formulation: Formulation, outcome: FormulationOutcome): string {
  const derived = area === 'liquid' ? outcome.liquidFromTarget : null;
  if (derived && derived.amounts[c.id] !== undefined) {
    const unit = derived.unit === 'g' ? 'g' : derived.unit === 'parts' ? '重量份' : derived.unit;
    return `${numberText(derived.amounts[c.id])} ${unit}`;
  }
  const unit = area === 'solid' ? formulation.solid.unit : formulation.liquid.unit;
  return Number.isFinite(c.amount) ? `${numberText(c.amount)} ${UNIT_SUFFIX[unit] === '份' ? '重量份' : (UNIT_SUFFIX[unit] ?? unit)}` : '';
}

function molecularWeightText(c: Component): string {
  const p = c.polymer;
  if (!p) return '';
  if (p.mwInput !== undefined) return `Mw ${numberText(p.mwInput)} g/mol`;
  if (p.mnInput !== undefined) return `Mn ${numberText(p.mnInput)} g/mol`;
  if (p.dpInput !== undefined) return `DP ${numberText(p.dpInput)}`;
  return '';
}

function componentRow(c: Component, area: 'solid' | 'liquid', input: ReportInput): ReportComponent {
  const wt = input.detail.find((e) => e.group === 'other' && e.row === 'wt%（同一區內）' && e.col === c.id);
  const units = c.polymer?.units && c.polymer.units.length >= 2 ? c.polymer.units : null;
  const basis = (c.polymer?.fractionBasis ?? 'mol') === 'mol' ? 'mol%' : 'wt%';
  return {
    name: c.name.trim() === '' ? '（未命名）' : c.name,
    smiles: c.canonicalSmiles,
    drawSource: !c.canonicalSmiles.includes('*') && c.molfile && c.molfile.trim() !== '' ? c.molfile : c.canonicalSmiles,
    polymer: c.canonicalSmiles.includes('*'),
    units: units ? units.map((u) => ({ smiles: u.smiles, ratioText: `${numberText(u.fraction)} ${basis}` })) : null,
    amountText: amountOf(c, area, input.formulation, input.outcome),
    wtText: wt ? cellText(wt.item).text : '—',
    mwText: molecularWeightText(c),
  };
}

/** 成分明細的一張表依成分欄切成每 5 欄一張（欄數不超過 5 時原樣一張） */
export function chunkDetailTable(t: ReportDetailTable, perTable = DETAIL_COLS_PER_TABLE): ReportDetailTable[] {
  if (t.cols.length <= perTable) return [t];
  const out: ReportDetailTable[] = [];
  for (let i = 0; i < t.cols.length; i += perTable) {
    out.push({ ...t, cols: t.cols.slice(i, i + perTable), rows: t.rows.map((r) => ({ label: r.label, cells: r.cells.slice(i, i + perTable) })) });
  }
  return out;
}

export function buildReport(input: ReportInput): ReportData {
  const { formulation, settings } = input;
  const cureTemp = settings.cureTempText.trim();
  const model = formulaModel(withCuredDensity(input.formula));
  const detail = labelTdBeforeCure(input.formula, input.detail);
  const properties = model.sections
    .filter((s) => s.rows.length > 0)
    .map((s) => ({
      id: s.id,
      title: s.title,
      rows: s.rows.map<ReportPropertyRow>((r) => ({ label: r.label, ...cellOf(r.item), ...(r.item.subText ? { subText: r.item.subText } : {}) })),
    }));
  const details = DETAIL_GROUPS.map(([id, title]) => ({
    id,
    title,
    // 畫面預設只列有值的列（整列都算不出的列預設隱藏），報告同樣只列有值的列
    tables: detailTables(detail, id).map<ReportDetailTable>((t) => ({
      ...(t.title ? { title: t.title } : {}),
      cols: t.cols,
      rows: t.rows.filter((r) => r.hidden === null).map((r) => ({ label: r.label, cells: t.cols.map((c) => cellOf(r.cells[c.id])) })),
    })).filter((t) => t.rows.length > 0),
  })).filter((g) => g.tables.length > 0);
  return {
    title: REPORT_TITLE,
    formulationName: formulation.name.trim() === '' ? UNNAMED_FORMULATION : formulation.name.trim(),
    analyzedAt: dateTimeText(input.at),
    version: input.version,
    note: UNIFIED_NOTE,
    composition: [
      { id: 'solid', title: '固體區', components: formulation.solid.components.map((c) => componentRow(c, 'solid', input)) },
      { id: 'liquid', title: '溶劑區', components: formulation.liquid.components.map((c) => componentRow(c, 'liquid', input)) },
    ].filter((a) => a.components.length > 0) as ReportData['composition'],
    conditions: [
      { label: '硬化溫度', value: cureTemp === '' ? '未設定' : `${cureTemp} °C` },
      { label: '硬化時間', value: `${settings.cureTimeSecText.trim()} 秒` },
      { label: '反應完成度', value: `${settings.conversionText.trim()} %` },
      { label: '使用環境濕度', value: rhText(settings.rh) },
      { label: '分解溫度定義', value: tdLevelText(settings.tdLevel) },
    ],
    properties,
    missingLine: model.missing.length > 0 ? `目前算不出：${model.missing.map((r) => r.label).join('、')}` : '',
    details,
  };
}

// ---------- CSV ----------

export const CSV_HEADER = ['區段', '物性', '成分', '顯示', '數值', '誤差', '單位', '狀態', '方法'] as const;
const BOM = '\uFEFF';

/** 使用者自己輸入的文字（配方名稱、成分名稱、SMILES）若以 = + - @ Tab 開頭，前面加半形單引號，避免 Excel 當成公式 */
export function guardFormula(text: string): string {
  return /^[=+\-@\t]/.test(text) ? `'${text}` : text;
}

/** 一般 CSV 跳脫：含逗號、引號、換行的欄位用雙引號包起來，內部引號加倍 */
export function csvField(text: string): string {
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

export function reportToCsv(r: ReportData): string {
  const rows: string[][] = [[...CSV_HEADER]];
  const info = (label: string, text: string) => rows.push(['報告資訊', label, '', text, '', '', '', '', '']);
  rows.push(['報告資訊', '標題', '', r.title, '', '', '', '', '']);
  info('配方名稱', guardFormula(r.formulationName));
  info('分析時間', r.analyzedAt);
  info('程式版本', r.version);
  info('備註', r.note);
  for (const c of r.conditions) rows.push(['分析條件', c.label, '', c.value, '', '', '', '', '']);
  for (const area of r.composition) {
    const seg = `配方組成／${area.title}`;
    for (const c of area.components) {
      const name = guardFormula(c.name);
      rows.push([seg, '用量', name, c.amountText, '', '', '', '', '']);
      rows.push([seg, 'wt%（同一區內）', name, c.wtText, '', '', '', '', '']);
      rows.push([seg, 'SMILES', name, guardFormula(c.smiles), '', '', '', '', '']);
      if (c.mwText !== '') rows.push([seg, '分子量（使用者填寫）', name, c.mwText, '', '', '', '', '']);
      if (c.units) c.units.forEach((u, i) => rows.push([seg, `共聚物單元 ${i + 1}`, name, `${guardFormula(u.smiles)}（${u.ratioText}）`, '', '', '', '', '']));
    }
  }
  const cellRow = (seg: string, label: string, comp: string, c: ReportCell) => rows.push([seg, label, comp, c.text, c.value, c.pm, c.unit, c.status, c.method]);
  for (const s of r.properties) {
    for (const p of s.rows) {
      cellRow(`配方物性／${s.title}`, p.label, '', p);
    }
  }
  if (r.missingLine !== '') rows.push(['配方物性', r.missingLine, '', '', '', '', '', '', '']);
  for (const g of r.details) {
    for (const t of g.tables) {
      const seg = `成分明細／${g.title}${t.title ? `／${t.title}` : ''}`;
      for (const row of t.rows) t.cols.forEach((col, i) => cellRow(seg, row.label, guardFormula(col.label), row.cells[i]));
    }
  }
  return BOM + rows.map((row) => row.map(csvField).join(',')).join('\r\n') + '\r\n';
}
