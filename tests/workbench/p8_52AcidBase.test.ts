// 任務 P8-52 第八節：含羧酸的聚合物在 NMP／DMAc／DMF／DMSO 的判定由引擎決定（judgement.acidBase）。
// 這裡只檢查介面有沒有照引擎的判定顯示：結果頁不附 RED、優化頁沒有 A2／A3、溶劑建議把酸鹼作用的單一溶劑排最前、請求帶單元組成。
// 數字與結構都是測試輸入（D75）。
import { describe, expect, it } from 'vitest';
import { judgementItem, solubilitySummary } from '../../src/ui/engine/SolventBlocks';
import { evaluateRules } from '../../src/ui/optimize/suggestions';
import { solventSuggestRequest, topRows, type SuggestRow } from '../../src/ui/optimize/solventSuggest';

const BASIS = '依據：羧酸與這類溶劑的酸鹼作用，不用 RED 判斷';

const reply = (acid: boolean) => ({
  polymer: { status: 'ok', quantities: {}, reasons: {} },
  r0Default: true,
  solvent: { status: 'ok', components: [{ label: 's0', solventId: 'nmp', volumeFraction: 1 }] },
  ra: { value: 9.5, unit: 'MPa^0.5', source: '', status: 'predicted' },
  r0: { value: 6.5, unit: 'MPa^0.5', source: '', status: 'predicted' },
  red: { value: 1.46, unit: '', source: '', status: 'predicted' },
  chi: { value: 0.9, unit: '', source: '', status: 'predicted' },
  bookCenter: { ra: { value: null, unit: '', source: '', status: 'missing' }, red: { value: null, unit: '', source: '', status: 'missing' } },
  bookDistance: { value: null, unit: '', source: '', status: 'missing' },
  tableMatch: null,
  judgement: acid
    ? { overall: '可能可溶（參考）', parts: [{ basis: '酸鹼作用', text: BASIS }], note: '', rule: BASIS, acidBase: true }
    : { overall: '可能不易溶解（參考）', parts: [], note: '', rule: '只看相對距離 RED：小於 1 可能可溶，1 以上可能不易溶解' },
  reasons: {},
  notes: [],
  temperatureK: 298.15,
});

describe('結果頁溶解性（酸鹼作用）', () => {
  it('引擎判定酸鹼作用：只顯示「可能可溶（參考）」，不附 RED；點開有那一行依據', () => {
    const it0 = judgementItem('k', '溶解性', reply(true) as never, 'p');
    expect(it0.value).toBe('可能可溶（參考）');
    expect(JSON.stringify(it0.details)).toContain(BASIS);
    expect(it0.meta).toMatchObject({ acidBase: true });
  });
  it('不是酸鹼作用：照 RED 顯示，meta 沒有 acidBase', () => {
    const it0 = judgementItem('k', '溶解性', reply(false) as never, 'p');
    expect(it0.value).toContain('RED 1.46');
    expect(it0.meta).not.toHaveProperty('acidBase');
    expect(solubilitySummary(reply(false) as never, '').value).toContain('RED');
  });
});

describe('優化頁 A2／A3', () => {
  const row = (acid: boolean) => ({
    place: 'solubility',
    item: { key: 'sol-f-p1', label: '溶解性', value: acid ? '可能可溶（參考）' : '可能不易溶解（參考）（RED 1.46）', meta: { red: 1.46, r0Default: false, polymerId: 'p1', ...(acid ? { acidBase: true } : {}) } },
  });
  const run = (acid: boolean) => evaluateRules({ formula: [row(acid)], detail: [], conversionText: '100', cureTempText: '', solidIds: new Set(['p1']) } as never).map((s) => s.rule);
  it('酸鹼作用的列不觸發 A2、A3；一般 RED ≥ 1 仍觸發 A2', () => {
    expect(run(true)).not.toContain('A2');
    expect(run(true)).not.toContain('A3');
    expect(run(false)).toContain('A2');
  });
});

describe('溶劑建議', () => {
  const mk = (id: string, red: number, acid: boolean): SuggestRow =>
    ({ kind: 'single', solvents: [{ id, nameZh: id, nameEn: id }], volumePct: [100], ra: 1, red, hsp: { deltaD: 1, deltaP: 1, deltaH: 1 }, boilingPoint: [{ value: 100, unit: '°C' }], viscosity: { value: 1 }, reviewStatus: 'approved', ...(acid ? { acidBase: true } : {}) }) as never;
  it('酸鹼作用的單一溶劑排在最前面（即使 RED 較大）', () => {
    const top = topRows([mk('a', 0.3, false), mk('nmp', 1.4, true), mk('b', 0.5, false)], 'red');
    expect(top[0].solvents[0].id).toBe('nmp');
  });
  it('共聚物的請求帶單元組成；單一單元不帶', () => {
    const hsp = { deltaD: 1, deltaP: 2, deltaH: 3 };
    const units = [{ smiles: 'a', fraction: 50 }, { smiles: 'b', fraction: 50 }];
    expect(solventSuggestRequest('a', hsp, { units, fractionBasis: 'mol' }).body).toMatchObject({ units, fractionBasis: 'mol' });
    expect(solventSuggestRequest('a', hsp, { units: [units[0]] }).body).not.toHaveProperty('units');
    expect(solventSuggestRequest('a', hsp).body).not.toHaveProperty('units');
  });
});
