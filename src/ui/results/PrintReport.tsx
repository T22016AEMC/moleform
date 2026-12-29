// 列印用的報告（任務 P9-1）：按「匯出 PDF」時以 createPortal 掛到 document.body 的 .print-report，螢幕上不顯示（results 的 report.css）；
// 輸出完成後移除。內容完全來自 report.ts 的報告資料，不重新取位數。
import { createPortal } from 'react-dom';
import { useStructureDrawing } from '../workbench/StructureImage';
import { chunkDetailTable, type ReportComponent, type ReportData } from './report';
import './report.css';

export const STRUCTURE_W = 150;
export const STRUCTURE_H = 84;

/** 報告裡的一張結構圖：繪製中標 data-state="loading"（匯出流程等它變成 done），放棄後寫「無法繪圖」 */
function ReportStructure({ label, source, polymer, giveUp }: { label: string; source: string; polymer: boolean; giveUp: boolean }) {
  const state = useStructureDrawing({ source, width: STRUCTURE_W, height: STRUCTURE_H, polymer });
  if (state.kind === 'done' && state.drawn.svg) {
    return <div className="report-structure" data-state="done" role="img" aria-label={label} style={{ width: STRUCTURE_W, height: STRUCTURE_H }} dangerouslySetInnerHTML={{ __html: state.drawn.svg }} />;
  }
  const loading = state.kind === 'loading' && !giveUp;
  return (
    <div className="report-structure report-structure-empty" data-state={loading ? 'loading' : 'failed'} role="img" aria-label={label} style={{ width: STRUCTURE_W, height: STRUCTURE_H }}>
      <small>{loading ? '繪製中…' : '無法繪圖'}</small>
    </div>
  );
}

function ComponentStructure({ c, giveUp }: { c: ReportComponent; giveUp: boolean }) {
  if (c.units) {
    return (
      <div className="report-copolymer">
        {c.units.map((u, i) => (
          <figure key={i}>
            <ReportStructure label={`${c.name} 單元 ${i + 1} 的結構`} source={u.smiles} polymer giveUp={giveUp} />
            <figcaption>{u.ratioText}</figcaption>
          </figure>
        ))}
      </div>
    );
  }
  return <ReportStructure label={`${c.name} 的結構`} source={c.drawSource} polymer={c.polymer} giveUp={giveUp} />;
}

export function PrintReport({ report, giveUp }: { report: ReportData; giveUp: boolean }) {
  return createPortal(
    <div className="print-report" aria-hidden="true">
      <h1>{report.title}</h1>
      <dl className="report-meta">
        <dt>配方名稱</dt>
        <dd>{report.formulationName}</dd>
        <dt>分析時間</dt>
        <dd>{report.analyzedAt}</dd>
        <dt>程式版本</dt>
        <dd>{report.version}</dd>
      </dl>
      <p className="report-note">{report.note}</p>

      <h2>配方組成</h2>
      {report.composition.map((area) => (
        <table key={area.id} className="report-table report-composition">
          <caption>{area.title}</caption>
          <thead>
            <tr>
              <th scope="col">名稱</th>
              <th scope="col">結構圖</th>
              <th scope="col">SMILES</th>
              <th scope="col" className="report-amount">用量</th>
              <th scope="col">wt%（同一區內）</th>
            </tr>
          </thead>
          <tbody>
            {area.components.map((c, i) => (
              <tr key={i}>
                <th scope="row">
                  {c.name}
                  {c.mwText !== '' && <small className="report-sub">{c.mwText}</small>}
                </th>
                <td>
                  <ComponentStructure c={c} giveUp={giveUp} />
                </td>
                <td className="report-smiles">
                  {c.units ? c.units.map((u, j) => <div key={j}>{u.smiles}</div>) : c.smiles}
                </td>
                <td className="report-amount">{c.amountText}</td>
                <td>{c.wtText}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}

      <h2>分析條件</h2>
      <table className="report-table report-conditions">
        <tbody>
          {report.conditions.map((c) => (
            <tr key={c.label}>
              <th scope="row">{c.label}</th>
              <td>{c.value}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>配方物性</h2>
      {report.properties.map((s) => (
        <table key={s.id} className="report-table report-properties">
          <caption>{s.title}</caption>
          <thead>
            <tr>
              <th scope="col">物性</th>
              <th scope="col">數值</th>
              <th scope="col">方法</th>
            </tr>
          </thead>
          <tbody>
            {s.rows.map((r, i) => (
              <tr key={i}>
                <th scope="row">{r.label}</th>
                <td>
                  {r.text}
                  {r.subText && <small className="report-sub">{r.subText}</small>}
                </td>
                <td>{r.method}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}
      {report.missingLine !== '' && <p className="report-missing">{report.missingLine}</p>}

      <h2>成分明細</h2>
      {report.details.map((g) => (
        <section key={g.id} className="report-detail-group">
          <h3>{g.title}</h3>
          {g.tables.flatMap((t, ti) =>
            chunkDetailTable(t).map((part, pi) => (
              <table key={`${ti}-${pi}`} className="report-table report-detail">
                {t.title && <caption>{t.title}</caption>}
                <thead>
                  <tr>
                    <th scope="col">物性</th>
                    {part.cols.map((c) => (
                      <th key={c.id} scope="col">
                        {c.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {part.rows.map((r, ri) => (
                    <tr key={ri}>
                      <th scope="row">{r.label}</th>
                      {r.cells.map((c, ci) => (
                        <td key={ci}>{c.text}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            )),
          )}
        </section>
      ))}
    </div>,
    document.body,
  );
}
