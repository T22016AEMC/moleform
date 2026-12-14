// 任務 P8-12 第 5 點：網路形成樹脂只計算分子間的反應，分子內環化（聚醯胺酸的亞胺化）不算。
import { describe, expect, it } from 'vitest';
import { isIntramolecularPair, networkResinIdsFromPairs, type ResinPairLike } from '../../src/ui/engine/crosslinkEngine';

const pair = (label: string, aId: string, aF: number, bId?: string, bF?: number, kind = 'network'): ResinPairLike => ({
  kind,
  reactionLabel: label,
  a: { componentId: aId, f: aF },
  b: bId ? { componentId: bId, f: bF ?? null } : null,
});

describe('P8-12 網路形成樹脂旗標', () => {
  it('分子內環化的配對（聚醯胺酸亞胺化、聚羥基醯胺環化）不算網路形成', () => {
    const imid = pair('醯胺酸基 分子內縮合（聚醯胺酸環化成聚醯亞胺，放出水）', 'paa', 71.7, undefined, undefined, 'network');
    const pbo = pair('羥基醯胺基 分子內縮合（聚羥基醯胺環化成聚苯并㗁唑，放出水）', 'pbo', 40);
    expect(isIntramolecularPair(imid)).toBe(true);
    expect(isIntramolecularPair(pbo)).toBe(true);
    expect(networkResinIdsFromPairs([imid, pbo]).size).toBe(0);
  });

  it('分子間的配對（環氧基–酚羥基）仍算；催化劑類配對不算', () => {
    const epoxy = pair('環氧基–酚羥基 加成', 'epoxy', 6.6, 'phenol', 6.6);
    const cat = pair('環氧基–咪唑 催化', 'epoxy2', 8, 'imid', 8, 'catalyst');
    expect(isIntramolecularPair(epoxy)).toBe(false);
    expect([...networkResinIdsFromPairs([epoxy, cat])].sort()).toEqual(['epoxy', 'phenol']);
  });

  it('同一成分同時有分子內環化與分子間反應時，仍因分子間反應被判為網路形成', () => {
    const imid = pair('醯胺酸基 分子內縮合（聚醯胺酸環化成聚醯亞胺，放出水）', 'paa', 71.7);
    const inter = pair('羧酸基–環氧基 加成', 'paa', 5, 'ep', 2);
    expect([...networkResinIdsFromPairs([imid, inter])]).toEqual(['paa']);
  });
});
