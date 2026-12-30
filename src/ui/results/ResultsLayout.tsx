// 結果頁版面第二版（任務 P8-16）：各計算區塊把結果交給這裡（usePublishResults），這裡統一排版：
// 最上方「配方物性」五小段；下方「成分明細」四組（預設收合，列是物性、欄是成分）。說明一律點了數字才顯示。
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { cellText, explainItem } from './explain';
import { useOpenMethod } from '../methods/MethodNav';
import { COATING_TITLE, COLLAPSED_SECTIONS, DETAIL_GROUPS, detailTables, formulaModel, withCuredDensity, type DetailEntry, type DetailGroup, type DetailTableModel, type FormulaEntry, type FormulaRowModel, type ResultsBundle } from './layout';
import type { ResultItem } from './ResultList';
import type { StatusWord } from './vocabulary';
import './results.css';

type Publish = (source: string, bundle: ResultsBundle | null) => void;
const Ctx = createContext<{ bundles: ReadonlyMap<string, ResultsBundle>; publish: Publish } | null>(null);

export function ResultsRegistry({ children }: { children: ReactNode }) {
  const [bundles, setBundles] = useState<ReadonlyMap<string, ResultsBundle>>(new Map());
  const publish = useCallback<Publish>((source, bundle) => {
    setBundles((prev) => {
      if (prev.get(source) === bundle || (bundle === null && !prev.has(source))) return prev;
      const next = new Map(prev);
      if (bundle === null) next.delete(source);
      else next.set(source, bundle);
      return next;
    });
  }, []);
  const value = useMemo(() => ({ bundles, publish }), [bundles, publish]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** 計算區塊交出自己的結果（bundle 請用 useMemo 保持同一個參照） */
export function usePublishResults(source: string, bundle: ResultsBundle | null): void {
  const publish = useContext(Ctx)?.publish;
  useEffect(() => {
    publish?.(source, bundle);
  }, [publish, source, bundle]);
  useEffect(() => () => publish?.(source, null), [publish, source]);
}

/** 任務 P8-44 C3：有「固化後（環氧網路）」的分解溫度時，成分明細原本的分解溫度列標為「固化前各成分」 */
export const TD_BEFORE_CURE_SUFFIX = '（固化前各成分）';
export function labelTdBeforeCure(formula: readonly FormulaEntry[], detail: readonly DetailEntry[]): DetailEntry[] {
  if (!formula.some((e) => e.place === 'td-cured')) return [...detail];
  return detail.map((e) => (e.group === 'thermal' && e.row.startsWith('分解溫度') && !e.row.endsWith(TD_BEFORE_CURE_SUFFIX) ? { ...e, row: `${e.row}${TD_BEFORE_CURE_SUFFIX}` } : e));
}

function useAll() {
  const bundles = useContext(Ctx)?.bundles ?? new Map<string, ResultsBundle>();
  return useMemo(() => {
    const list = [...bundles.values()];
    const formula = list.flatMap((b) => b.formula ?? []);
    return { formula, detail: labelTdBeforeCure(formula, list.flatMap((b) => b.detail ?? [])) };
  }, [bundles]);
}

/** 結果頁目前已發布的全部列（任務 P8-31：優化頁的建議規則讀這份；與結果頁顯示的是同一批 ResultItem） */
export interface PublishedResults {
  formula: FormulaEntry[];
  detail: DetailEntry[];
}

/** 把結果頁已發布的列交給外面（放在 ResultsRegistry 裡；內容變了才通知） */
export function ResultsTap({ onChange }: { onChange: (all: PublishedResults) => void }) {
  const all = useAll();
  useEffect(() => {
    onChange(all);
  }, [all, onChange]);
  return null;
}

/** 狀態色點的圖例（頁首放一次） */
export const DOT_WORDS: readonly StatusWord[] = ['文獻值', '估算值', '換算值', '預設值', '使用者輸入'];

export function StatusDot({ word }: { word: StatusWord }) {
  if (!DOT_WORDS.includes(word)) return null;
  return <span className="status-dot" data-status={word} aria-label={word} title={word} />;
}

export function StatusLegend() {
  return (
    <p className="status-legend" aria-label="狀態圖例">
      {DOT_WORDS.map((w) => (
        <span key={w}>
          <StatusDot word={w} />
          {w}
        </span>
      ))}
      <span>「缺值」＝算不出</span>
      <span>「—」＝不適用（滑鼠移上去看原因）</span>
      <span>點任一個數字看方法與出處</span>
    </p>
  );
}

/** 一格：色點＋數字（按鈕，點了看說明）；不適用顯示「—」 */
export function Cell({ item, selected, onSelect }: { item: ResultItem | undefined; selected: boolean; onSelect: (item: ResultItem) => void }) {
  if (!item) return <span className="cell-na" title="不適用：此成分不計算這一項">—</span>;
  const t = cellText(item);
  if (t.word === '不適用') return <span className="cell-na" title={t.title}>—</span>;
  return (
    <button type="button" className={`cell-button${t.word === '缺值' ? ' is-missing' : ''}`} data-item-key={item.key} aria-pressed={selected} onClick={() => onSelect(item)}>
      <StatusDot word={t.word} />
      {t.text}
    </button>
  );
}

export function ExplainPanel({ item, onClose }: { item: ResultItem; onClose: () => void }) {
  const e = explainItem(item);
  const openMethod = useOpenMethod();
  return (
    <div className="explain-panel" role="region" aria-label={`${e.title} 的說明`}>
      <div className="explain-head">
        <strong>{e.title}</strong>
        <button type="button" className="secondary explain-close" onClick={onClose}>
          關閉說明
        </button>
      </div>
      {item.chart}
      <dl>
        <dt>狀態</dt>
        <dd>{e.status}</dd>
        <dt>方法（模型名稱）</dt>
        <dd>
          {e.method || '—'}
          {e.methodId && (
            <>
              {' '}
              <button type="button" className="link-button explain-method-link" onClick={() => e.methodId && openMethod(e.methodId)}>
                看算法
              </button>
            </>
          )}
        </dd>
        {e.pm && (
          <>
            <dt>預估誤差</dt>
            <dd>{e.pm}</dd>
          </>
        )}
      </dl>
      {e.lines.length > 0 && (
        <ul>
          {e.lines.map((l, i) => (
            <li key={i}>{l}</li>
          ))}
        </ul>
      )}
      {e.process.length > 0 && (
        <details className="explain-process">
          <summary>計算過程</summary>
          <ul>
            {e.process.map((l, i) => (
              <li key={i}>{l}</li>
            ))}
          </ul>
        </details>
      )}
      <p className="unified-note">{e.note}</p>
    </div>
  );
}

function useSelection() {
  const [sel, setSel] = useState<ResultItem | null>(null);
  const toggle = useCallback((it: ResultItem) => setSel((cur) => (cur && cur.key === it.key ? null : it)), []);
  return { sel, toggle, close: () => setSel(null) };
}

function FormulaTable({ title, rows, selected, onSelect }: { title: string; rows: FormulaRowModel[]; selected: string | null; onSelect: (item: ResultItem) => void }) {
  return (
    <div className="formula-section">
      {title && <h3>{title}</h3>}
      <table className="formula-table">
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} data-key={r.key} className={r.item.headline ? 'is-headline' : undefined}>
              <th scope="row">{r.label}</th>
              <td>
                <Cell item={r.item} selected={selected === r.key} onSelect={onSelect} />
                {r.item.subText && <small className="formula-sub-text">{r.item.subText}</small>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** 最上方：配方物性（點任一個數字，說明顯示在整個配方物性的下方） */
export function FormulaProperties({ busy }: { busy: boolean }) {
  const { formula } = useAll();
  const model = useMemo(() => formulaModel(withCuredDensity(formula)), [formula]);
  const [showMissing, setShowMissing] = useState(false);
  const { sel, toggle, close } = useSelection();
  const sections = model.sections.filter((s) => s.rows.length > 0);
  // 說明跟著最新的結果（同一個 key 的列重新計算後換成新的）
  const all = [...model.sections.flatMap((s) => s.rows), ...model.missing];
  const current = sel ? all.find((r) => r.key === sel.key)?.item ?? sel : null;
  return (
    <section className="card formula-props" aria-labelledby="formula-props-title">
      <h2 id="formula-props-title">配方物性</h2>
      {sections.length === 0 && <p role="status">{busy ? '計算中…' : '沒有可顯示的配方物性。'}</p>}
      <div className="formula-grid">
        {sections.map((s) =>
          COLLAPSED_SECTIONS.includes(s.id) ? (
            <details key={s.id} className="formula-collapsed" data-section={s.id}>
              <summary>{s.title}</summary>
              <FormulaTable title="" rows={s.rows} selected={current?.key ?? null} onSelect={toggle} />
            </details>
          ) : (
            <FormulaTable key={s.id} title={s.title} rows={s.rows} selected={current?.key ?? null} onSelect={toggle} />
          ),
        )}
      </div>
      {current && <ExplainPanel item={current} onClose={close} />}
      {(model.missing.length > 0 || model.optional > 0) && (
        <div className="category-hidden-rows">
          {model.optional > 0 && <p>另有 {model.optional} 項填了硬化溫度或材料數值就會算（配方頁的分析設定、成分設定的「進階」區）。</p>}
          {model.missing.length > 0 && (
            <p>
              另有 {model.missing.length} 項目前算不出，{showMissing ? '列在下方。' : '已隱藏。'}
              <button type="button" className="link-button" onClick={() => setShowMissing((v) => !v)}>
                {showMissing ? '隱藏' : '顯示'}
              </button>
            </p>
          )}
          {showMissing && model.missing.length > 0 && <FormulaTable title="目前算不出" rows={model.missing} selected={current?.key ?? null} onSelect={toggle} />}
        </div>
      )}
    </section>
  );
}

function DetailTable({ t, rowHead = '物性' }: { t: DetailTableModel; rowHead?: string }) {
  const { sel, toggle, close } = useSelection();
  const [showHidden, setShowHidden] = useState(false);
  const rows = t.rows.filter((r) => showHidden || r.hidden === null);
  const hidden = t.rows.length - t.rows.filter((r) => r.hidden === null).length;
  let current: ResultItem | null = null;
  if (sel) for (const r of t.rows) for (const c of Object.values(r.cells)) if (c && c.key === sel.key) current = c;
  current ??= sel;
  return (
    <div className="detail-table-wrap">
      {t.title && <h4>{t.title}</h4>}
      <div className="table-scroll">
        <table className="detail-table">
          <thead>
            <tr>
              <th scope="col">{rowHead}</th>
              {t.cols.map((c) => (
                <th key={c.id} scope="col">
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label} className={r.hidden ? 'is-hidden-row' : undefined}>
                <th scope="row">{r.label}</th>
                {t.cols.map((c) => (
                  <td key={c.id}>
                    <Cell item={r.cells[c.id]} selected={!!current && r.cells[c.id]?.key === current.key} onSelect={toggle} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {hidden > 0 && (
        <p className="category-hidden-rows">
          另有 {hidden} 項算不出，{showHidden ? '已列在上方。' : '已隱藏。'}
          <button type="button" className="link-button" onClick={() => setShowHidden((v) => !v)}>
            {showHidden ? '隱藏' : '顯示'}
          </button>
        </p>
      )}
      {current && <ExplainPanel item={current} onClose={close} />}
    </div>
  );
}

/** 塗佈預測（任務 P11-1）：欄是底材，並排比較；沒有勾底材時不顯示 */
export function CoatingTable() {
  const { detail } = useAll();
  const tables = useMemo(() => detailTables(detail, 'coating'), [detail]);
  if (tables.length === 0) return null;
  return (
    <section className="card coating-results" aria-labelledby="coating-title">
      <h2 id="coating-title">{COATING_TITLE}</h2>
      {tables.map((t) => (
        <DetailTable key={t.id} t={t} rowHead="項目" />
      ))}
    </section>
  );
}

/** 下方：成分明細（四組，預設收合） */
export function ComponentDetails({ extra, openAll }: { extra?: Partial<Record<DetailGroup, ReactNode>>; openAll: { open: boolean } | null }) {
  const { detail } = useAll();
  return (
    <section className="card component-details" aria-labelledby="component-details-title">
      <h2 id="component-details-title">成分明細</h2>
      {DETAIL_GROUPS.filter(([id]) => id !== 'coating').map(([id, title]) => {
        const tables = detailTables(detail, id);
        const more = extra?.[id];
        if (tables.length === 0 && !more) return null;
        return (
          <DetailGroupBox key={id} id={id} title={title} openAll={openAll}>
            {tables.map((t) => (
              <DetailTable key={t.id} t={t} />
            ))}
            {more}
          </DetailGroupBox>
        );
      })}
    </section>
  );
}

function DetailGroupBox({ id, title, openAll, children }: { id: string; title: string; openAll: { open: boolean } | null; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (openAll !== null) setOpen(openAll.open);
  }, [openAll]);
  return (
    <details className="detail-group" data-group={id} open={open} onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      <summary>
        <h3>{title}</h3>
      </summary>
      {children}
    </details>
  );
}
