// 官能基位點與反應原子標記的行為測試（任務 016；P8-33 起第 0 層分析 analyze／judge 已退役，只留 groups／draw 的測試）：只檢查程式依官能基 SMARTS 運作（D17）。
import { beforeAll, describe, expect, it } from 'vitest';
import { drawMarkedStructure, reactiveAtomsOf } from '../../src/core/crosslink/draw';
import { findGroupSites, queryAtomMaps } from '../../src/core/crosslink/groups';
import { bundledTexts, loadTables } from '../../src/core/data/load';
import { getRDKit } from '../../src/core/rdkit/loader';
import type { RDKitModule } from '../../src/core/rdkit/types';

let RDKit: RDKitModule;
const { tables } = loadTables(bundledTexts);
const groups = tables.functionalGroups.rows;
const rules = tables.reactionRules.rows;

beforeAll(async () => {
  RDKit = await getRDKit();
});

describe('官能基位點', () => {
  it('涉及連接點 * 的匹配被排除；小分子（無排除）則保留', () => {
    // 假想的官能基，其 SMARTS 的一個原子可以比對到 *（[!#1]）：羥基接在連接點上
    const probe = { ...groups[0], id: 'probe', smarts: '[!#1][OX2H:1]', reactive_atom_maps: [1] };
    const mol = RDKit.get_mol('[*:1]O')!;
    try {
      expect(findGroupSites(RDKit, mol, [probe], false)).toHaveLength(1);
      expect(findGroupSites(RDKit, mol, [probe], true)).toEqual([]);
    } finally {
      mol.delete();
    }
  });

  it('queryAtomMaps：依原子出現順序讀出映射編號', () => {
    expect(queryAtomMaps('[OX2H:1][cX3]:[c]')).toEqual([1, 0, 0]);
    expect(queryAtomMaps('[O:1]1[C:2][C:3]1')).toEqual([1, 2, 3]);
    expect(queryAtomMaps('O1CC1')).toEqual([0, 0, 0]);
    expect(queryAtomMaps('[$([OH]C)]Cl[Br:5]')).toEqual([0, 0, 5]);
  });
});

describe('反應原子標記', () => {
  it('3D 用的反應原子：BADGE 的環上 6 個原子；乙醇只有醇羥基的 O（P7-1B 起已登錄）；丁烷沒有', () => {
    expect(reactiveAtomsOf(RDKit, 'CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1', groups, rules)).toHaveLength(6);
    expect(reactiveAtomsOf(RDKit, 'CCO', groups, rules)).toEqual([2]); // P7-1B：hydroxyl.alcohol 已登錄，乙醇的 OH 會標出（原斷言為 []）
    expect(reactiveAtomsOf(RDKit, "CCCC", groups, rules)).toEqual([]);
  });

  it('2D 圖：產生 SVG，標記的原子帶編號（1 起算）', () => {
    const svg = drawMarkedStructure(RDKit, 'Oc1ccccc1', [0], { color: '#155d70' });
    expect(svg).toContain('<svg');
    expect(svg!.replace(/<[^>]+>/g, '').replace(/\s/g, '')).toContain('O1');
  });

  it('無法解析的結構回傳 null', () => {
    expect(drawMarkedStructure(RDKit, 'not a molecule', [0])).toBeNull();
  });
});
