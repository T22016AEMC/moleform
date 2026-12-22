// 任務 P8-37：溶解性判定文字改成參考語氣（門檻 RED < 1 不變），點開的說明加「HSP 為經驗估算…」一句且不重複。
// 數字與結構都是測試輸入（D75），不是材料數據。
import { describe, expect, it } from 'vitest';
import { judgementItem } from '../../src/ui/engine/SolventBlocks';
import { evaluateRules } from '../../src/ui/optimize/suggestions';

const ADVICE = 'HSP 為經驗估算，僅供參考，實際溶解性請以試溶為準。';

const reply = (red: number, overall: string, advice?: string) => ({
  polymer: { status: 'ok', quantities: {}, reasons: {} },
  r0Default: false,
  solvent: { status: 'ok', components: [{ label: 's0', solventId: 'mek', volumeFraction: 1 }] },
  ra: { value: 6.7, unit: 'MPa^0.5', source: '', status: 'predicted' },
  r0: { value: 8.6, unit: 'MPa^0.5', source: '', status: 'predicted' },
  red: { value: red, unit: '', source: '', status: 'predicted' },
  chi: { value: 0.3, unit: '', source: '', status: 'predicted' },
  bookCenter: { ra: { value: null, unit: '', source: '', status: 'missing' }, red: { value: null, unit: '', source: '', status: 'missing' } },
  bookDistance: { value: null, unit: '', source: '', status: 'missing' },
  tableMatch: null,
  judgement: { overall, parts: [], note: '參考趨勢，非定量保證；HSP 對聚合物分子量、結晶度、溫度未做修正', rule: '只看相對距離 RED：小於 1 可能可溶，1 以上可能不易溶解', ...(advice ? { advice } : {}) },
  reasons: {},
  notes: [],
  temperatureK: 298.15,
});

describe('結果頁溶解性的參考語氣', () => {
  it('第一行用「可能可溶（參考）」，說明裡只有一句「請以試溶為準」', () => {
    const it0 = judgementItem('k', '溶解性', reply(0.78, '可能可溶（參考）', ADVICE) as never, 'p', false);
    expect(it0.value).toBe('可能可溶（參考）（RED 0.78）');
    expect((it0.details ?? []).filter((d) => d === ADVICE)).toHaveLength(1);
    expect((it0.details ?? []).join('\n')).not.toMatch(/(?<!可能)可溶、|(?<!可能)不易溶解（/);
  });
  it('「可能不易溶解（參考）」；引擎沒給 advice 時不補（沒有重複）', () => {
    const it0 = judgementItem('k', '溶解性', reply(1.45, '可能不易溶解（參考）') as never, 'p', false);
    expect(it0.value).toBe('可能不易溶解（參考）（RED 1.45）');
    expect(it0.details).not.toContain(ADVICE);
  });
});

describe('優化頁依據文字', () => {
  it('A2 的依據用同一組文字，門檻仍是 RED 1 以上', () => {
    const f = [{ place: 'solubility', item: { key: 'sol-f-p1', label: '溶解性', value: '可能不易溶解（參考）（RED 1.45）', meta: { red: 1.45, r0Default: false, polymerId: 'p1' } } }];
    const a2 = evaluateRules({ formula: f, detail: [], conversionText: '100', cureTempText: '', solidIds: new Set(['p1']) } as never).find((s) => s.rule === 'A2')!;
    expect(a2.basis.text).toBe('RED 1.45（1 以上可能不易溶解（參考））');
  });
});
