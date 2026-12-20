// 優化頁 B、C 的「套用前預覽」（任務 P8-31 共同規則第 3 點）：成分與比例改前、改後；按「套用」才真的改配方。
import { useMemo } from 'react';
import type { EditorState } from '../formulation/model';
import { describeChange } from './changes';
import './optimize.css';

export interface PendingChange {
  /** 例如「溶劑改為 環己酮」「共聚物單元 1 改為 40 mol%」 */
  label: string;
  next: EditorState;
}

interface Props {
  current: EditorState;
  pending: PendingChange;
  onApply: () => void;
  onCancel: () => void;
}

export function ChangePreview({ current, pending, onApply, onCancel }: Props) {
  const summary = useMemo(() => describeChange(current, pending.next), [current, pending]);
  return (
    <div className="change-preview" role="region" aria-label="套用前預覽">
      <h3>套用預覽：{pending.label}</h3>
      <div className="table-scroll">
        <table className="detail-table">
          <thead>
            <tr>
              <th scope="col">區</th>
              <th scope="col">成分</th>
              <th scope="col">改前</th>
              <th scope="col">改後</th>
            </tr>
          </thead>
          <tbody>
            {summary.rows.map((r, i) => (
              <tr key={`${r.area}-${r.name}-${i}`} className={r.changed ? 'change-row' : undefined}>
                <td>{r.area === 'solid' ? 'Solid' : 'Liquid'}</td>
                <th scope="row">{r.name}</th>
                <td>{r.before}</td>
                <td>{r.after}</td>
              </tr>
            ))}
            {summary.notes.map((n) => (
              <tr key={n.label} className="change-row">
                <td colSpan={2}>{n.label}</td>
                <td>{n.before}</td>
                <td>{n.after}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="settings-lead">套用後配方頁的內容會改變，結果頁會標示「已過期」，需要重新按「分析」；按頁首的「復原」可以回到套用前的配方（只保留這一步）。</p>
      <div className="form-row-inline">
        <button type="button" className="analyze-button" onClick={onApply}>套用</button>
        <button type="button" onClick={onCancel}>取消</button>
      </div>
    </div>
  );
}
