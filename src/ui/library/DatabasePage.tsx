// 「資料庫」頁（任務 P8-28 第 8 點）：三個分頁——化合物（原內容）、溶劑、堆積係數 k。各分頁保持掛載，切換不清除內容。
import { useState } from 'react';
import type { Compound } from '../../core/library/types';
import { CompoundLibrary } from './CompoundLibrary';
import { PackingKTable } from './PackingKTable';
import { SolventTable } from './SolventTable';

type DbTab = 'compound' | 'solvent' | 'packing';
const TABS: [DbTab, string][] = [
  ['compound', '化合物'],
  ['solvent', '溶劑'],
  ['packing', '堆積係數 k'],
];

interface Props {
  onAddToFormulation: (compound: Compound, area: 'solid' | 'liquid') => void;
  onAddSolvent: (solventId: string) => void;
}

export function DatabasePage({ onAddToFormulation, onAddSolvent }: Props) {
  const [tab, setTab] = useState<DbTab>('compound');
  return (
    <>
      <div className="modal-tabs db-tabs" role="tablist" aria-label="資料庫分頁">
        {TABS.map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={tab === id} aria-pressed={tab === id} onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </div>
      <div hidden={tab !== 'compound'}>
        <CompoundLibrary onAddToFormulation={onAddToFormulation} />
      </div>
      <div hidden={tab !== 'solvent'}>
        <SolventTable onAddToFormulation={onAddSolvent} />
      </div>
      <div hidden={tab !== 'packing'}>
        <PackingKTable />
      </div>
    </>
  );
}
