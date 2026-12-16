// 「計算方法」頁（任務 P8-20）：所有數據的算法集中在這一頁。內容只讀方法目錄（src/data/method_catalog.json），不在這裡另寫。
// 依八類分組，每類可收合（第一類預設展開）；每項一行（方法名稱、出處簡寫、± 數字），點開看算式、適用範圍與限制、± 的來源、優先順序。
import { useEffect, useMemo, useRef, useState } from 'react';
import { METHOD_CATEGORIES, methodOf, pmDetail, pmLine, searchMethods, type MethodCategory } from '../../core/methods/catalog';
import type { MethodFocus } from './MethodNav';
import './methods.css';

const firstOpen = (): Record<string, boolean> => Object.fromEntries(METHOD_CATEGORIES.map((c, i) => [c.id, i === 0]));

export function MethodsPage({ focus, hidden, onBack }: { focus: MethodFocus | null; hidden: boolean; onBack: (() => void) | null }) {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState<Record<string, boolean>>(firstOpen);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [pending, setPending] = useState<string | null>(null);
  const lastN = useRef(0);

  // 從結果頁連過來：清掉搜尋、展開該類與該項，下一輪畫面更新後捲過去
  useEffect(() => {
    if (!focus || focus.n === lastN.current) return;
    lastN.current = focus.n;
    const m = methodOf(focus.id);
    if (!m) return;
    setQuery('');
    setOpen((o) => ({ ...o, [m.cat]: true }));
    setExpanded((s) => new Set(s).add(m.id));
    setPending(m.id);
  }, [focus]);

  useEffect(() => {
    if (!pending || hidden) return;
    const el = document.getElementById(`method-${pending}`);
    if (el) {
      el.scrollIntoView({ block: 'start', behavior: 'auto' });
      setPending(null);
    }
  }, [pending, hidden, open, expanded, query]);

  const found = useMemo(() => searchMethods(query), [query]);
  const searching = query.trim() !== '';
  const toggleItem = (id: string) =>
    setExpanded((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  return (
    <section className="methods-page" aria-labelledby="methods-title">
      <div className="card">
        <h2 id="methods-title">計算方法</h2>
        <p className="methods-intro">這裡列出每個數字用的算法、出處與預估誤差；所有數值都是理論估算的參考值，不是實測值。</p>
        <div className="methods-tools">
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="搜尋物性或方法名稱" aria-label="搜尋物性或方法名稱" />
          {onBack && (
            <button type="button" className="secondary" onClick={onBack}>
              回到結果
            </button>
          )}
        </div>
      </div>
      {METHOD_CATEGORIES.map((cat) => {
        const list = found.filter((m) => m.cat === (cat.id as MethodCategory));
        if (searching && list.length === 0) return null;
        const isOpen = searching ? true : open[cat.id];
        return (
          <details key={cat.id} className="card methods-category" open={isOpen} onToggle={(e) => { const o = (e.currentTarget as HTMLDetailsElement).open; if (!searching && o !== open[cat.id]) setOpen((s) => ({ ...s, [cat.id]: o })); }}>
            <summary>
              <h3>{cat.title}</h3>
              <span className="methods-count">{list.length} 項</span>
            </summary>
            <ul className="methods-list">
              {list.map((m) => {
                const isExp = expanded.has(m.id);
                return (
                  <li key={m.id} id={`method-${m.id}`} className={isExp ? 'is-expanded' : undefined}>
                    <button type="button" className="methods-row" aria-expanded={isExp} onClick={() => toggleItem(m.id)}>
                      <span className="methods-prop">{m.prop}</span>
                      <span className="methods-name">{m.name}</span>
                      <span className="methods-ref">{m.ref}</span>
                      <span className="methods-pm">{pmLine(m)}</span>
                    </button>
                    {isExp && (
                      <dl className="methods-detail">
                        <dt>算式</dt>
                        <dd>{m.formula}</dd>
                        <dt>適用範圍與限制</dt>
                        <dd>{m.scope}</dd>
                        <dt>預估誤差的來源</dt>
                        <dd>
                          {pmDetail(m).map((l, i) => (
                            <span key={i} className="methods-line">
                              {l}
                            </span>
                          ))}
                        </dd>
                        <dt>出處</dt>
                        <dd>{m.source}</dd>
                        {m.priority.trim() !== '' && (
                          <>
                            <dt>優先順序</dt>
                            <dd>{m.priority}</dd>
                          </>
                        )}
                      </dl>
                    )}
                  </li>
                );
              })}
            </ul>
          </details>
        );
      })}
      {searching && found.length === 0 && <p className="card">沒有符合的方法。</p>}
    </section>
  );
}
