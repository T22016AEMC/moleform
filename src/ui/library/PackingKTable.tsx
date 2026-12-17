// 資料庫「堆積係數 k」分頁（任務 P8-28 第 10 點）：只能查看，不能編輯。資料直接讀 packing_coefficient_k.csv 與結構附表。
import { useMemo, useState } from 'react';
import { filterPackingK, packingKTableRows } from '../../core/data/databaseTables';
import { StructureImage } from '../workbench/StructureImage';

export function PackingKTable() {
  const all = useMemo(() => packingKTableRows(), []);
  const [query, setQuery] = useState('');
  const shown = useMemo(() => filterPackingK(all, query), [all, query]);
  return (
    <section className="card compound-library" aria-labelledby="packing-table-title">
      <h2 id="packing-table-title">堆積係數 k 表</h2>
      <p>只能查看，不能在這裡修改。k ＝ Vω／V（無單位）；結構取自附表，留空的表示結構有疑義，不畫圖。</p>
      <div className="library-tools">
        <label htmlFor="packing-search">搜尋</label>
        <input id="packing-search" type="search" value={query} autoComplete="off" placeholder="聚合物名稱" onChange={(e) => setQuery(e.target.value)} />
      </div>
      <small role="status">
        顯示 {shown.length}／{all.length} 筆
      </small>
      {shown.length === 0 ? (
        <p className="library-empty">沒有符合「{query}」的聚合物。</p>
      ) : (
        <ul className="library-list" aria-label="堆積係數 k 清單">
          {shown.map(({ row, smiles, smilesNote }) => (
            <li key={row.id} className="library-item">
              {smiles ? <StructureImage label={`${row.name} 的結構`} source={smiles} width={96} height={64} polymer /> : <div className="structure-image structure-image-empty" style={{ width: 96, height: 64 }}><small>無結構</small></div>}
              <div className="library-item-main">
                <strong className="library-name">{row.name}</strong>
                <small>{row.category}</small>
                <dl className="db-values">
                  <div>
                    <dt>k</dt>
                    <dd>{row.packingKText}</dd>
                  </div>
                  <div>
                    <dt>Tg（表內）</dt>
                    <dd>{row.tgText}</dd>
                  </div>
                </dl>
                <small>出處：{row.source}</small>
                {smiles === '' && smilesNote && <small>結構：{smilesNote}</small>}
                {row.notes && <small>備註：{row.notes}</small>}
                <small className="db-status db-pending">審核狀態：{row.audit}</small>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
