// 聚合物重複單元的 3D（任務 024，D05；任務 P8-28 改共聚物為組裝）：
//  - 均聚物：連接點 `*` 換成甲基，當成小分子產生構象（單元片段）。
//  - 共聚物（兩個以上單元）：每種單元一個，依單元清單順序頭尾相接成一段（連接點拿掉、原接的原子以單鍵相連），
//    兩端換成甲基；畫面上方寫明這是示意，不代表組成比例與實際序列。不再逐單元切換。
// 端基不畫 3D，也不接在片段上。3D 不存進化合物庫、不匯出。
import { useEffect, useMemo, useState } from 'react';
import { checkConformerSupport } from '../../core/conformer/support';
import { describeAssembledAtom, type UnitAssembly } from '../../core/polymer/unitAssembly';
import type { UnitFragment } from '../../core/polymer/unitFragment';
import { copolymerAssemblyInWorker, unitFragmentInWorker } from '../../worker/client';
import { generateConformers } from '../../worker/conformerClient';
import { usePairedGroups } from '../crosslink/latestCrosslink';
import { Conformer3DCard } from '../structure/Conformer3DCard';

export const COPOLYMER_3D_NOTE = '示意：每種單元各一個，依單元清單順序連接；不代表組成比例，也不代表實際序列';
const ASSEMBLY_CAP_LEGEND = '整段兩端的封端甲基（原連接點），代替相鄰單元';

type Loaded =
  | { key: string; kind: 'fragment'; fragment: UnitFragment; reactiveAtoms: number[] }
  | { key: string; kind: 'assembly'; assembly: UnitAssembly; reactiveAtoms: number[] }
  | { key: string; kind: 'error'; message: string };

interface Props {
  /**
   * 全部單元的 SMILES（依單元清單順序，第一種是成分本身的結構）；兩個以上＝共聚物組裝。
   * 空白的單元（還沒輸入）保留在清單裡，組裝時回報是第幾個單元。
   */
  units: readonly string[];
  /** 成分詳細彈窗的成分 id：反應原子只標該成分配到對的官能基；沒給時取整個配方（分子工具） */
  componentId?: string;
}

/** 組裝或構象產生失敗時，逐單元、逐連接處單獨測試，找出是哪個單元或哪個連接處（任務 P8-28 第 15 點） */
export async function diagnoseAssembly(units: readonly string[]): Promise<string> {
  const test = async (molblock: string): Promise<string | null> => {
    const support = checkConformerSupport(molblock);
    if (!support.supported) return support.reason;
    const outcome = await generateConformers(molblock, 42, 1, () => undefined).promise;
    return outcome.ok ? null : outcome.error;
  };
  for (let i = 0; i < units.length; i++) {
    const f = await unitFragmentInWorker(units[i]);
    if (!f) return '無法啟動結構計算，無法判斷是哪個單元失敗。';
    if (!f.ok) return `單元 ${i + 1}：${f.message}`;
    const problem = await test(f.fragment.molblock);
    if (problem) return `單元 ${i + 1} 單獨產生 3D 也失敗：${problem}`;
  }
  for (let i = 0; i + 1 < units.length; i++) {
    const pair = await copolymerAssemblyInWorker([units[i], units[i + 1]]);
    if (!pair) return '無法啟動結構計算，無法判斷是哪個連接處失敗。';
    if (!pair.ok) return pair.message;
    const problem = await test(pair.assembly.molblock);
    if (problem) return `單元 ${i + 1} 與單元 ${i + 2} 的連接處：這兩個單元相連後產生 3D 失敗：${problem}`;
  }
  return '各單元與各連接處單獨測試都能產生 3D；失敗可能是整段的原子數較多或結構較複雜，請減少單元數或單元大小。';
}

export function UnitFragment3D({ units, componentId }: Props) {
  const pairedGroups = usePairedGroups(componentId);
  const pairedKey = pairedGroups.join(',');
  const copolymer = units.length >= 2;
  const unitsKey = JSON.stringify(units);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const key = `${unitsKey}|${pairedKey}`;

  useEffect(() => {
    const list: string[] = JSON.parse(unitsKey);
    if (list.length === 0) return;
    let cancelled = false;
    if (list.length >= 2) {
      void copolymerAssemblyInWorker(list, pairedGroups).then((outcome) => {
        if (cancelled) return;
        if (!outcome) setLoaded({ key, kind: 'error', message: '無法啟動結構計算，請稍後再試。' });
        else if (!outcome.ok) setLoaded({ key, kind: 'error', message: outcome.message });
        else setLoaded({ key, kind: 'assembly', assembly: outcome.assembly, reactiveAtoms: outcome.reactiveAtoms });
      });
    } else if (list[0].includes('*')) {
      void unitFragmentInWorker(list[0], pairedGroups).then((outcome) => {
        if (cancelled) return;
        if (!outcome) setLoaded({ key, kind: 'error', message: '無法啟動結構計算，請稍後再試。' });
        else if (!outcome.ok) setLoaded({ key, kind: 'error', message: outcome.message });
        else setLoaded({ key, kind: 'fragment', fragment: outcome.fragment, reactiveAtoms: outcome.reactiveAtoms });
      });
    }
    return () => {
      cancelled = true;
    };
    // pairedGroups 的內容由 pairedKey 決定
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const current = loaded?.key === key ? loaded : null;
  const assemblyInfo = useMemo(
    () =>
      current?.kind === 'assembly'
        ? {
            describeAtom: (index: number) => describeAssembledAtom(current.assembly, index),
            capLegend: ASSEMBLY_CAP_LEGEND,
            diagnose: () => diagnoseAssembly(JSON.parse(unitsKey) as string[]),
          }
        : undefined,
    // current.assembly 的內容由 key 決定
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [current?.kind === 'assembly' ? current.assembly : null, unitsKey],
  );

  return (
    <div className="unit-fragment-3d">
      {copolymer && <p className="structure-notice copolymer-3d-note" role="note">{COPOLYMER_3D_NOTE}</p>}
      {current?.kind === 'assembly' ? (
        <Conformer3DCard
          structure={{ valid: true, molblock: current.assembly.molblock, canonicalSmiles: current.assembly.canonicalSmiles }}
          unit={{ cappedAtoms: current.assembly.cappedAtoms, reactiveAtoms: current.reactiveAtoms, assembly: assemblyInfo }}
        />
      ) : current?.kind === 'fragment' ? (
        <Conformer3DCard
          structure={{ valid: true, molblock: current.fragment.molblock, canonicalSmiles: current.fragment.canonicalSmiles }}
          unit={{ cappedAtoms: current.fragment.cappedAtoms, reactiveAtoms: current.reactiveAtoms }}
        />
      ) : current?.kind === 'error' ? (
        <section className="card conformer-card">
          <h2>{copolymer ? '3D 結構（共聚物，各單元組裝成一段）' : '3D 結構（重複單元片段）'}</h2>
          <p className="structure-notice" role="status">{copolymer ? `無法組裝：${current.message}` : current.message}</p>
        </section>
      ) : (
        <p role="status">{copolymer ? '正在組裝各單元…' : '正在準備單元片段…'}</p>
      )}
    </div>
  );
}
