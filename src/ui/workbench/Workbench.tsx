// 配方頁（任務 018，D45；任務 P8-5 改為新導覽：配方頁只放分析前的設定，按「分析」一次算全部，結果顯示在結果頁）。
// 配方輸入與換算沿用任務 014：分子量由 RDKit Worker 計算後交給 computeFormulation，只用於計算，不顯示在畫面上（D09）。
// 資料只在使用者的瀏覽器內處理（D23）。刪除用畫面內確認，不使用瀏覽器對話框。
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { Formulation, FormulationIssue, FormulationOutcome } from '../../core/formulation/types';
import { LIQUID_CATEGORIES, SOLID_CATEGORIES } from '../../core/formulation/types';
import type { Compound } from '../../core/library/types';
import { outcomeFor } from '../optimize/pointSnapshot';
import { CopolymerScan } from '../optimize/CopolymerScan';
import { ChangePreview, type PendingChange } from '../optimize/ChangePreview';
import { canUndo, type AppliedChange } from '../optimize/changes';
import { GoalSeek } from '../optimize/GoalSeek';
import { jumpToResultRow } from '../optimize/jump';
import { SolventSuggest } from '../optimize/SolventSuggestPanel';
import { Suggestions } from '../optimize/SuggestionsPanel';
import { bundledSolventOptions } from './solvents';
import type { PolymerSpec, RepeatUnitAnalysis } from '../../core/polymer/types';
import { analyzeRepeatUnitInWorker, averageWeightOf } from '../../worker/client';
import { FormulationLibrary } from '../formulation/FormulationLibrary';
import {
  emptyState,
  fromFormulation,
  LIQUID_UNIT_OPTIONS,
  pendingAmountIds,
  targetActive,
  hasVolatileRow,
  visibleIssues,
  SOLID_UNIT_OPTIONS,
  toFormulation,
  UNIT_SUFFIX,
  densityProblem,
  packingKProblem,
  refTgProblem,
  refEditForChoice,
  type EditorState,
  type RefEdit,
  type Row,
} from '../formulation/model';
import type { FormulationStorage } from '../formulation/storage';
import { referenceChoice, referenceChoices } from '../../core/data/packingCoefficientKSmiles';
import { checkField, checkFractions, checkMn, FIELD_RULES, usedInText, type FieldError, type FieldKey } from './fieldRules';
import '../formulation/formulation.css';
import { analysisKey, polymerLabel, specFromEdit } from '../polymer/model';
import { analysisInputKey, analysisStatus, defaultAnalysisSettings, legacyMaterialInputs, settingsForSave, settingsFromSaved, type AnalysisSettings, type AnalysisSnapshot } from '../results/analysis';
import { ResultsPage, type ResultsPublished } from '../results/ResultsPage';
import { setLatestCrosslinkResult } from '../crosslink/latestCrosslink';
import { demoFormulation, demoSettings, showFirstRunHint } from '../help/demo';
import { AddComponentDialog } from './AddComponentDialog';
import { AnalysisSettingsPanel, componentMaterialErrors, FieldNote, ScanSettingsFields, settingsFieldErrors } from './AnalysisSettingsPanel';
import { emptyAndrade, emptyPolymerFields, type AndradeFields, type PolymerViscosityFields } from '../engine/viscositySurfaceRequests';
import { SelectionPanel } from './SelectionPanel';
import { ComponentDetailDialog } from './ComponentDetailDialog';
import { EnginePreparation, analyzeBlockReason } from '../engine/EnginePreparation';
import { useBridgeStatus } from '../engine/useBridgeStatus';
import { drawSource, isPolymerSmiles } from './model';
import { ComponentThumb, type ThumbUnit } from './StructureImage';
import { previewUnits } from './LibrarySavePanel';
import './workbench.css';

const THUMB_WIDTH = 96;
const THUMB_HEIGHT = 48;

function scrollToIssue(issue: FormulationIssue) {
  let id = `field-area-${issue.area}`;
  if (issue.componentId) id = `field-comp-${issue.componentId}`;
  else if (issue.area === 'formulation') id = issue.code.startsWith('TARGET') ? 'field-target' : 'field-results';
  const element = document.getElementById(id);
  if (!element) return;
  element.scrollIntoView({ behavior: 'smooth', block: 'center' });
  const focusable = element.matches('input,select,button') ? element : element.querySelector<HTMLElement>('input,select,button');
  focusable?.focus({ preventScroll: true });
}

type SeverityIssue = FormulationIssue & { severity: 'error' | 'warning' };

function IssueList({ issues }: { issues: SeverityIssue[] }) {
  if (!issues.length) return null;
  return (
    <ul className="form-issues">
      {issues.map((issue, i) => (
        <li key={`${issue.code}-${issue.componentId ?? ''}-${i}`} className={issue.severity === 'error' ? 'form-error' : 'form-warning'} role={issue.severity === 'error' ? 'alert' : 'status'}>
          {issue.message}
        </li>
      ))}
    </ul>
  );
}

/** 聚合物成分在列上的簡短說明（Mn、DP 是使用者的輸入，可以顯示；細節在成分詳細彈窗） */
function polymerSummary(row: Row): string {
  const spec = row.polymerEdit ? specFromEdit(row.polymerEdit, row.canonicalSmiles) : null;
  if (!spec) return '尚未設定 Mw／PDI';
  return polymerLabel(spec);
}

/** 共聚物縮圖的單元與比例（任務 P8-6）；均聚物與小分子回傳 null */
function thumbUnits(row: Row): ThumbUnit[] | null {
  const units = previewUnits(row);
  if (units.length < 2) return null;
  const basis = (row.polymerEdit?.fractionBasis ?? 'mol') === 'mol' ? 'mol%' : 'wt%';
  return units.map((u) => ({ smiles: u.smiles, ratioText: u.fractionText.trim() === '' ? '' : `${u.fractionText.trim()} ${basis}` }));
}

// ---------- 區域（Solid／Liquid） ----------

interface AreaCardProps {
  area: 'solid' | 'liquid';
  state: EditorState;
  setState: (update: (s: EditorState) => EditorState) => void;
  issues: SeverityIssue[];
  /** 重複單元分析結果（以 SMILES 為鍵）；有問題的聚合物在列上直接提示 */
  units: Record<string, RepeatUnitAnalysis | null>;
  onAdd: () => void;
  onOpenDetail: (rowId: string) => void;
  /** 使用目標固含量時，程式算出的 Liquid 用量（Liquid 區使用）；沒有或算不出為 null */
  derived: FormulationOutcome['liquidFromTarget'];
}

function AreaCard({ area, state, setState, issues, units, onAdd, onOpenDetail, derived }: AreaCardProps) {
  const isSolid = area === 'solid';
  // 填了目標固含量：Liquid 用量改由程式計算（任務 020 後續）
  const auto = !isSolid && targetActive(state);
  const rows = isSolid ? state.solidRows : state.liquidRows;
  const unit = isSolid ? state.solidUnit : state.liquidUnit;
  const totalText = isSolid ? state.solidTotalText : state.liquidTotalText;
  const categories: readonly string[] = isSolid ? SOLID_CATEGORIES : LIQUID_CATEGORIES;
  const title = isSolid ? 'Solid（非揮發性）' : 'Liquid';

  const [menuId, setMenuId] = useState<string | null>(null);
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const listRef = useRef<HTMLUListElement>(null);

  // 「⋯」選單：點選單外或按 Esc 收起
  useEffect(() => {
    if (menuId === null) return;
    const onDown = (event: MouseEvent) => {
      if (!(event.target instanceof Node) || !listRef.current?.querySelector('.row-menu-wrap.is-open')?.contains(event.target)) {
        setMenuId(null);
        setConfirmId(null);
      }
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.stopPropagation();
        setMenuId(null);
        setConfirmId(null);
      }
    };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey, true);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey, true);
    };
  }, [menuId]);

  const setRows = (update: (rows: Row[]) => Row[]) =>
    setState((s) => (isSolid ? { ...s, solidRows: update(s.solidRows) } : { ...s, liquidRows: update(s.liquidRows) }));
  const patchRow = (id: string, patch: Partial<Row>) => setRows((rs) => rs.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  const move = (index: number, delta: number) =>
    setRows((rs) => {
      const target = index + delta;
      if (target < 0 || target >= rs.length) return rs;
      const next = [...rs];
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });

  const areaIssues = issues.filter((i) => i.area === area && !i.componentId);
  const unitOptions = isSolid ? SOLID_UNIT_OPTIONS : LIQUID_UNIT_OPTIONS;

  return (
    <section className="card formulation-area" id={`field-area-${area}`} tabIndex={-1} aria-labelledby={`${area}-title`}>
      <div className="area-head">
        <h2 id={`${area}-title`}>{title}</h2>
        <div className="area-unit">
          <label htmlFor={`${area}-unit`}>單位</label>
          <select
            id={`${area}-unit`}
            value={unit}
            disabled={auto}
            onChange={(e) => setState((s) => (isSolid ? { ...s, solidUnit: e.target.value as EditorState['solidUnit'] } : { ...s, liquidUnit: e.target.value as EditorState['liquidUnit'] }))}
          >
            {unitOptions.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
        </div>
      </div>
      {auto ? (
        <small role="status">依目標固含量計算{derived ? `：${derived.basisNote}` : ''}。{rows.length > 1 ? '多種溶劑請在欄位填溶劑間的相對比例（重量份，空白視為 1）。' : ''}清空「目標 Solid Content」可手動輸入。</small>
      ) : (
        <small>整區使用同一種單位</small>
      )}
      <IssueList issues={areaIssues} />

      {rows.length === 0 ? (
        <p className="structure-placeholder">還沒有成分。請按下方的「＋加入成分」。</p>
      ) : (
        <ul className="component-list" aria-label={`${title}成分`} ref={listRef}>
          {rows.map((row, index) => {
            const rowIssues = issues.filter((i) => i.componentId === row.id);
            const invalid = rowIssues.some((i) => i.severity === 'error');
            const polymer = isPolymerSmiles(row.canonicalSmiles);
            const rowKey = analysisKey(row.canonicalSmiles, row.polymerEdit ? specFromEdit(row.polymerEdit, row.canonicalSmiles) : null);
            const unitProblem = polymer && units[rowKey]?.ok === false ? (units[rowKey] as Extract<RepeatUnitAnalysis, { ok: false }>).problem.message : '';
            const menuOpen = menuId === row.id;
            return (
              <li key={row.id} id={`field-comp-${row.id}`} className={`component-item comp-row${invalid ? ' has-error' : ''}`}>
                <button type="button" className="thumb-button" aria-label={`${row.name || '成分'}：開啟成分詳細`} onClick={() => onOpenDetail(row.id)}>
                  <ComponentThumb label={`${row.name || '成分'} 的結構`} source={drawSource(row)} units={thumbUnits(row)} width={THUMB_WIDTH} height={THUMB_HEIGHT} polymer={polymer} />
                </button>
                <div className="comp-main">
                  <div className="comp-title">
                    <button type="button" className="name-link" onClick={() => onOpenDetail(row.id)} title="開啟成分詳細">
                      {row.name.trim() === '' ? '（未命名）' : row.name}
                    </button>
                    {polymer && <span className="polymer-tag">{(row.polymerEdit?.extraUnits?.length ?? 0) > 0 ? '共聚物' : '聚合物'}</span>}
                    {polymer && <small className="comp-polymer-summary">{polymerSummary(row)}</small>}
                  </div>
                  <div className="comp-fields">
                    <select aria-label={`${row.name} 分類`} value={row.category} onChange={(e) => patchRow(row.id, { category: e.target.value })}>
                      {categories.map((c) => (
                        <option key={c} value={c}>{c}</option>
                      ))}
                    </select>
                    {auto && rows.length > 1 && (
                      <div className="amount-input">
                        <input
                          id={`amount-${row.id}`}
                          type="text"
                          inputMode="decimal"
                          aria-label={`${row.name} 溶劑比例`}
                          value={row.amountText}
                          placeholder="比例（預設 1）"
                          aria-invalid={invalid}
                          onChange={(e) => patchRow(row.id, { amountText: e.target.value, amountTouched: true })}
                        />
                        <span className="amount-unit">份</span>
                      </div>
                    )}
                    {auto ? (
                      <div className="amount-input">
                        <input
                          id={rows.length > 1 ? undefined : `amount-${row.id}`}
                          type="text"
                          readOnly
                          aria-label={`${row.name} 用量（依目標固含量計算）`}
                          value={derived && derived.amounts[row.id] !== undefined ? String(Number(derived.amounts[row.id].toFixed(4))) : ''}
                          placeholder="—"
                        />
                        <span className="amount-unit">{derived?.unit === '重量份' ? '份' : 'g'}</span>
                        <small className="auto-note">依目標固含量計算</small>
                      </div>
                    ) : (
                    <div className="amount-input">
                      <input
                        id={`amount-${row.id}`}
                        type="text"
                        inputMode="decimal"
                        aria-label={`${row.name} 用量`}
                        value={row.amountText}
                        placeholder="請輸入用量"
                        aria-invalid={invalid}
                        onChange={(e) => patchRow(row.id, { amountText: e.target.value, amountTouched: true })}
                        onBlur={() => !row.amountTouched && patchRow(row.id, { amountTouched: true })}
                      />
                      <span className="amount-unit">{UNIT_SUFFIX[unit] ?? unit}</span>
                    </div>
                    )}
                    <small className="field-used-in">{usedInText('amount')}</small>
                  </div>
                  {isSolid && (
                    <div className="component-checks">
                      <label className="check">
                        <input type="checkbox" checked={!!row.isResin} onChange={(e) => patchRow(row.id, { isResin: e.target.checked })} />
                        樹脂（phr 的基準）
                      </label>
                      <label className="check">
                        <input type="checkbox" checked={!!row.volatileFlag} onChange={(e) => patchRow(row.id, { volatileFlag: e.target.checked })} />
                        會揮發／分解
                      </label>
                    </div>
                  )}
                  {(
                    <div className="comp-fields density-fields">
                      <div className="amount-input">
                        <input
                          type="text"
                          inputMode="decimal"
                          aria-label={`${row.name} 密度（選填）`}
                          value={row.densityText ?? ''}
                          placeholder="密度（選填）"
                          aria-invalid={densityProblem(row.densityText) !== null}
                          onChange={(e) => patchRow(row.id, { densityText: e.target.value })}
                        />
                        <span className="amount-unit">g/cm³</span>
                      </div>
                      <input
                        type="text"
                        aria-label={`${row.name} 密度來源（選填）`}
                        value={row.densitySource ?? ''}
                        placeholder="密度來源（文獻或供應商）"
                        onChange={(e) => patchRow(row.id, { densitySource: e.target.value })}
                      />
                      <small className="auto-note">
                        {isSolid
                          ? '請填文獻或供應商資料的密度（g/cm³）；用於混合密度與固化收縮'
                          : '用於 Liquid 的 vol% 換算與混合溶劑的體積分率；從溶劑資料表選取的溶劑已帶入密度，未填時依結構對應溶劑資料表'}
                      </small>
                      <FieldNote k="density" error={densityProblem(row.densityText)} />
                    </div>
                  )}
                  {isSolid && row.canonicalSmiles.includes('*') && (
                    <PackingFields row={row} onPatch={(patch) => patchRow(row.id, patch)} />
                  )}
                  {!isSolid && row.canonicalSmiles.trim() !== '' && (
                    <details className="comp-advanced">
                      <summary>進階（選填）</summary>
                      <AndradeFieldsBox row={row} onPatch={(patch) => patchRow(row.id, patch)} />
                    </details>
                  )}
                  {isSolid && row.canonicalSmiles.trim() !== '' && !row.canonicalSmiles.includes('*') && (
                    <details className="comp-advanced">
                      <summary>進階（選填）</summary>
                      <div className="comp-fields">
                        <label>
                          成分類型{' '}
                          <select
                            aria-label={`${row.name} 成分類型`}
                            value={row.componentKind ?? 'auto'}
                            onChange={(e) => patchRow(row.id, { componentKind: e.target.value === 'auto' ? undefined : (e.target.value as 'small' | 'oligomer') })}
                          >
                            <option value="auto">自動</option>
                            <option value="small">小分子</option>
                            <option value="oligomer">寡聚物</option>
                          </select>
                        </label>
                        <small className="auto-note">自動＝同一種反應性官能基 2 個以上、而且分子量 250 g/mol 以上的成分當作多官能反應性單體／樹脂（寡聚物）：Tg 用文獻值並計入配方 Tg，不用小分子的熔點、沸點估算</small>
                        <FieldNote k="componentKind" />
                      </div>
                    </details>
                  )}
                  {isSolid && row.canonicalSmiles.includes('*') && (
                    <details className="comp-advanced">
                      <summary>進階（選填）</summary>
                      <SolutionViscosityFields row={row} onPatch={(patch) => patchRow(row.id, patch)} />
                      <div className="comp-fields">
                        <label>
                          可結晶{' '}
                          <select
                            aria-label={`${row.name} 可結晶`}
                            value={row.crystallizable ?? 'auto'}
                            onChange={(e) => patchRow(row.id, { crystallizable: e.target.value === 'auto' ? undefined : (e.target.value as 'yes' | 'no') })}
                          >
                            <option value="auto">自動</option>
                            <option value="yes">是</option>
                            <option value="no">否</option>
                          </select>
                        </label>
                        <small className="auto-note">自動＝依書的結晶條件由結構判斷（立體規整性、無規共聚等，見結果頁說明）；判斷為不能結晶或判斷不出時不顯示熔點</small>
                        <FieldNote k="crystallizable" />
                      </div>
                    </details>
                  )}
                  {unitProblem && <p className="form-error" role="alert">{unitProblem}</p>}
                </div>
                <div className={`row-menu-wrap${menuOpen ? ' is-open' : ''}`}>
                  <button
                    type="button"
                    className="row-menu-button"
                    aria-label={`${row.name || '成分'} 更多操作`}
                    aria-haspopup="menu"
                    aria-expanded={menuOpen}
                    onClick={() => {
                      setMenuId(menuOpen ? null : row.id);
                      setConfirmId(null);
                    }}
                  >
                    ⋯
                  </button>
                  {menuOpen && (
                    <div className="row-menu" role="menu">
                      <button type="button" role="menuitem" disabled={index === 0} onClick={() => { move(index, -1); setMenuId(null); }}>上移</button>
                      <button type="button" role="menuitem" disabled={index === rows.length - 1} onClick={() => { move(index, 1); setMenuId(null); }}>下移</button>
                      {confirmId === row.id ? (
                        <>
                          <button type="button" role="menuitem" className="library-danger" onClick={() => { setRows((rs) => rs.filter((r) => r.id !== row.id)); setMenuId(null); setConfirmId(null); }}>確定刪除？</button>
                          <button type="button" role="menuitem" onClick={() => setConfirmId(null)}>取消</button>
                        </>
                      ) : (
                        <button type="button" role="menuitem" onClick={() => setConfirmId(row.id)}>刪除</button>
                      )}
                    </div>
                  )}
                </div>
                <div className="comp-issues">
                  <IssueList issues={rowIssues} />
                </div>
              </li>
            );
          })}
        </ul>
      )}

      <div className="area-foot">
        <button type="button" className="add-component" onClick={onAdd}>＋加入成分</button>
        {!auto && <div className="area-total">
          <label htmlFor={`${area}-total`}>該區總重（選填）</label>
          <div className="amount-input">
            <input
              id={`${area}-total`}
              type="text"
              inputMode="decimal"
              value={totalText}
              onChange={(e) => setState((s) => (isSolid ? { ...s, solidTotalText: e.target.value } : { ...s, liquidTotalText: e.target.value }))}
            />
            <span className="amount-unit">g</span>
          </div>
        </div>}
      </div>
    </section>
  );
}

// ---------- 配方頁 ----------

type Dialog = { kind: 'add'; area: 'solid' | 'liquid'; compound?: Compound; solventId?: string } | { kind: 'detail'; rowId: string };

export type Page = 'recipe' | 'results' | 'optimize';

/** 從資料庫按「加入配方」：id 每次不同才會開啟加入成分視窗 */
export interface AddRequest {
  id: number;
  area: 'solid' | 'liquid';
  /** 從資料庫「化合物」分頁加入 */
  compound?: Compound;
  /** 從資料庫「溶劑」分頁加入（Liquid 區、從溶劑資料表選取；任務 P8-28） */
  solventId?: string;
}

interface Props {
  /** 測試或預覽時可換成其他儲存實作 */
  storage?: FormulationStorage;
  /** 目前顯示的頁面（配方頁或結果頁；兩頁共用同一份配方與分析結果） */
  page: Page;
  onNavigate: (page: Page) => void;
  /** 任務 P9-1：配方頁「第一次使用？」那一行的「使用說明」按鈕 */
  onOpenHelp?: () => void;
  addRequest?: AddRequest | null;
}

export function Workbench({ storage, page, onNavigate, onOpenHelp, addRequest }: Props) {
  const [state, setStateRaw] = useState<EditorState>(emptyState);
  const [currentId, setCurrentId] = useState<string | null>(null);
  const [weights, setWeights] = useState<Record<string, number | null>>({});
  const [units, setUnits] = useState<Record<string, RepeatUnitAnalysis | null>>({});
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [settings, setSettings] = useState<AnalysisSettings>(defaultAnalysisSettings);
  const [snapshot, setSnapshot] = useState<AnalysisSnapshot | null>(null);
  const [scanSlot, setScanSlot] = useState<HTMLDivElement | null>(null);
  // 任務 P8-31：優化頁讀結果頁已發布的列；B、C 的「套用」預覽與「復原」（只保留一步）
  const [published, setPublished] = useState<ResultsPublished | null>(null);
  const [proposal, setProposal] = useState<(PendingChange & { from: 'solvent' | 'goal' }) | null>(null);
  const [applied, setApplied] = useState<AppliedChange | null>(null);
  const [jumpMessage, setJumpMessage] = useState<string | null>(null);
  const runCounter = useRef(0);

  const setState = useCallback((update: (s: EditorState) => EditorState) => setStateRaw(update), []);
  const formulation = useMemo(() => toFormulation(state), [state]);

  // 資料庫按「加入配方」：開啟加入成分視窗，並預先選好那一筆
  useEffect(() => {
    if (addRequest) setDialog({ kind: 'add', area: addRequest.area, compound: addRequest.compound, solventId: addRequest.solventId });
  }, [addRequest]);

  // 分子量：由 Worker 的 RDKit 計算並快取（以 SMILES 為鍵）；含 * 的結構換算核心不使用分子量
  const needed = useMemo(() => {
    const smiles = new Set<string>();
    for (const c of [...formulation.solid.components, ...formulation.liquid.components]) {
      if (!c.canonicalSmiles.includes('*')) smiles.add(c.canonicalSmiles);
    }
    return [...smiles];
  }, [formulation]);

  useEffect(() => {
    const missing = needed.filter((s) => !(s in weights));
    if (!missing.length) return;
    let cancelled = false;
    void Promise.all(missing.map(async (s) => [s, await averageWeightOf(s)] as const)).then((entries) => {
      if (!cancelled) setWeights((w) => ({ ...w, ...Object.fromEntries(entries) }));
    });
    return () => {
      cancelled = true;
    };
  }, [needed, weights]);

  // 聚合物（含 *）：由 Worker 分析重複單元，取得 M_unit 以換算 Mn／DP；不顯示 M_unit（D09）
  // 共聚物（任務 020）：單元或比例不同就是不同的分析，快取鍵含單元清單；M_unit 在此為平均單元質量
  const polymerTargets = useMemo(() => {
    const targets = new Map<string, { smiles: string; spec: PolymerSpec | null }>();
    for (const row of [...state.solidRows, ...state.liquidRows]) {
      if (!row.canonicalSmiles.includes('*')) continue;
      const spec = row.polymerEdit ? specFromEdit(row.polymerEdit, row.canonicalSmiles) : null;
      targets.set(analysisKey(row.canonicalSmiles, spec), { smiles: row.canonicalSmiles, spec });
    }
    return targets;
  }, [state.solidRows, state.liquidRows]);

  useEffect(() => {
    const missing = [...polymerTargets].filter(([key]) => !(key in units));
    if (!missing.length) return;
    let cancelled = false;
    void Promise.all(missing.map(async ([key, t]) => [key, await analyzeRepeatUnitInWorker(t.smiles, t.spec)] as const)).then((entries) => {
      if (!cancelled) setUnits((u) => ({ ...u, ...Object.fromEntries(entries) }));
    });
    return () => {
      cancelled = true;
    };
  }, [polymerTargets, units]);

  const ready = needed.every((s) => s in weights) && [...polymerTargets.keys()].every((k) => k in units);
  // 配方換算（用量檢查也用它）；結果只在按「分析」時存成快照、顯示在結果頁
  const { outcome, mnById, effectiveFormulation } = useMemo<{ outcome: FormulationOutcome | null; mnById: Record<string, number | undefined>; effectiveFormulation: Formulation | null }>(() => {
    if (!ready) return { outcome: null, mnById: {}, effectiveFormulation: null };
    // 任務 P8-31：換算移到 optimize/pointSnapshot.ts 的 outcomeFor（優化頁的掃描點用同一個函式）；內容不變
    // 任務 P8-42 A：酚醛沒填 PDI 時由 Mw 補成估計值，補好的計算用配方放進分析快照（畫面上的配方與存檔不變）
    const r = outcomeFor(formulation, weights, units);
    return { outcome: r.outcome, mnById: r.mnById, effectiveFormulation: r.formulation };
  }, [formulation, weights, ready, units]);

  // 新加入、尚未填用量的成分先不顯示數值錯誤（輸入過或離開欄位後才顯示）
  const pending = useMemo(() => pendingAmountIds([...state.solidRows, ...(targetActive(state) ? [] : state.liquidRows)]), [state.solidRows, state.liquidRows, state.targetText]);
  const issues = useMemo<SeverityIssue[]>(
    () =>
      visibleIssues(
        [
          ...(outcome?.errors ?? []).map((i) => ({ ...i, severity: 'error' as const })),
          ...(outcome?.warnings ?? []).map((i) => ({ ...i, severity: 'warning' as const })),
        ],
        pending,
      ),
    [outcome, pending],
  );
  // 取消所有揮發標記後，基準自動回到「全部」
  const volatileExists = hasVolatileRow(state);
  useEffect(() => {
    if (!volatileExists && state.targetBasis !== 'all') setState((s) => ({ ...s, targetBasis: 'all' }));
  }, [volatileExists, state.targetBasis, setState]);
  const targetIssues = issues.filter((i) => i.area === 'formulation' && i.code.startsWith('TARGET'));
  const otherFormulationIssues = issues.filter((i) => i.area === 'formulation' && !i.code.startsWith('TARGET'));

  // 載入存檔或開新配方：換了一份配方，之前的分析結果不屬於它 → 結果頁回到「尚未分析」（任務 P8-5）
  const loadFormulation = useCallback((f: Formulation, id: string | null, savedSettings?: Record<string, unknown>) => {
    // 任務 P8-16：舊配方存在分析設定裡的材料數值（Mark–Houwink、B、濃溶液 K、Andrade）搬到成分的進階區，數值不變
    const legacy = legacyMaterialInputs(savedSettings);
    const polymers = f.solid.components.filter((c) => isPolymerSmiles(c.canonicalSmiles));
    const target = legacy.viscosity ? polymers.find((c) => c.id === legacy.viscosity!.polymerId) ?? polymers[0] : undefined;
    const migrate = <C extends Pick<Formulation['solid']['components'][number], 'id' | 'solutionViscosity' | 'andrade'>>(c: C): C => ({
      ...c,
      ...(target && c.id === target.id && !c.solutionViscosity && legacy.viscosity ? { solutionViscosity: legacy.viscosity.fields } : {}),
      ...(legacy.andrade[c.id] && !c.andrade ? { andrade: legacy.andrade[c.id] } : {}),
    });
    setStateRaw(fromFormulation({ ...f, solid: { ...f.solid, components: f.solid.components.map(migrate) }, liquid: { ...f.liquid, components: f.liquid.components.map(migrate) } }));
    // 任務 P8-6：分析設定跟著配方檔；舊配方或新配方沒有 → 預設值
    setSettings(settingsFromSaved(savedSettings));
    setCurrentId(id);
    setDialog(null);
    setSnapshot(null);
    setApplied(null);
    setProposal(null);
    setLatestCrosslinkResult(null);
  }, []);

  /** 成分詳細彈窗用：以函式更新指定的成分（Solid 或 Liquid） */
  const updateRow = useCallback(
    (rowId: string, update: (row: Row) => Row) =>
      setStateRaw((s) => ({
        ...s,
        solidRows: s.solidRows.map((r) => (r.id === rowId ? update(r) : r)),
        liquidRows: s.liquidRows.map((r) => (r.id === rowId ? update(r) : r)),
      })),
    [],
  );

  // 分析：記錄當下的配方與設定，結果頁只用這份快照；之後設定改了 → 已過期（不自動重算）
  const currentKey = useMemo(() => analysisInputKey(formulation, settings), [formulation, settings]);
  const status = analysisStatus(snapshot, currentKey);
  const componentCount = state.solidRows.length + state.liquidRows.length;
  // 任務 P8-15：首次啟動解壓計算環境期間（或解壓失敗），「分析」停用並寫出原因
  const { status: engineStatus } = useBridgeStatus();
  const engineBlock = analyzeBlockReason(engineStatus);
  const analyze = () => {
    if (!outcome || engineBlock !== null) return;
    runCounter.current += 1;
    setSnapshot({ runId: runCounter.current, at: new Date().toISOString(), key: currentKey, formulation: effectiveFormulation ?? formulation, outcome, mnById, settings });
    onNavigate('results');
  };

  // 任務 P8-9：欄位範圍檢查（超出範圍時「分析」停用並寫出是哪一欄）
  const fieldErrors = useMemo<FieldError[]>(() => {
    const out: FieldError[] = [...settingsFieldErrors(settings)];
    const add = (key: FieldKey, where: string, message: string | null) => {
      if (message) out.push({ key, where, message });
    };
    for (const row of [...state.solidRows, ...state.liquidRows]) {
      const where = row.name.trim() === '' ? '（未命名）' : row.name;
      add('density', where, densityProblem(row.densityText));
      add('packingK', where, packingKProblem(row.packingKText));
      out.push(...componentMaterialErrors(row, where));
      if (row.refEdit) {
        add('refTg', where, refTgProblem(row.refEdit.tgText));
        add('refK', where, packingKProblem(row.refEdit.packingKText));
      }
      if (isPolymerSmiles(row.canonicalSmiles) && row.polymerEdit) {
        const e = row.polymerEdit;
        add('pdi', where, checkField('pdi', e.pdiText));
        const extras = e.extraUnits ?? [];
        if (extras.length > 0) add('copolymerFractions', where, checkFractions([e.firstFractionText ?? '', ...extras.map((u) => u.fractionText)].map((t) => (t.trim() === '' ? Number.NaN : Number(t)))));
        const unit = units[analysisKey(row.canonicalSmiles, specFromEdit(e, row.canonicalSmiles))];
        add('mn', where, checkMn(mnById[row.id] ?? null, unit?.ok ? unit.mUnit : null));
      }
    }
    for (const i of issues) if (i.severity === 'error') out.push({ key: 'amount', where: '配方', message: i.message });
    return out;
  }, [settings, state.solidRows, state.liquidRows, units, mnById, issues]);

  // 優化頁 B、C 的套用與復原（任務 P8-31 共同規則第 3 點）：套用＝把預覽的配方換進編輯狀態；復原＝整份換回套用前（只一步）
  const applyProposal = () => {
    if (!proposal) return;
    setApplied({ label: proposal.label, before: state, after: proposal.next });
    setStateRaw(proposal.next);
    setProposal(null);
  };
  const undoApplied = () => {
    if (!canUndo(applied, state)) return;
    setStateRaw(applied.before);
    setApplied(null);
  };
  const goToResultRow = (key: string) => {
    setJumpMessage(null);
    jumpToResultRow(key, () => onNavigate('results'), () => setJumpMessage('結果頁找不到那一列（可能「要算哪些」沒勾，或結果頁還在計算）'));
  };

  const hasPolymerRow = [...state.solidRows, ...state.liquidRows].some((r) => isPolymerSmiles(r.canonicalSmiles));
  const detailRow = dialog?.kind === 'detail' ? [...state.solidRows, ...state.liquidRows].find((r) => r.id === dialog.rowId) : undefined;
  const detailArea = detailRow && state.solidRows.some((r) => r.id === detailRow.id) ? 'solid' : 'liquid';

  return (
    <>
      {canUndo(applied, state) && (
        <div className="applied-bar" role="status">
          <span>已套用建議・{applied.label}</span>
          <button type="button" onClick={undoApplied}>復原</button>
        </div>
      )}
      <div className="recipe-page" hidden={page !== 'recipe'}>
        <EnginePreparation />
        {showFirstRunHint(state.solidRows.length, state.liquidRows.length) && (
          <div className="first-run-hint" role="note">
            <p>第一次使用？可以先載入示範配方，或看使用說明。</p>
            <button type="button" onClick={() => loadFormulation(demoFormulation(), null, demoSettings())}>載入示範配方</button>
            <button type="button" className="secondary" onClick={() => onOpenHelp?.()}>使用說明</button>
          </div>
        )}
        <section className="card" aria-labelledby="formulation-title">
          <h2 id="formulation-title">配方</h2>
          <div className="form-row-inline">
            <label htmlFor="formulation-name">配方名稱</label>
            <input id="formulation-name" type="text" maxLength={100} value={state.name} autoComplete="off" onChange={(e) => setState((s) => ({ ...s, name: e.target.value }))} />
            <button type="button" onClick={() => loadFormulation(toFormulation(emptyState()), null)}>新配方</button>
          </div>
          {currentId && <small>目前編輯的是已儲存的配方（按「儲存」會覆蓋它，「另存」會新增一筆）。</small>}
          <details className="workbench-library">
            <summary>我的配方（儲存、另存、載入、匯出入）</summary>
            <FormulationLibrary formulation={formulation} currentId={currentId} onLoad={loadFormulation} onSaved={setCurrentId} analysisSettings={settingsForSave(settings)} storage={storage} />
          </details>
          {hasPolymerRow && (
            <div className="form-row-inline" role="radiogroup" aria-label="聚合物 mol% 基準">
              <span>聚合物 mol% 基準</span>
              {(['chain', 'unit'] as const).map((basis) => (
                <label key={basis} className="check">
                  <input type="radio" name="polymer-mol-basis" checked={state.polymerMolBasis === basis} onChange={() => setState((s) => ({ ...s, polymerMolBasis: basis }))} />
                  {basis === 'chain' ? '以鏈計' : '以重複單元計'}
                </label>
              ))}
            </div>
          )}
        </section>

        <section className="card" aria-labelledby="target-title">
          <h2 id="target-title">目標 Solid Content（選填）</h2>
          <div className="form-row-inline" id="field-target">
            <label htmlFor="target-input">目標值</label>
            <div className="amount-input">
              <input id="target-input" type="text" inputMode="decimal" value={state.targetText} onChange={(e) => setState((s) => ({ ...s, targetText: e.target.value }))} />
              <span className="amount-unit">%</span>
            </div>
            {hasVolatileRow(state) && (
              <div className="target-basis" role="radiogroup" aria-label="目標固含量的基準">
                <span>目標對應</span>
                {(['all', 'excludingVolatile'] as const).map((b) => (
                  <label key={b} className="check">
                    <input type="radio" name="target-basis" checked={state.targetBasis === b} onChange={() => setState((s) => ({ ...s, targetBasis: b }))} />
                    {b === 'all' ? '全部' : '扣除標記成分'}
                  </label>
                ))}
              </div>
            )}
            <small>填了之後，Liquid 區的用量改由程式依目標計算（Solid 質量已知用 g，否則以每 100 份固體為基準的重量份）；多種溶劑只需在 Liquid 區填溶劑間的相對比例。清空則回到手動輸入。</small>
          </div>
          <IssueList issues={targetIssues} />
        </section>

        <AreaCard area="solid" state={state} setState={setState} issues={issues} units={units} derived={null} onAdd={() => setDialog({ kind: 'add', area: 'solid' })} onOpenDetail={(rowId) => setDialog({ kind: 'detail', rowId })} />
        <AreaCard area="liquid" state={state} setState={setState} issues={issues} units={units} derived={outcome?.liquidFromTarget ?? null} onAdd={() => setDialog({ kind: 'add', area: 'liquid' })} onOpenDetail={(rowId) => setDialog({ kind: 'detail', rowId })} />

        <AnalysisSettingsPanel settings={settings} onChange={(patch) => setSettings((s) => ({ ...s, ...patch }))} formulation={formulation} />

        {(otherFormulationIssues.length > 0 || issues.some((i) => i.severity === 'error')) && (
          <div className="issue-summary" id="field-results" tabIndex={-1}>
            <h3>錯誤與警告（{issues.length}）</h3>
            <ul>
              {issues.map((issue, i) => (
                <li key={`${issue.code}-${issue.componentId ?? ''}-${i}`}>
                  <button type="button" className={`issue-link ${issue.severity === 'error' ? 'form-error' : 'form-warning'}`} onClick={() => scrollToIssue(issue)}>
                    {issue.severity === 'error' ? '錯誤' : '警告'}：{issue.message}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        <SelectionPanel deselected={settings.deselected} onChange={(deselected) => setSettings((x) => ({ ...x, deselected }))} />

        <div className="analyze-bar">
          <button type="button" className="analyze-button" disabled={componentCount === 0 || outcome === null || fieldErrors.length > 0 || engineBlock !== null} onClick={analyze}>
            分析
          </button>
          <span role="status" className={fieldErrors.length > 0 || engineBlock !== null ? 'form-error' : undefined}>
            {engineBlock !== null
              ? `「分析」已停用：${engineBlock}`
              : fieldErrors.length > 0
              ? `「分析」已停用：${fieldErrors[0].where}的「${FIELD_RULES[fieldErrors[0].key].label}」——${fieldErrors[0].message}${fieldErrors.length > 1 ? `（另有 ${fieldErrors.length - 1} 欄有問題）` : ''}`
              : componentCount === 0
              ? '請先加入成分'
              : outcome === null
                ? '正在讀取成分的結構資料…'
                : status === 'never'
                  ? '按「分析」一次計算全部結果，結果顯示在結果頁'
                  : status === 'stale'
                    ? '設定在上次分析之後改過：結果頁已標「已過期」，請重新分析'
                    : '結果頁的內容就是目前的設定'}
          </span>
        </div>
      </div>

      <div hidden={page !== 'results'}>
        <ResultsPage snapshot={snapshot} status={status} onGoToRecipe={() => onNavigate('recipe')} scanSlot={scanSlot} scanSettings={settings} onPublished={setPublished} />
      </div>

      {/* 優化頁（任務 P8-16 第 9 點、任務 P8-31）：由上而下 A 問題提示 → B 溶劑建議 → C 目標反推 → 找最佳配比 → 共聚物組成掃描；都用上次分析的快照 */}
      <div id="panel-optimize" className="results-page" hidden={page !== 'optimize'}>
        <Suggestions snapshot={snapshot} status={status} published={published} onJump={goToResultRow} jumpMessage={jumpMessage} />
        <SolventSuggest snapshot={snapshot} status={status} published={published} state={state} options={bundledSolventOptions()} onPropose={(c) => setProposal({ ...c, from: 'solvent' })} onJump={goToResultRow} />
        {proposal?.from === 'solvent' && <ChangePreview current={state} pending={proposal} onApply={applyProposal} onCancel={() => setProposal(null)} />}
        <GoalSeek
          snapshot={snapshot}
          status={status}
          published={published}
          goals={settings.goals}
          onGoals={(goals) => setSettings((s) => ({ ...s, goals }))}
          scan={settings}
          state={state}
          onPropose={(c) => setProposal({ ...c, from: 'goal' })}
        />
        {proposal?.from === 'goal' && <ChangePreview current={state} pending={proposal} onApply={applyProposal} onCancel={() => setProposal(null)} />}
        <section className="card" aria-labelledby="optimize-title">
          <h2 id="optimize-title">找最佳配比</h2>
          <p className="settings-lead">在當量比範圍內掃描，找出目標物性最好的配比。用的是上次按「分析」時的配方與反應完成度；改這裡的設定會直接重算，不必重新分析。</p>
          <ScanSettingsFields settings={settings} onChange={(patch) => setSettings((s) => ({ ...s, ...patch }))} />
          {snapshot === null ? (
            <p role="status">請先在配方頁按「分析」。</p>
          ) : snapshot.settings.deselected.includes('reaction.stoich') ? (
            <p role="status">「要算哪些」沒有勾「配比」，不計算。</p>
          ) : null}
          {status === 'stale' && <p className="form-warning" role="status">配方在上次分析之後改過：下面的結果是改之前的配方，請到配方頁重新分析。</p>}
          <div ref={setScanSlot} className="scan-slot" />
        </section>
        {/* 任務 P8-28：共聚物組成掃描（只有配方裡有兩單元以上共聚物時才有內容） */}
        <CopolymerScan snapshot={snapshot} status={status} active={page === 'optimize'} />
      </div>

      {dialog?.kind === 'add' && (
        <AddComponentDialog
          area={dialog.area}
          existingCount={componentCount}
          initialCompound={dialog.compound}
          initialSolventId={dialog.solventId}
          onAdd={(row) =>
            setState((s) => (dialog.area === 'solid' ? { ...s, solidRows: [...s.solidRows, row] } : { ...s, liquidRows: [...s.liquidRows, row] }))
          }
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.kind === 'detail' && detailRow && (
        <ComponentDetailDialog row={detailRow} area={detailArea} onChange={(update) => updateRow(detailRow.id, update)} onClose={() => setDialog(null)} />
      )}
    </>
  );
}

const MANUAL_REF = '__manual__';
/** 任務 P8-9：參考材料 A 的選單只列結構與 Tg 都齊全的材料（舊配方選過的不完整材料仍顯示，方便改選） */
const REFERENCE_CHOICES = referenceChoices().filter((c) => c.smiles !== '' && c.row.tgLowerC !== null);

/**
 * 聚合物成分的堆積係數 k、Tg 算法與參考材料 A（任務 P8-3；P8-4 改為從 k／Tg 表選或手動輸入；P8-5 加上 Tg 算法）：
 * k 用於成分密度（第一順位）；Tg 算法預設「簡易」（書的基團加成，不用 k／Tg 表的 Tg、不顯示 A）；選「相對 Tg 法」才顯示參考材料 A。
 */
function PackingFields({ row, onPatch }: { row: Row; onPatch: (patch: Partial<Row>) => void }) {
  const ref: RefEdit = row.refEdit ?? { name: '', smiles: '', tgText: '', packingKText: '' };
  const choice = ref.tableId ? referenceChoice(ref.tableId) : null;
  const patchRef = (p: Partial<RefEdit>) => onPatch({ refEdit: { ...ref, ...p } });
  const kProblem = packingKProblem(row.packingKText);
  const refKProblem = packingKProblem(ref.packingKText);
  const tgProblem = refTgProblem(ref.tgText);
  const relative = row.tgChoice === 'relative';
  return (
    <div className="comp-fields density-fields">
      <input
        type="text"
        inputMode="decimal"
        aria-label={`${row.name} 堆積係數 k（選填）`}
        value={row.packingKText ?? ''}
        placeholder="堆積係數 k（選填，0–1）"
        aria-invalid={kProblem !== null}
        onChange={(e) => onPatch({ packingKText: e.target.value })}
      />
      <small className="auto-note">堆積係數 k（Vm = VvdW／k）：成分密度的第一順位；沒填時，成分名稱與 k 表的材料名稱逐字相同才用 k 表</small>
      <FieldNote k="packingK" error={kProblem} />
      <div className="polymer-basis" role="radiogroup" aria-label={`${row.name} 的 Tg 算法`}>
        <span>Tg 算法</span>
        <label className="check">
          <input type="radio" name={`tg-choice-${row.id}`} checked={!relative} onChange={() => onPatch({ tgChoice: undefined })} />
          簡易（書的基團加成）
        </label>
        <label className="check">
          <input type="radio" name={`tg-choice-${row.id}`} checked={relative} onChange={() => onPatch({ tgChoice: 'relative' })} />
          相對 Tg 法（要選參考材料 A）
        </label>
      </div>
      {relative && (
      <div className="ref-fields">
        <small className="auto-note">參考材料 A（相對 Tg 法）</small>
        <select
          aria-label={`${row.name} 參考材料 A`}
          value={ref.tableId ? ref.tableId : row.refEdit ? MANUAL_REF : ''}
          onChange={(e) => {
            const v = e.target.value;
            if (v === '') onPatch({ refEdit: undefined });
            else if (v === MANUAL_REF) onPatch({ refEdit: { name: '', smiles: '', tgText: '', packingKText: '' } });
            else onPatch({ refEdit: refEditForChoice(v) });
          }}
        >
          <option value="">請選參考材料 A</option>
          {(choice && !REFERENCE_CHOICES.some((x) => x.row.id === choice.row.id) ? [...REFERENCE_CHOICES, choice] : REFERENCE_CHOICES).map((c) => (
            <option key={c.row.id} value={c.row.id}>
              {c.row.name}（{c.row.category}）{c.smiles === '' ? '：表中沒有結構' : ''}
            </option>
          ))}
          <option value={MANUAL_REF}>手動輸入</option>
        </select>
        {choice && (
          <small className="auto-note">
            k／Tg 表：Tg {choice.row.tgText} °C、k {choice.row.packingKText}
            {choice.smiles === '' ? `；表中沒有結構（${choice.smilesNote}），請在下方填 A 的 SMILES` : '；結構為待審擬稿'}。下列數值已由表帶出，可以改
          </small>
        )}
        {row.refEdit && !choice && (
          <input type="text" aria-label={`${row.name} 參考聚合物 A 名稱`} value={ref.name} placeholder="A 的名稱（與 k 表相同時可帶出 k 與 Tg）" onChange={(e) => patchRef({ name: e.target.value })} />
        )}
        {row.refEdit && (
          <>
            <input type="text" aria-label={`${row.name} 參考聚合物 A 的 SMILES`} value={ref.smiles} placeholder="A 的重複單元 SMILES（含 *）" onChange={(e) => patchRef({ smiles: e.target.value })} />
            <div className="amount-input">
              <input
                type="text"
                inputMode="decimal"
                aria-label={`${row.name} 參考聚合物 A 的 Tg`}
                value={ref.tgText}
                placeholder={choice ? `A 的 Tg（留空＝用表內 ${choice.row.tgText}）` : 'A 的 Tg（錨點）'}
                aria-invalid={tgProblem !== null}
                onChange={(e) => patchRef({ tgText: e.target.value })}
              />
              <span className="amount-unit">°C</span>
            </div>
            <input type="text" inputMode="decimal" aria-label={`${row.name} 參考聚合物 A 的堆積係數 k`} value={ref.packingKText} placeholder="A 的堆積係數 k（0–1）" aria-invalid={refKProblem !== null} onChange={(e) => patchRef({ packingKText: e.target.value })} />
          </>
        )}
        <small className="auto-note">本成分 Tg 用 Tg_B = Tg_A − Δf／Δα，以你選的參考材料 A 估算（估算值，參考趨勢）。只有 A 選的正是本成分（同一列、組成沒改）時才直接用表內 Tg；本成分在表內但 A 選了別的材料時，照所選的 A 估算。A 的 Tg 是錨點，不是本成分的實測值</small>
        {!row.refEdit && <p className="form-warning" role="status">相對 Tg 法需要參考材料 A：請從上面的選單選一個，或選「手動輸入」</p>}
        {row.refEdit && <FieldNote k="refTg" error={tgProblem} />}
        {row.refEdit && <FieldNote k="refK" error={refKProblem} />}
      </div>
      )}
    </div>
  );
}

/** 聚合物成分進階區：溶液黏度的材料數值（任務 P8-16 第 11 點：從分析設定移過來；選填，有文獻值才填） */
function SolutionViscosityFields({ row, onPatch }: { row: Row; onPatch: (patch: Partial<Row>) => void }) {
  const v: PolymerViscosityFields = row.solutionViscosity ?? emptyPolymerFields;
  const set = (patch: Partial<PolymerViscosityFields>) => {
    const next = { ...v, ...patch };
    onPatch({ solutionViscosity: Object.values(next).some((x) => x.trim() !== '') ? next : undefined });
  };
  const errs = componentMaterialErrors(row, '');
  const e = (k: FieldKey) => errs.find((x) => x.key === k)?.message ?? null;
  const input = (k: keyof PolymerViscosityFields, label: string, placeholder: string, numeric = true) => (
    <input type="text" inputMode={numeric ? 'decimal' : undefined} aria-label={`${row.name} ${label}`} placeholder={placeholder} value={v[k]} onChange={(ev) => set({ [k]: ev.target.value })} />
  );
  return (
    <div className="comp-fields">
      <strong>溶液黏度的材料數值（選填：有文獻值才填）</strong>
      <small className="auto-note">程式不內建任何 Mark–Houwink 的 K、a；沒填就不算相關結果（本質黏度［η］、含溶劑效應、濃溶液黏度），結果頁那幾列不顯示。濃度 c 由配方用量直接算（聚合物質量 ÷ 溶液體積）。</small>
      <div className="form-row-inline">
        {input('mhK', 'Mark–Houwink 的 K（cm³/g）', 'K（cm³/g）')}
        {input('mhA', 'Mark–Houwink 的 a', 'a')}
        {input('mhSource', 'K、a 的來源', '來源（必填）', false)}
        {input('mhSolvent', 'K、a 的溶劑', '溶劑', false)}
        {input('mhTemperature', 'K、a 的溫度（°C）', '溫度（°C）')}
      </div>
      <FieldNote k="mhK" error={e('mhK')} />
      <FieldNote k="mhA" error={e('mhA')} />
      <div className="form-row-inline">
        {input('b', '含溶劑效應的 B（書式 9.38）', 'B')}
        {input('concK', '濃溶液的 K（書式 16.21）', '濃溶液 K')}
      </div>
      <FieldNote k="sfB" error={e('sfB')} />
      <FieldNote k="concK" error={e('concK')} />
    </div>
  );
}

/** 溶劑成分進階區：Andrade 參數（任務 P8-16：從分析設定移過來；選填） */
function AndradeFieldsBox({ row, onPatch }: { row: Row; onPatch: (patch: Partial<Row>) => void }) {
  const f: AndradeFields = row.andrade ?? emptyAndrade;
  const set = (patch: Partial<AndradeFields>) => {
    const next = { ...f, ...patch };
    onPatch({ andrade: next.mode === 'none' ? undefined : next });
  };
  const errs = componentMaterialErrors(row, '');
  const e = (k: FieldKey) => errs.find((x) => x.key === k)?.message ?? null;
  const input = (k: keyof AndradeFields, label: string) => (
    <input type="text" inputMode="decimal" aria-label={`${row.name} ${label}`} placeholder={label} value={f[k]} onChange={(ev) => set({ [k]: ev.target.value })} />
  );
  return (
    <div className="comp-fields">
      <strong>溶劑黏度的 Andrade 參數（選填：有文獻值才填）</strong>
      <small className="auto-note">溶液物性一律以 25 °C 計算。溶劑資料表的黏度不是 25 °C 時，填這裡才會換算到 25 °C；書只給「多數溶劑 Eη 在 7–14 kJ/mol」這個範圍，不當預設值。</small>
      <select aria-label={`${row.name} 的 Andrade 參數輸入方式`} value={f.mode} onChange={(ev) => set({ mode: ev.target.value as AndradeFields['mode'] })}>
        <option value="none">不輸入</option>
        <option value="be">B（mPa·s）與 Eη（kJ/mol）</option>
        <option value="points">兩個溫度的黏度</option>
      </select>
      {f.mode === 'be' && (
        <div className="form-row-inline">
          {input('b', 'B（mPa·s）')}
          {input('e', 'Eη（kJ/mol）')}
          <FieldNote k="andradeB" error={e('andradeB')} />
          <FieldNote k="andradeE" error={e('andradeE')} />
        </div>
      )}
      {f.mode === 'points' && (
        <div className="form-row-inline">
          {input('t1', '溫度 1（°C）')}
          {input('v1', '黏度 1（mPa·s）')}
          {input('t2', '溫度 2（°C）')}
          {input('v2', '黏度 2（mPa·s）')}
          <FieldNote k="andradeT" error={e('andradeT')} />
          <FieldNote k="andradeEta" error={e('andradeEta')} />
        </div>
      )}
    </div>
  );
}
