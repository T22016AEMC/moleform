// 優化頁 A「問題提示」（任務 P8-31 第 5、6 點）：讀上次分析時結果頁已算好的列，依規則列出需要處理的問題；每列有問題、依據（點了跳到結果頁那一列）、建議。
// 不另算任何物性；門檻是程式的經驗門檻（不是文獻依據）。
import { useMemo } from 'react';
import type { AnalysisSnapshot, AnalysisStatus } from '../results/analysis';
import type { ResultsPublished } from '../results/ResultsPage';
import { EMPIRICAL_NOTE, evaluateRules, NO_ISSUE_TEXT, THRESHOLDS } from './suggestions';
import './optimize.css';

interface Props {
  snapshot: AnalysisSnapshot | null;
  status: AnalysisStatus;
  published: ResultsPublished | null;
  /** 點「依據」：切到結果頁並捲到那一列；找不到時顯示原因 */
  onJump: (key: string) => void;
  jumpMessage: string | null;
}

export function Suggestions({ snapshot, status, published, onJump, jumpMessage }: Props) {
  const list = useMemo(() => {
    if (!snapshot || !published || !published.complete || published.runId !== snapshot.runId) return null;
    return evaluateRules({
      formula: published.formula,
      detail: published.detail,
      conversionText: snapshot.settings.conversionText,
      cureTempText: snapshot.settings.cureTempText,
      solidIds: new Set(snapshot.formulation.solid.components.map((c) => c.id)),
      polymerNames: Object.fromEntries(snapshot.formulation.solid.components.map((c) => [c.id, c.name.trim() || '（未命名）'])),
    });
  }, [snapshot, published]);
  return (
    <section className="card" aria-labelledby="suggest-title">
      <h2 id="suggest-title">問題提示</h2>
      <p className="settings-lead">
        依上次按「分析」時結果頁算好的數值，列出可能需要處理的問題。每一列的「依據」按下去會跳到結果頁那一列。
        門檻（當量比偏離 {THRESHOLDS.ratioDeviation * 100} %、RED {THRESHOLDS.redBoundary[0]}–{THRESHOLDS.redBoundary[1]}、硬化溫度離 Td 不到 {THRESHOLDS.tdMarginC} °C、± 超過值的 {THRESHOLDS.uncertaintyRatio * 100} %、估算的硬化後反應程度低於 {THRESHOLDS.conversionLowPct} %）是程式的經驗門檻，不是文獻依據。
      </p>
      {status === 'stale' && <p className="form-warning" role="status">配方在上次分析之後改過：下面是改之前的配方，請到配方頁重新分析。</p>}
      {snapshot === null ? (
        <p role="status">請先在配方頁按「分析」。</p>
      ) : list === null ? (
        <p role="status">結果頁還在計算，算完會出現提示…</p>
      ) : list.length === 0 ? (
        <p role="status" className="suggest-none">{NO_ISSUE_TEXT}</p>
      ) : (
        <div className="table-scroll">
          <table className="detail-table suggest-table">
            <thead>
              <tr>
                <th scope="col">規則</th>
                <th scope="col">問題</th>
                <th scope="col">依據（按了跳到結果頁）</th>
                <th scope="col">建議</th>
              </tr>
            </thead>
            <tbody>
              {list.map((s) => (
                <tr key={s.id} data-rule={s.rule}>
                  <td>{s.rule}</td>
                  <th scope="row">{s.problem}</th>
                  <td>
                    {s.basis.key ? (
                      <button type="button" className="link-button" onClick={() => onJump(s.basis.key as string)}>
                        {s.basis.label}：{s.basis.text}
                      </button>
                    ) : (
                      <span>
                        {s.basis.label}：{s.basis.text}
                      </span>
                    )}
                  </td>
                  <td>
                    {s.advice}
                    {s.note && <small className="suggest-note">　{s.note}</small>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {jumpMessage && <p className="form-warning" role="status">{jumpMessage}</p>}
      <details className="explain-details">
        <summary>方法與出處</summary>
        <p>{EMPIRICAL_NOTE}。提示只是把結果頁已有的數值整理成要注意的事，不是新的計算，也不代表一定要改。</p>
        <p className="unified-note">本數值為依理論模型估算之參考值，非實測值。實際結果受原料純度、製程條件與反應動力學影響，請以實驗結果為準。</p>
      </details>
    </section>
  );
}
