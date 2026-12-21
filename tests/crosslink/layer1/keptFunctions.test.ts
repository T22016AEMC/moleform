// 任務 P8-33：交聯第 1 層 TypeScript 計算退役後，介面仍使用的 B 類函式（groupTotals、buildSystem、splitFunctionality、groupMoles、
// defaultScanSettings、checkScanSettings、expressAmounts、describeAmounts）必須與凍結的黃金檔 tests/golden/layer1.json 逐位相同。
// 黃金檔是退役前由 TypeScript 產生的輸出（Python 引擎也與它逐字比對）；這裡直接重播它的輸入，證明刪掉其餘函式後這些函式的輸出沒有變。
import { describe, expect, it } from 'vitest';
import golden from '../../golden/layer1.json';
import { buildSystem, groupTotals, type Layer1Setup } from '../../../src/core/crosslink/layer1/layer1';
import { splitFunctionality, groupMoles } from '../../../src/core/crosslink/layer1/millerMacosko';
import { describeAmounts, type PrepareOutcome } from '../../../src/core/crosslink/layer1/prepare';
import { checkScanSettings, defaultScanSettings, expressAmounts, SCAN_OPTIONS, type AmountItem } from '../../../src/core/crosslink/layer1/stoich';

interface GoldenCase {
  id: string;
  input: Record<string, any>;
  output: any;
}
const cases = (golden as unknown as { cases: GoldenCase[] }).cases;
const of = (kind: string) => cases.filter((c) => c.input.kind === kind);

/** 黃金檔的案例數：不得有人悄悄刪掉案例 */
const EXPECTED_COUNTS: Record<string, number> = {
  groupTotals: 7,
  buildSystem: 7,
  describe: 7,
  expressAmounts: 7,
  checkScanSettings: 6,
  defaultScanSettings: 4,
  splitFunctionality: 3,
  groupMoles: 7,
};

describe('黃金檔案例數', () => {
  it.each(Object.entries(EXPECTED_COUNTS))('%s', (kind, n) => {
    expect(of(kind)).toHaveLength(n);
  });
});

describe('介面仍用的第 1 層函式與凍結黃金檔逐位相同', () => {
  it.each(of('groupTotals').map((c) => [c.id, c] as const))('groupTotals：%s', (_id, c) => {
    expect(groupTotals(c.input.setup as Layer1Setup)).toEqual(c.output);
  });

  it.each(of('buildSystem').map((c) => [c.id, c] as const))('buildSystem：%s', (_id, c) => {
    expect(buildSystem(c.input.setup as Layer1Setup)).toEqual(c.output);
  });

  it.each(of('splitFunctionality').map((c) => [c.id, c] as const))('splitFunctionality：%s', (_id, c) => {
    expect(splitFunctionality(c.input.f, c.input.n, c.input.mass)).toEqual(c.output);
  });

  it.each(of('groupMoles').map((c) => [c.id, c] as const))('groupMoles：%s', (_id, c) => {
    expect(groupMoles(c.input.species)).toBe(c.output);
  });

  it.each(of('defaultScanSettings').map((c) => [c.id, c] as const))('defaultScanSettings：%s', (_id, c) => {
    expect(defaultScanSettings(c.input.currentRatio)).toEqual(c.output);
  });

  it.each(of('checkScanSettings').map((c) => [c.id, c] as const))('checkScanSettings：%s', (_id, c) => {
    expect(checkScanSettings(c.input.settings)).toEqual(c.output);
  });

  it.each(of('expressAmounts').map((c) => [c.id, c] as const))('expressAmounts：%s', (_id, c) => {
    expect(expressAmounts(c.input.unit, c.input.items as AmountItem[])).toEqual(c.output);
  });

  // 黃金檔的 describe 案例是「化學計量配比的配方」換算回使用者單位；化學計量配比（stoichiometricSetup）已退役，
  // 這裡用同樣的定義重建：group_a 側不變，group_b 側所有成分乘 nA÷nB，totalMass 加上增加的質量。
  const stoichiometric = (setup: Layer1Setup): Layer1Setup => {
    const { nA, nB } = groupTotals(setup);
    const factor = nA / nB;
    const components = setup.components.map((c) => (c.side === 'B' ? { ...c, mass: c.mass * factor } : c));
    const added = components.reduce((t, c, i) => t + (c.mass - setup.components[i].mass), 0);
    return { ...setup, components, totalMass: setup.totalMass + added };
  };
  it.each(of('describe').map((c) => [c.id, c] as const))('describeAmounts：%s', (_id, c) => {
    const prep = c.input.prep as Extract<PrepareOutcome, { ok: true }>;
    expect(describeAmounts(prep, stoichiometric(prep.setup))).toEqual(c.output);
  });
});

describe('掃描選項', () => {
  it('預設目標是交聯密度 ν_c（最大）；共 9 個選項', () => {
    expect(SCAN_OPTIONS[0]).toMatchObject({ property: 'crosslinkDensity', direction: 'max' });
    expect(SCAN_OPTIONS).toHaveLength(9);
  });
});
