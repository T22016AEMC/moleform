// 任務 P8-10 補充：摘要卡先寫結論、數字放下一行；位數不超過 ± 所能支撐的位數。
import { describe, expect, it } from 'vitest';
import { roundToUncertainty } from '../../src/ui/results/vocabulary';
import { summaryNumber, summaryTg } from '../../src/ui/results/ResultsPage';
import { solubilitySummary } from '../../src/ui/engine/SolventBlocks';

describe('roundToUncertainty（± 取 2 位有效數字，數值到同一個小數位）', () => {
  it('依 ± 決定位數', () => {
    expect(roundToUncertainty(360.518, 21)).toEqual({ value: '361', pm: '21' });
    expect(roundToUncertainty(1.14171, 0.0507)).toEqual({ value: '1.142', pm: '0.051' });
    expect(roundToUncertainty(2.97883, 0.167)).toEqual({ value: '2.98', pm: '0.17' });
    expect(roundToUncertainty(6.54261, 1.49)).toEqual({ value: '6.5', pm: '1.5' });
    expect(roundToUncertainty(1, 0)).toBeNull();
  });
});

describe('摘要卡', () => {
  it('混合密度 3 位、介電常數 2 位小數，各附 ±', () => {
    expect(summaryNumber({ value: '1.14171', unit: 'g/cm³', pm: '0.0507' }, 3, 'g/cm³', '體積加成（固體區）')).toEqual({ value: '1.142 ± 0.051 g/cm³', sub: '體積加成（固體區）；± 由成分誤差傳遞' });
    expect(summaryNumber({ value: '2.97883', pm: '0.167' }, 2, '', 'Lichtenecker 混合')?.value).toBe('2.98 ± 0.17');
    expect(summaryNumber({ value: '2.97883' }, 2, '', 'Lichtenecker 混合')?.sub).toContain('沒有預估誤差');
  });
  it('固化前 Tg：第一行「87 °C ± 34」，第二行「360 K；Fox 混合」', () => {
    expect(summaryTg({ value: '360.518', unit: 'K', pm: '34.2' })).toEqual({ value: '87 °C ± 34', sub: '361 K；Fox 混合' });
  });
  it('溶解性：第一行結論與 RED，第二行聚合物與溶劑', () => {
    const r = { judgement: { overall: '可能可溶（參考）（R0 為預設值）', parts: [], note: '' }, red: { value: 0.7823, unit: '', source: '', status: 'predicted' }, r0Default: true, solvent: { components: [{ label: '環己酮' }] } };
    expect(solubilitySummary(r as never, '苊烯–MMA 共聚物')).toEqual({ value: '可能可溶（參考）（RED 0.78；R0 為預設值）', sub: '苊烯–MMA 共聚物 ／ 環己酮' });
    const miss = { ...r, judgement: { ...r.judgement, overall: '缺聚合物的 δP、δH' }, red: { ...r.red, value: null } };
    expect(solubilitySummary(miss as never, 'P').value).toBe('缺聚合物的 δP、δH');
  });
});
