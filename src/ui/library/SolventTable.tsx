// 資料庫「溶劑」分頁（任務 P8-28 第 9 點）：只能查看，不能編輯。每個溶劑一列；點一列展開完整欄位與出處。
// 資料直接讀 solvents.csv（不複製、不改值）；審核功能（改 pending／approved）不在本卡。
import { useMemo, useState } from 'react';
import { bundledTexts, loadTables } from '../../core/data/load';
import { WATER_MISCIBILITY_TEXT, filterSolvents, solventReviewText, solventSummaries, solventValueText, type SolventSummary } from '../../core/data/databaseTables';
import { StructureImage } from '../workbench/StructureImage';

let cached: SolventSummary[] | null = null;
export function bundledSolventSummaries(): SolventSummary[] {
  if (cached === null) cached = solventSummaries(loadTables(bundledTexts).tables.solvents.rows);
  return cached;
}

const SHOWN: [string, (s: SolventSummary) => string][] = [
  ['沸點', (s) => solventValueText(s.boilingPoint)],
  ['密度', (s) => solventValueText(s.density)],
  ['黏度', (s) => solventValueText(s.viscosity)],
  ['表面張力', (s) => solventValueText(s.surfaceTension)],
  ['δD', (s) => solventValueText(s.hspD)],
  ['δP', (s) => solventValueText(s.hspP)],
  ['δH', (s) => solventValueText(s.hspH)],
  ['與水互溶', (s) => (s.waterMiscibility === null ? '—' : WATER_MISCIBILITY_TEXT[s.waterMiscibility])],
];

export function SolventTable({ onAddToFormulation }: { onAddToFormulation: (solventId: string) => void }) {
  const all = useMemo(() => bundledSolventSummaries(), []);
  const [query, setQuery] = useState('');
  const [pendingOnly, setPendingOnly] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const shown = useMemo(() => filterSolvents(all, query, pendingOnly), [all, query, pendingOnly]);
  return (
    <section className="card compound-library" aria-labelledby="solvent-table-title">
      <h2 id="solvent-table-title">溶劑資料表</h2>
      <p>只能查看，不能在這裡修改。每個性質顯示最接近 25 °C 的一筆；點一列看完整欄位與出處。「待審」是資料表的審核狀態，尚未由使用者核對。</p>
      <div className="library-tools">
        <label htmlFor="solvent-search">搜尋</label>
        <input id="solvent-search" type="search" value={query} autoComplete="off" placeholder="名稱或 CAS" onChange={(e) => setQuery(e.target.value)} />
        <label className="check">
          <input type="checkbox" checked={pendingOnly} onChange={(e) => setPendingOnly(e.target.checked)} />
          只看待審
        </label>
      </div>
      <small role="status">
        顯示 {shown.length}／{all.length} 個溶劑
      </small>
      {shown.length === 0 ? (
        <p className="library-empty">沒有符合的溶劑。</p>
      ) : (
        <ul className="library-list" aria-label="溶劑清單">
          {shown.map((s) => (
            <li key={s.id} className="library-item solvent-item">
              <StructureImage label={`${s.nameZh || s.nameEn} 的結構`} source={s.smiles} width={96} height={64} />
              <div className="library-item-main">
                <strong className="library-name">{s.nameZh || s.nameEn}</strong>
                <small>{s.nameEn}　{s.cas}</small>
                <dl className="db-values">
                  {SHOWN.map(([label, text]) => (
                    <div key={label}>
                      <dt>{label}</dt>
                      <dd>{text(s)}</dd>
                    </div>
                  ))}
                </dl>
                <small className={s.pendingCount > 0 ? 'db-status db-pending' : 'db-status'}>審核狀態：{solventReviewText(s)}</small>
              </div>
              <div className="library-row-actions">
                <button type="button" onClick={() => onAddToFormulation(s.id)}>加入配方</button>
                <button type="button" className="secondary" aria-expanded={openId === s.id} onClick={() => setOpenId(openId === s.id ? null : s.id)}>
                  {openId === s.id ? '收起' : '完整欄位與出處'}
                </button>
              </div>
              {openId === s.id && (
                <div className="db-detail">
                  <small>SMILES：<code>{s.smiles}</code></small>
                  <ul className="db-rows">
                    {s.rows.map((r, i) => (
                      <li key={i}>
                        <strong>{r.property}</strong>　{r.value === null ? '（空）' : `${r.value} ${r.unit}`}
                        {r.temperature_c === null ? '' : `（${r.temperature_c} °C）`}　［{r.review_status === 'pending' ? '待審' : '已審核'}］
                        <br />
                        <small>
                          類型：{r.source_type}；出處：{r.source}
                          {r.source_detail && `；細節：${r.source_detail}`}
                          {r.source_original && `；原文：${r.source_original}`}
                          {r.notes && `；備註：${r.notes}`}
                        </small>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
