// 原「分子工具」分頁的檔案功能，併入成分的新增與編輯（任務 P8-5）：匯入 MOL／SDF（多筆時選一筆）、
// 顯示並複製 canonical SMILES、下載 MOL／SDF。檔案只在瀏覽器內讀取與產生，不會上傳（D23）；不計算任何物性。
import { useRef, useState, type ChangeEvent } from 'react';
import { parseSdf, sdfRecordLabel, toSdf, type SdfRecord } from '../../core/structure/sdf';
import type { StructureValidation } from '../../core/structure/validate';
import { validateInput } from '../../worker/client';
import { downloadText } from '../download';

const MAX_FILE_BYTES = 10 * 1024 * 1024;

/** 「匯入 MOL／SDF」：選檔 → （多筆時選一筆）→ 交給 RDKit 驗證，結果交給呼叫端 */
export function StructureFileImport({ onStructure }: { onStructure: (validation: StructureValidation | null) => void }) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [records, setRecords] = useState<SdfRecord[] | null>(null);
  const [fileName, setFileName] = useState('');
  const [recordIndex, setRecordIndex] = useState(0);
  const [error, setError] = useState('');

  async function load(molblock: string) {
    const outcome = await validateInput(molblock);
    if (!outcome.ok) {
      setError('結構驗證未完成，請稍後再試。');
      onStructure(null);
      return;
    }
    onStructure(outcome.result);
  }

  async function onPick(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    setError('');
    setRecords(null);
    if (file.size > MAX_FILE_BYTES) {
      setError(`檔案太大（超過 ${MAX_FILE_BYTES / 1024 / 1024} MB），請改用較小的檔案。`);
      return;
    }
    let parsed: SdfRecord[];
    try {
      parsed = parseSdf(await file.text());
    } catch {
      setError('無法讀取這個檔案。');
      return;
    }
    if (!parsed.length) {
      setError('檔案中找不到結構。');
      return;
    }
    setFileName(file.name);
    setRecordIndex(0);
    if (parsed.length === 1) void load(parsed[0].molblock);
    else setRecords(parsed);
  }

  return (
    <div className="structure-actions">
      <input ref={fileInput} type="file" accept=".mol,.sdf,.sd" hidden onChange={(event) => void onPick(event)} />
      <button type="button" onClick={() => fileInput.current?.click()}>
        選擇 MOL／SDF 檔案
      </button>
      <small>檔案只在瀏覽器內讀取，不會上傳。</small>
      {fileName && !records && !error && <small role="status">已讀取「{fileName}」</small>}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {records && (
        <div className="record-picker">
          <p>
            「{fileName}」含有 {records.length} 筆結構，請選擇要載入的一筆：
          </p>
          <label htmlFor="add-sdf-record">結構</label>
          <select id="add-sdf-record" value={recordIndex} onChange={(event) => setRecordIndex(Number(event.target.value))}>
            {records.map((record, i) => (
              <option key={record.index} value={i}>
                {sdfRecordLabel(record)}
              </option>
            ))}
          </select>
          <button type="button" onClick={() => records[recordIndex] && void load(records[recordIndex].molblock)}>
            載入選取的結構
          </button>
        </div>
      )}
    </div>
  );
}

/** canonical SMILES（可複製）與下載 MOL／SDF；molblock 空白時只顯示 SMILES */
export function StructureExportTools({ smiles, molblock }: { smiles: string; molblock: string }) {
  const [copyMessage, setCopyMessage] = useState('');
  async function onCopy() {
    try {
      await navigator.clipboard.writeText(smiles);
      setCopyMessage('已複製');
    } catch {
      setCopyMessage('無法自動複製，請手動選取文字');
    }
    setTimeout(() => setCopyMessage(''), 2500);
  }
  const hasMol = molblock.trim() !== '';
  return (
    <div className="structure-output">
      <div className="smiles-output">
        <code aria-label="canonical SMILES">{smiles}</code>
        <button type="button" onClick={() => void onCopy()}>
          複製
        </button>
        {copyMessage && <small role="status">{copyMessage}</small>}
      </div>
      <small>canonical SMILES 由 RDKit 產生。</small>
      <div className="structure-actions">
        <button type="button" disabled={!hasMol} onClick={() => downloadText(molblock, 'moleform-structure.mol', 'chemical/x-mdl-molfile')}>
          下載 MOL
        </button>
        <button type="button" disabled={!hasMol} onClick={() => downloadText(toSdf(molblock), 'moleform-structure.sdf', 'chemical/x-mdl-sdfile')}>
          下載 SDF
        </button>
        <small>匯出為 Molfile V2000（2D 座標）。</small>
      </div>
    </div>
  );
}
