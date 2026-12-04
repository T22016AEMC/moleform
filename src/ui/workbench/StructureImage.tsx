// 結構的 2D 圖（RDKit 在 Worker 產生 SVG）：成分縮圖與成分詳細彈窗共用，同一張圖只畫一次。
import { useEffect, useState } from 'react';
import { DEFAULT_MARK_COLOR } from '../../core/crosslink/draw';
import { drawStructureInWorker, type DrawnStructure } from '../../worker/client';

const cache = new Map<string, DrawnStructure>();

/** theme.css 的強調色（反應原子標記用） */
function accentColor(): string {
  try {
    return getComputedStyle(document.documentElement).getPropertyValue('--color-accent').trim() || DEFAULT_MARK_COLOR;
  } catch {
    return DEFAULT_MARK_COLOR;
  }
}

export interface DrawOptions {
  /** Molfile 或 SMILES */
  source: string;
  width: number;
  height: number;
  /** 標出反應原子（編號從 1 起算） */
  mark?: boolean;
  /** 聚合物的重複單元 */
  polymer?: boolean;
  /** 標記時只標這些官能基（目前配方中配到對的，P7-1B 修正 2）；沒給時標所有已登錄的官能基 */
  groupIds?: readonly string[];
}

type DrawState = { kind: 'loading' } | { kind: 'failed' } | { kind: 'done'; drawn: DrawnStructure };

export function useStructureDrawing({ source, width, height, mark = false, polymer = false, groupIds }: DrawOptions): DrawState {
  const key = JSON.stringify([source, width, height, mark, polymer, groupIds ?? null]);
  const [state, setState] = useState<{ key: string; value: DrawState } | null>(null);

  useEffect(() => {
    const cached = cache.get(key);
    if (cached) {
      setState({ key, value: { kind: 'done', drawn: cached } });
      return;
    }
    if (source.trim() === '') {
      setState({ key, value: { kind: 'failed' } });
      return;
    }
    let cancelled = false;
    void drawStructureInWorker({ source, width, height, color: accentColor(), mark, polymer, ...(groupIds ? { groupIds } : {}) }).then((drawn) => {
      if (cancelled) return;
      if (drawn?.svg) {
        cache.set(key, drawn);
        setState({ key, value: { kind: 'done', drawn } });
      } else {
        setState({ key, value: { kind: 'failed' } });
      }
    });
    return () => {
      cancelled = true;
    };
    // groupIds 的內容已在 key 裡
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, source, width, height, mark, polymer]);

  return state?.key === key ? state.value : { kind: 'loading' };
}

interface ImageProps extends DrawOptions {
  /** 替代文字（圖是裝飾性質的縮圖時，仍提供名稱給輔助工具） */
  label: string;
  className?: string;
}

export function StructureImage({ label, className, ...options }: ImageProps) {
  const state = useStructureDrawing(options);
  const style = { width: options.width, height: options.height };
  if (state.kind === 'done' && state.drawn.svg) {
    return <div className={`structure-image ${className ?? ''}`} style={style} role="img" aria-label={label} dangerouslySetInnerHTML={{ __html: state.drawn.svg }} />;
  }
  return (
    <div className={`structure-image structure-image-empty ${className ?? ''}`} style={style} role="img" aria-label={label}>
      <small>{state.kind === 'loading' ? '繪製中…' : '無法繪圖'}</small>
    </div>
  );
}

/** 共聚物縮圖的一個單元：SMILES 與比例文字（例如「70 mol%」）；比例沒填時為空字串 */
export interface ThumbUnit {
  smiles: string;
  ratioText: string;
}

/**
 * 成分縮圖（任務 P8-6）：均聚物與小分子照舊一張圖；共聚物在同一個框內並列所有單元，每個單元下標比例。
 * 共聚物是一個成分，單元只是它的組成，所以只有一個框、一個名稱。
 */
export function ComponentThumb({ label, source, units, width, height, polymer }: { label: string; source: string; units: ThumbUnit[] | null; width: number; height: number; polymer: boolean }) {
  if (!units || units.length < 2) return <StructureImage label={label} source={source} width={width} height={height} polymer={polymer} />;
  const w = Math.max(64, Math.round(width / Math.min(units.length, 3)));
  return (
    <div className="copolymer-thumb" role="group" aria-label={`${label}（共聚物，${units.length} 個單元：${units.map((u, i) => `單元 ${i + 1} ${u.ratioText || '比例未填'}`).join('、')}）`}>
      {units.map((u, i) => (
        <figure key={i}>
          {u.smiles !== '' ? <StructureImage label={`單元 ${i + 1} 的結構`} source={u.smiles} width={w} height={height} polymer /> : <div className="structure-image structure-image-empty" style={{ width: w, height }} />}
          <figcaption>{u.ratioText || '—'}</figcaption>
        </figure>
      ))}
    </div>
  );
}
