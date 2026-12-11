// 「要算哪些」（任務 P8-9 第 10a 點）：依結果頁八類各一個勾選框，可展開勾單項；預設全勾；全選／全不選。
// 勾選存在分析設定（隨配方存檔）；改了之後結果頁標「已過期」。只收輸入，不計算。
import { useEffect, useRef } from 'react';
import { CATEGORIES } from '../results/vocabulary';
import { allIds, defaultDeselected, isSelected, itemsOf, SELECTION_ITEMS } from '../results/selection';

interface Props {
  deselected: string[];
  onChange: (deselected: string[]) => void;
}

function CategoryBox({ checked, indeterminate, label, onToggle }: { checked: boolean; indeterminate: boolean; label: string; onToggle: () => void }) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (ref.current) ref.current.indeterminate = indeterminate;
  }, [indeterminate]);
  return (
    <label className="check selection-category">
      <input ref={ref} type="checkbox" checked={checked} onChange={onToggle} />
      {label}
    </label>
  );
}

export function SelectionPanel({ deselected, onChange }: Props) {
  const hasSlow = SELECTION_ITEMS.some((i) => i.slow);
  const set = (ids: string[], on: boolean) => {
    const next = new Set(deselected);
    for (const id of ids) {
      if (on) next.delete(id);
      else next.add(id);
    }
    onChange(SELECTION_ITEMS.map((i) => i.id).filter((id) => next.has(id)));
  };
  const count = SELECTION_ITEMS.filter((i) => isSelected(deselected, i.id)).length;
  return (
    <section className="card selection-panel" aria-labelledby="selection-title">
      <div className="selection-head">
        <h2 id="selection-title">要算哪些</h2>
        <small>
          已勾 {count}／{SELECTION_ITEMS.length} 項；只顯示有勾的項目，需要的中間結果會自動計算。
        </small>
        <button type="button" className="secondary" onClick={() => onChange([])}>
          全選
        </button>
        <button type="button" className="secondary" onClick={() => onChange(allIds())}>
          全不選
        </button>
        {hasSlow && (
          <button type="button" className="secondary" onClick={() => onChange(defaultDeselected())}>
            回到預設（不勾較久的項目）
          </button>
        )}
      </div>
      <div className="selection-grid">
        {CATEGORIES.map((c) => {
          const items = itemsOf(c.id);
          const on = items.filter((i) => isSelected(deselected, i.id)).length;
          return (
            <details key={c.id} className="selection-cat">
              <summary>
                <CategoryBox checked={on === items.length} indeterminate={on > 0 && on < items.length} label={c.title} onToggle={() => set(items.map((i) => i.id), on !== items.length)} />
                <small>
                  {on}／{items.length}
                </small>
              </summary>
              <ul>
                {items.map((i) => (
                  <li key={i.id}>
                    <label className="check">
                      <input type="checkbox" checked={isSelected(deselected, i.id)} onChange={(e) => set([i.id], e.target.checked)} />
                      {i.label}
                      {i.slow && <span className="selection-slow">較久</span>}
                    </label>
                  </li>
                ))}
              </ul>
            </details>
          );
        })}
      </div>
    </section>
  );
}
