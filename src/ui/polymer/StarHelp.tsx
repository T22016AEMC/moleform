// 連接點 * 的說明（任務 P8-28 第 5 點）：固定一行說明＋三個可點選填入的範例。
import { STAR_EXAMPLES, STAR_HELP } from './starText';

export function StarHelp({ onPick, withExamples = true }: { onPick?: (smiles: string) => void; withExamples?: boolean }) {
  return (
    <div className="star-help">
      <small role="note">{STAR_HELP}</small>
      {withExamples && onPick && (
        <div className="star-examples" role="group" aria-label="聚合物範例（點選填入輸入框）">
          {STAR_EXAMPLES.map((e) => (
            <button key={e.smiles} type="button" className="secondary star-example" onClick={() => onPick(e.smiles)} title={`填入 ${e.smiles}`}>
              {e.name}　<code>{e.smiles}</code>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
