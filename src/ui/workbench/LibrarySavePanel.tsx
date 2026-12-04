// 「存進資料庫」（任務 P8-5）：新增或編輯成分時，結構可用就能存；存之前顯示預覽（名稱、結構圖、聚合物單元與比例），名稱必填。
// 分子量、PDI 不必填（加回配方時再填）；共聚物存成一筆（所有單元與比例在同一筆裡）。資料只存在使用者自己的電腦（D23）。
import { useState } from 'react';
import type { Row } from '../formulation/model';
import { hasMolecularWeightText, polymerLabel, specFromEdit } from '../polymer/model';
import { saveCompoundToLibrary } from './libraryBridge';
import { drawSource, isPolymerSmiles, libraryInputFromRow, librarySaveProblem } from './model';
import { StructureImage } from './StructureImage';
import '../results/results.css';

type Target = Pick<Row, 'name' | 'canonicalSmiles' | 'molfile' | 'polymerEdit'>;

/** 預覽用的單元清單：第一種單元是成分本身的結構，其餘依單元清單（比例文字照使用者輸入） */
export function previewUnits(row: Target): { smiles: string; fractionText: string }[] {
  if (!isPolymerSmiles(row.canonicalSmiles)) return [];
  const extras = row.polymerEdit?.extraUnits ?? [];
  if (extras.length === 0) return [{ smiles: row.canonicalSmiles, fractionText: '' }];
  return [{ smiles: row.canonicalSmiles, fractionText: row.polymerEdit?.firstFractionText ?? '' }, ...extras.map((u) => ({ smiles: u.smiles.trim(), fractionText: u.fractionText }))];
}

/** 預覽上的分子量說明：有填寫完整就顯示設定；沒填寫寫「加回配方時再填」 */
export function molecularWeightText(row: Target): string {
  if (!isPolymerSmiles(row.canonicalSmiles)) return '';
  const spec = row.polymerEdit ? specFromEdit(row.polymerEdit, row.canonicalSmiles) : null;
  if (spec) return polymerLabel(spec);
  if (row.polymerEdit && hasMolecularWeightText(row.polymerEdit)) return '分子量欄位的內容無效，存進資料庫時不存分子量（加回配方時再填）';
  return '未填分子量與 PDI（可以照樣存，加回配方時再填）';
}

export function LibrarySavePanel({ row }: { row: Target }) {
  const [open, setOpen] = useState(false);
  const [duplicate, setDuplicate] = useState<string | null>(null);
  const [message, setMessage] = useState<{ kind: 'info' | 'error'; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const problem = librarySaveProblem(row);
  const polymer = isPolymerSmiles(row.canonicalSmiles);
  const units = previewUnits(row);
  const basis = (row.polymerEdit?.fractionBasis ?? 'mol') === 'mol' ? 'mol%' : 'wt%';

  async function save(force = false) {
    if (problem) return;
    setSaving(true);
    try {
      const outcome = await saveCompoundToLibrary(libraryInputFromRow(row), { force });
      if (outcome.kind === 'duplicate') {
        setDuplicate(outcome.names);
        return;
      }
      setDuplicate(null);
      if (outcome.kind === 'saved') {
        setMessage({ kind: 'info', text: `已存進資料庫：「${outcome.name}」。到上方「資料庫」可以看到這一筆，也能從那裡加回配方。` });
        setOpen(false);
      } else setMessage({ kind: 'error', text: `無法存進資料庫：${outcome.message}` });
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="modal-section library-save-panel">
      <h3>資料庫</h3>
      {!open ? (
        <button
          type="button"
          onClick={() => {
            setOpen(true);
            setMessage(null);
          }}
        >
          存進資料庫
        </button>
      ) : (
        <div className="library-preview" role="group" aria-label="存進資料庫的預覽">
          <p>
            <strong>名稱：</strong>
            {row.name.trim() === '' ? <span className="form-error">（未填，名稱必填）</span> : row.name.trim()}
          </p>
          <div className="library-preview-units">
            {units.length > 1 ? (
              units.map((u, i) => (
                <figure key={i}>
                  {u.smiles !== '' ? <StructureImage label={`單元 ${i + 1} 的結構`} source={u.smiles} width={160} height={110} polymer /> : <span className="polymer-unit-blank" />}
                  <figcaption>
                    單元 {i + 1}、{u.fractionText.trim() || '—'} {basis}
                  </figcaption>
                </figure>
              ))
            ) : (
              <figure>
                <StructureImage label="要存的結構" source={drawSource(row)} width={200} height={130} polymer={polymer} />
                <figcaption>{polymer ? '聚合物的重複單元（* 是連接點）' : '小分子'}</figcaption>
              </figure>
            )}
          </div>
          {polymer && <p>{units.length > 1 ? `共聚物，${units.length} 種單元，存成一筆。` : '均聚物。'}{molecularWeightText(row)}</p>}
          {problem && (
            <p className="form-error" role="alert">
              {problem}
            </p>
          )}
          {duplicate !== null ? (
            <div className="library-duplicate" role="alertdialog" aria-label="重複結構確認">
              <p>資料庫已有相同結構：「{duplicate}」。仍要再存一筆嗎？</p>
              <div className="library-row-actions">
                <button type="button" onClick={() => void save(true)}>
                  仍要存入
                </button>
                <button type="button" className="secondary" onClick={() => setDuplicate(null)}>
                  不存
                </button>
              </div>
            </div>
          ) : (
            <div className="library-row-actions">
              <button type="button" disabled={problem !== null || saving} onClick={() => void save()}>
                確定存進資料庫
              </button>
              <button type="button" className="secondary" onClick={() => setOpen(false)}>
                取消
              </button>
            </div>
          )}
        </div>
      )}
      {message && (
        <p className={message.kind === 'error' ? 'error' : 'library-message'} role={message.kind === 'error' ? 'alert' : 'status'}>
          {message.text}
        </p>
      )}
    </div>
  );
}
