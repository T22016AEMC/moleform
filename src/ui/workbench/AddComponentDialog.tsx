// 「加入成分」彈窗（任務 018，D45）：貼 SMILES、從資料庫搜尋、用 Ketcher 畫、匯入 MOL／SDF（任務 P8-5 併入原「分子工具」），擇一。
// 任務 P8-5：結構可用就有「存進資料庫」（預覽、名稱必填、不需分子量）；顯示並可複製 canonical SMILES、下載 MOL／SDF。
// 結構通過驗證（任務 010）後顯示 2D 預覽；含連接點 * 時直接設定 Mn 或 DP（任務 015）。
// 不顯示分子量、官能基數量與當量（D09）；不使用瀏覽器對話框。
import { useEffect, useMemo, useRef, useState } from 'react';
import type { BackboneTemplateRow } from '../../core/data/backboneTemplates';
import { LIQUID_CATEGORIES, SOLID_CATEGORIES } from '../../core/formulation/types';
import { searchCompounds } from '../../core/library/library';
import type { Compound } from '../../core/library/types';
import type { RepeatUnitAnalysis } from '../../core/polymer/types';
import type { StructureValidation } from '../../core/structure/validate';
import { analyzeRepeatUnitInWorker, validateInput } from '../../worker/client';
import type { Row } from '../formulation/model';
import { densitySourceText } from '../../core/data/solventOptions';
import { createIndexedDbStorage } from '../library/storage';
import { analysisKey, applyBackboneTemplate, specFromEdit, templateCardVisible, type PolymerEdit } from '../polymer/model';
import { BackboneTemplatePicker, PolymerFields } from '../polymer/PolymerFields';
import { UnitDrawPanel } from '../polymer/UnitDrawPanel';
import { StarHelp } from '../polymer/StarHelp';
import { STAR_FIGURE_NOTE } from '../polymer/starText';
import { useUnitDrawing } from '../polymer/useUnitDrawing';
import { LibrarySavePanel } from './LibrarySavePanel';
import { StructureExportTools, StructureFileImport } from './StructureFileTools';
import { bundledSolventOptions } from './solvents';
import { KetcherPane } from './KetcherPane';
import { Modal } from './Modal';
import {
  candidateFromCompound,
  candidateFromSolvent,
  candidateFromValidation,
  drawSource,
  initialForm,
  isPolymerSmiles,
  libraryInputFromRow,
  librarySaveProblem,
  rowFromCandidate,
  type AddForm,
  type Candidate,
} from './model';
import { StructureImage } from './StructureImage';
import { saveCompoundToLibrary } from './libraryBridge';

type Method = 'smiles' | 'library' | 'ketcher' | 'file' | 'solvent';
const METHODS: [Method, string][] = [
  ['smiles', '貼 SMILES'],
  ['library', '從資料庫搜尋'],
  ['ketcher', '用 Ketcher 畫'],
  ['file', '匯入 MOL／SDF'],
];
/** Liquid 區多一個方式：從溶劑資料表選取（帶入結構與密度，D72；任務 P8-1） */
const SOLVENT_METHOD: [Method, string] = ['solvent', '從溶劑資料表選取'];
const VALIDATE_DELAY_MS = 300;

interface Props {
  area: 'solid' | 'liquid';
  /** 目前配方的成分數（預設名稱「成分 N」用） */
  existingCount: number;
  onAdd: (row: Row) => void;
  onClose: () => void;
  /** 從資料庫按「加入配方」時預先選好的那一筆（任務 P8-5） */
  initialCompound?: Compound;
  /** 從資料庫「溶劑」分頁按「加入配方」時預先選好的溶劑（Liquid 區，任務 P8-28） */
  initialSolventId?: string;
  /**
   * 用途（任務 P8-6 補充）：formulation＝加入配方（預設）；library＝從資料庫頁「＋新增結構」開啟，
   * 輸入方式與聚合物、共聚物設定相同，最後按「存進資料庫」，不加入配方。名稱必填，分子量可留空。
   */
  purpose?: 'formulation' | 'library';
  /** library 用途存好之後（名稱） */
  onSaved?: (name: string) => void;
}

const firstError = (v: StructureValidation) => v.problems.find((p) => p.level === 'error')?.message ?? '這不是可用的結構，無法加入';

export function AddComponentDialog({ area, existingCount, onAdd, onClose, initialCompound, initialSolventId, purpose = 'formulation', onSaved }: Props) {
  const forLibrary = purpose === 'library';
  const categories: readonly string[] = area === 'solid' ? SOLID_CATEGORIES : LIQUID_CATEGORIES;
  const defaultCategory = area === 'solid' ? 'Small Molecule' : 'Solvent';
  const [method, setMethod] = useState<Method>(initialCompound ? 'library' : initialSolventId && area === 'liquid' ? 'solvent' : 'smiles');

  // 三種方式各自保留自己的結果，切換時不清掉
  const [smilesText, setSmilesText] = useState('');
  const [smilesView, setSmilesView] = useState<{ validation: StructureValidation | null; busy: boolean; failed: boolean }>({ validation: null, busy: false, failed: false });
  const [compounds, setCompounds] = useState<Compound[] | null>(null);
  const [libraryNote, setLibraryNote] = useState('');
  const [query, setQuery] = useState('');
  const [picked, setPicked] = useState<Compound | null>(initialCompound ?? null);
  const [ketcher, setKetcher] = useState<StructureValidation | null>(null);
  const [fileView, setFileView] = useState<StructureValidation | null>(null);
  // 從溶劑資料表選取（只有 Liquid 區）：選了溶劑後以它的 SMILES 走同一套結構驗證
  const solventChoices = useMemo(() => bundledSolventOptions(), []);
  const [solventId, setSolventId] = useState(area === 'liquid' ? (initialSolventId ?? '') : '');
  const [solventView, setSolventView] = useState<StructureValidation | null>(null);
  const pickedSolvent = solventChoices.find((o) => o.id === solventId) ?? null;
  useEffect(() => {
    setSolventView(null);
    if (!pickedSolvent) return;
    let cancelled = false;
    void validateInput(pickedSolvent.smiles).then((outcome) => {
      if (!cancelled && outcome.ok) setSolventView(outcome.result);
    });
    return () => {
      cancelled = true;
    };
  }, [pickedSolvent]);
  const [ketcherDirty, setKetcherDirty] = useState(false);
  // 共聚物單元用 Ketcher 畫：借用本彈窗唯一的 Ketcher（畫單元時暫時卸下主結構的 Ketcher，之後以最近一次的結構還原）
  const [mainUnverified, setMainUnverified] = useState(false); // 主結構的畫布有尚未驗證的筆畫
  const [lastCanvas, setLastCanvas] = useState<string | undefined>(undefined); // 畫布最近一次匯出的 Molfile（借用後用來還原，即使驗證沒通過）
  const draw = useUnitDrawing(mainUnverified);
  // 離開「用 Ketcher 畫」方式後，下次回來是空白畫布（和原本一樣）；只有借用 Ketcher 畫單元時才需要還原
  useEffect(() => {
    if (method !== 'ketcher') setLastCanvas(undefined);
  }, [method]);

  const [form, setForm] = useState<AddForm>(() => initialForm(null, existingCount, defaultCategory));
  const [nameTouched, setNameTouched] = useState(false);
  const [analysis, setAnalysis] = useState<{ key: string; value: RepeatUnitAnalysis | null } | null>(null);
  const [confirmClose, setConfirmClose] = useState(false);

  // ---- 貼 SMILES：輸入後稍等再驗證 ----
  useEffect(() => {
    if (smilesText.trim() === '') {
      setSmilesView({ validation: null, busy: false, failed: false });
      return;
    }
    setSmilesView((v) => ({ ...v, busy: true }));
    let cancelled = false;
    const timer = setTimeout(() => {
      void validateInput(smilesText).then((outcome) => {
        if (!cancelled) setSmilesView({ validation: outcome.ok ? outcome.result : null, busy: false, failed: !outcome.ok });
      });
    }, VALIDATE_DELAY_MS);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [smilesText]);

  // ---- 從化合物庫：切到該方式時才讀取（只讀，不修改它） ----
  useEffect(() => {
    if (method !== 'library' || compounds !== null) return;
    let cancelled = false;
    void createIndexedDbStorage()
      .loadAll()
      .then((loaded) => {
        if (cancelled) return;
        setCompounds(loaded.ok ? loaded.value : []);
        if (!loaded.ok) setLibraryNote('無法讀取「資料庫」（瀏覽器儲存不可用）');
      });
    return () => {
      cancelled = true;
    };
  }, [method, compounds]);

  const shownCompounds = useMemo(() => (compounds ? searchCompounds(compounds, query) : []), [compounds, query]);

  const candidate: Candidate | null =
    method === 'smiles'
      ? candidateFromValidation(smilesView.validation)
      : method === 'library'
        ? picked
          ? candidateFromCompound(picked)
          : null
        : method === 'solvent'
          ? pickedSolvent
            ? candidateFromSolvent(solventView, pickedSolvent, densitySourceText(pickedSolvent))
            : null
          : method === 'file'
            ? candidateFromValidation(fileView)
            : candidateFromValidation(ketcher);
  const candidateKey = candidate ? `${method}|${candidate.canonicalSmiles}|${candidate.compoundId ?? ''}` : '';
  const polymer = candidate ? isPolymerSmiles(candidate.canonicalSmiles) : false;

  // 骨架範本（任務 023，D51）：結構換成範本的單元時，保留範本填好的聚合物設定
  const templatePending = useRef<{ key: string; edit: PolymerEdit } | null>(null);
  const [templateError, setTemplateError] = useState('');
  function applyTemplate(tpl: BackboneTemplateRow) {
    setTemplateError('');
    const edit = applyBackboneTemplate(form.polymerEdit, tpl);
    void validateInput(tpl.unitSmiles).then((outcome) => {
      const next = outcome.ok ? candidateFromValidation(outcome.result) : null;
      if (!outcome.ok || !next) {
        setTemplateError('無法套用這個範本（結構驗證未完成），請稍後再試。');
        return;
      }
      // 與使用者自己貼上同樣的 SMILES 完全相同：切到「貼 SMILES」，結構經同一套驗證
      templatePending.current = { key: `smiles|${next.canonicalSmiles}|`, edit };
      setMethod('smiles');
      setSmilesText(tpl.unitSmiles);
      setSmilesView({ validation: outcome.result, busy: false, failed: false });
      setForm((f) => ({ ...f, polymerEdit: edit }));
    });
  }

  // 結構改變：名稱（沒改過才換）與 Mn／DP 重設
  useEffect(() => {
    // 剛選了骨架範本：結構換成範本的單元後，保留範本填好的端基與分子量欄位（只在結構正是範本的單元時）
    const pending = templatePending.current;
    templatePending.current = null;
    setForm((f) => {
      const fresh = initialForm(candidate, existingCount, f.category);
      // 存進資料庫：名稱必填，不給「成分 N」這種預設名稱
      const freshName = forLibrary ? candidate?.name ?? '' : fresh.name;
      return { ...f, name: nameTouched && !candidate?.name ? f.name : freshName, polymerEdit: pending && pending.key === candidateKey ? pending.edit : fresh.polymerEdit };
    });
    // 只在結構（candidateKey）改變時重設
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [candidateKey]);

  // 聚合物：分析重複單元（不顯示 M_unit，D09）
  const polymerSmiles = polymer && candidate ? candidate.canonicalSmiles : '';
  const polymerSpec = polymerSmiles ? specFromEdit(form.polymerEdit, polymerSmiles) : null;
  const polymerKey = polymerSmiles ? analysisKey(polymerSmiles, polymerSpec) : '';
  useEffect(() => {
    if (!polymerSmiles) return;
    let cancelled = false;
    void analyzeRepeatUnitInWorker(polymerSmiles, polymerSpec).then((value) => {
      if (!cancelled) setAnalysis({ key: polymerKey, value });
    });
    return () => {
      cancelled = true;
    };
    // polymerSpec 的內容由 polymerKey 決定
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [polymerKey]);
  const currentAnalysis = analysis?.key === polymerKey ? analysis.value : null;

  function requestClose() {
    if (((method === 'ketcher' && ketcherDirty && ketcher !== null) || draw.dirty) && !confirmClose) {
      setConfirmClose(true);
      return;
    }
    onClose();
  }

  function submit() {
    if (!candidate) return;
    onAdd(rowFromCandidate(area, candidate, form, existingCount));
    onClose();
  }

  // ---- 存進資料庫（library 用途）：名稱必填、分子量可留空；同結構已存在時先問 ----
  const [libDuplicate, setLibDuplicate] = useState<string | null>(null);
  const [libError, setLibError] = useState('');
  const [libSaving, setLibSaving] = useState(false);
  const libRow = candidate ? { name: form.name, canonicalSmiles: candidate.canonicalSmiles, molfile: candidate.molfile, polymerEdit: polymer ? form.polymerEdit : undefined } : null;
  const libProblem = libRow ? librarySaveProblem(libRow) : '還沒有可存的結構';
  async function saveToLibrary(force = false) {
    if (!libRow || libProblem) return;
    setLibSaving(true);
    try {
      const outcome = await saveCompoundToLibrary(libraryInputFromRow({ ...libRow, name: libRow.name.trim() }), { force });
      if (outcome.kind === 'duplicate') {
        setLibDuplicate(outcome.names);
        return;
      }
      if (outcome.kind === 'saved') {
        onSaved?.(outcome.name);
        onClose();
      } else setLibError(outcome.message);
    } finally {
      setLibSaving(false);
    }
  }

  const previewValidation = method === 'smiles' ? smilesView.validation : method === 'ketcher' ? ketcher : method === 'file' ? fileView : null;
  const problems = previewValidation?.problems ?? [];

  return (
    <Modal title={forLibrary ? '新增結構（存進資料庫）' : `加入成分（${area === 'solid' ? 'Solid' : 'Liquid'}）`} onRequestClose={requestClose}>
      <div className="modal-tabs" role="tablist" aria-label="加入方式">
        {(forLibrary ? METHODS.filter(([id]) => id !== 'library') : area === 'liquid' ? [...METHODS, SOLVENT_METHOD] : METHODS).map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={method === id} aria-pressed={method === id} onClick={() => setMethod(id)}>
            {label}
          </button>
        ))}
      </div>

      {method === 'smiles' && (
        <div className="modal-section">
          <label htmlFor="add-smiles">SMILES</label>
          <input id="add-smiles" type="text" value={smilesText} spellCheck={false} autoComplete="off" placeholder="例如 CCO" onChange={(e) => setSmilesText(e.target.value)} />
          {smilesView.busy && <small role="status">驗證中…</small>}
          {smilesView.failed && <p className="error" role="alert">結構驗證未完成，請稍後再試</p>}
          <StarHelp onPick={setSmilesText} />
        </div>
      )}

      {method === 'solvent' && (
        <div className="modal-section">
          <label htmlFor="add-solvent">溶劑（溶劑資料表）</label>
          <select id="add-solvent" value={solventId} onChange={(e) => setSolventId(e.target.value)}>
            <option value="">請選擇溶劑</option>
            {solventChoices.map((o) => (
              <option key={o.id} value={o.id}>
                {o.nameZh || o.nameEn}（{o.nameEn}）
              </option>
            ))}
          </select>
          {pickedSolvent && (
            <small role="status">
              {pickedSolvent.density
                ? `帶入密度 ${pickedSolvent.density.value} g/cm³${pickedSolvent.density.temperatureC === null ? '' : `（${pickedSolvent.density.temperatureC} °C）`}，資料表列為待使用者審；加入後仍可自行修改。`
                : '資料表沒有這個溶劑的密度，加入後請自行填入密度，否則 vol% 無法換算。'}
            </small>
          )}
        </div>
      )}

      {method === 'file' && (
        <div className="modal-section">
          <StructureFileImport onStructure={setFileView} />
        </div>
      )}

      {method === 'library' && (
        <div className="modal-section">
          <label htmlFor="add-library-search">搜尋（名稱或 SMILES）</label>
          <input id="add-library-search" type="search" value={query} autoComplete="off" onChange={(e) => setQuery(e.target.value)} />
          {libraryNote && <p className="error" role="alert">{libraryNote}</p>}
          {compounds === null ? (
            <small role="status">讀取中…</small>
          ) : compounds.length === 0 ? (
            <p className="library-empty">「資料庫」還沒有資料。</p>
          ) : shownCompounds.length === 0 ? (
            <p className="library-empty">沒有符合「{query}」的化合物。</p>
          ) : (
            <ul className="modal-pick-list" aria-label="化合物清單">
              {shownCompounds.map((c) => (
                <li key={c.id}>
                  <button type="button" className={picked?.id === c.id ? 'is-picked' : ''} aria-pressed={picked?.id === c.id} onClick={() => setPicked(c)}>
                    <StructureImage label={`${c.name} 的結構`} source={drawSource(c)} width={72} height={48} polymer={isPolymerSmiles(c.canonicalSmiles)} />
                    <span className="modal-pick-name">{c.name}</span>
                    {isPolymerSmiles(c.canonicalSmiles) && <span className="polymer-tag">{(c.polymer?.units ?? c.polymerSetup?.units ?? []).length > 1 ? '共聚物' : '聚合物'}</span>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {method === 'ketcher' && !draw.target && (
        <div className="modal-section">
          <p>在下方畫結構；畫好後會自動驗證，通過後可在下面加入。</p>
          <KetcherPane initialInput={lastCanvas ?? (ketcher?.valid ? ketcher.molblock : undefined)} onStructure={setKetcher} onDirtyChange={setKetcherDirty} onUnverifiedChange={setMainUnverified} onExported={setLastCanvas} />
        </div>
      )}
      {(draw.target || draw.pending) && (
        <div className="modal-section">
          <UnitDrawPanel draw={draw} edit={form.polymerEdit} onEditChange={(polymerEdit) => setForm((f) => ({ ...f, polymerEdit }))} />
        </div>
      )}

      {/* 驗證訊息與 2D 預覽 */}
      <div className="modal-section modal-preview" aria-live="polite">
        {candidate ? (
          <>
            <StructureImage label="結構預覽" source={drawSource(candidate)} width={240} height={160} polymer={polymer} />
            <div>
              <p className="modal-ok">結構可用{polymer ? '（聚合物的重複單元）' : ''}。</p>
              {polymer && <small className="star-figure-note">{STAR_FIGURE_NOTE}</small>}
              {problems.map((p) => (
                <p key={p.code + p.message} className="structure-notice" role="status">{p.message}</p>
              ))}
              <StructureExportTools smiles={candidate.canonicalSmiles} molblock={candidate.molfile} />
            </div>
          </>
        ) : method === 'smiles' && smilesView.validation && !smilesView.validation.valid ? (
          <p className="error" role="alert">{smilesView.validation.empty ? '請輸入結構' : firstError(smilesView.validation)}</p>
        ) : method === 'ketcher' && ketcher && !ketcher.valid && !ketcher.empty ? (
          <p className="error" role="alert">{firstError(ketcher)}</p>
        ) : method === 'file' && fileView && !fileView.valid ? (
          <p className="error" role="alert">{firstError(fileView)}</p>
        ) : (
          <p className="structure-placeholder">{method === 'library' ? '請從清單選一個化合物。' : method === 'solvent' ? '請從清單選一個溶劑。' : '還沒有可用的結構。'}</p>
        )}
      </div>

      {/* 結構尚未輸入時，也能從骨架範本填入（任務 024 後續）；輸入一般小分子後隱藏（任務 025）；含連接點時選單在下方的聚合物設定裡 */}
      {templateCardVisible(candidate?.canonicalSmiles ?? '') && !polymer && (
        <div className="modal-section">
          <BackboneTemplatePicker idPrefix="add-polymer-empty" edit={form.polymerEdit} firstSmiles={candidate?.canonicalSmiles ?? ''} onApply={applyTemplate} />
          {templateError && <p className="form-error" role="alert">{templateError}</p>}
        </div>
      )}

      {candidate && (
        <div className="modal-section modal-form">
          <div className="modal-form-row">
            <div className="field">
              <label htmlFor="add-name">{forLibrary ? '名稱（必填）' : '名稱'}</label>
              <input
                id="add-name"
                type="text"
                maxLength={100}
                value={form.name}
                autoComplete="off"
                onChange={(e) => {
                  setNameTouched(true);
                  setForm((f) => ({ ...f, name: e.target.value }));
                }}
              />
            </div>
            {!forLibrary && <div className="field">
              <label htmlFor="add-category">分類</label>
              <select id="add-category" value={form.category} onChange={(e) => setForm((f) => ({ ...f, category: e.target.value }))}>
                {categories.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>}
          </div>

          {polymer && (
            <div className="polymer-row">
              <span className="field-label">{forLibrary ? '聚合物（Mw、Mn、DP 可留空，加入配方時再填；可加單元成為共聚物）' : '聚合物（Mw、Mn、DP 擇一；可加單元成為共聚物）'}</span>
              {currentAnalysis?.ok === false && <p className="form-error" role="alert">{currentAnalysis.problem.message}</p>}
              {templateError && <p className="form-error" role="alert">{templateError}</p>}
              <PolymerFields idPrefix="add-polymer" edit={form.polymerEdit} onChange={(polymerEdit) => setForm((f) => ({ ...f, polymerEdit }))} analysis={currentAnalysis} firstSmiles={polymerSmiles} onDrawUnit={draw.request} onApplyTemplate={applyTemplate} />
            </div>
          )}

        </div>
      )}

      {candidate && !forLibrary && <LibrarySavePanel row={{ name: form.name, canonicalSmiles: candidate.canonicalSmiles, molfile: candidate.molfile, polymerEdit: polymer ? form.polymerEdit : undefined }} />}

      {confirmClose && (
        <div className="structure-notice" role="alertdialog" aria-label="放棄修改確認">
          <p>Ketcher 裡有尚未加入的結構，確定要關閉嗎？</p>
          <div className="library-row-actions">
            <button type="button" className="library-danger" onClick={onClose}>放棄並關閉</button>
            <button type="button" onClick={() => setConfirmClose(false)}>繼續編輯</button>
          </div>
        </div>
      )}

      {forLibrary && candidate && libProblem && <p className="form-warning" role="status">{libProblem}</p>}
      {forLibrary && libDuplicate && (
        <div className="structure-notice" role="alertdialog" aria-label="重複結構確認">
          <p>資料庫已有相同結構：{libDuplicate}。仍要另存一筆嗎？</p>
          <div className="library-row-actions">
            <button type="button" onClick={() => { setLibDuplicate(null); void saveToLibrary(true); }}>仍要存</button>
            <button type="button" className="secondary" onClick={() => setLibDuplicate(null)}>不存</button>
          </div>
        </div>
      )}
      {forLibrary && libError && <p className="form-error" role="alert">無法存進資料庫：{libError}</p>}

      <div className="modal-actions">
        {forLibrary ? (
          <button type="button" disabled={!candidate || libProblem !== null || libSaving} onClick={() => void saveToLibrary()}>存進資料庫</button>
        ) : (
          <button type="button" disabled={!candidate} onClick={submit}>加入配方</button>
        )}
        <button type="button" className="secondary" onClick={requestClose}>取消</button>
      </div>
    </Modal>
  );
}
