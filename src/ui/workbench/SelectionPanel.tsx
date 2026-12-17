// 「要算哪些」（任務 P8-9 第 10a 點；P8-28 改條列）：依結果頁八類，每類一列三態勾選框，其下全部單項攤開（不收合）；預設全勾；全選／全不選。
// 勾選存在分析設定（隨配方存檔）；改了之後結果頁標「已過期」。只收輸入，不計算。
import { useEffect, useRef } from 'react';
import { CATEGORIES } from '../results/vocabulary';
import { allIds, categoryState, defaultDeselected, isSelected, itemsOf, SELECTION_ITEMS, setItem, toggleCategory } from '../results/selection';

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
          const { state, on, total } = categoryState(deselected, c.id);
          return (
            <div key={c.id} className="selection-cat">
              <div className="selection-cat-row">
                <CategoryBox checked={state === 'all'} indeterminate={state === 'partial'} label={c.title} onToggle={() => onChange(toggleCategory(deselected, c.id))} />
                <small>
                  已勾 {on}／{total}
                </small>
              </div>
              <ul>
                {items.map((i) => (
                  <li key={i.id}>
                    <label className="check">
                      <input type="checkbox" checked={isSelected(deselected, i.id)} onChange={(e) => onChange(setItem(deselected, i.id, e.target.checked))} />
                      {i.label}
                      {i.slow && <span className="selection-slow">較久</span>}
                    </label>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
    </section>
  );
}
