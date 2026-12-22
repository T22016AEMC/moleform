// 任務 P8-33：含羧酸聚合物的溶解性加註。觸發條件（兩個都成立）：聚合物任一重複單元有 –COOH（SMARTS [CX3](=O)[OX2H1]）、
// 溶劑（或雙溶劑任一個）是 NMP、DMAc、DMF、DMSO（solvent_id）。只加文字；RED 與可溶／不易溶解的判定、其他列完全不變。
// 結構都是公開的代表結構（D75）；RED 等數字是測試輸入，不是材料數據。
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeAll, describe, expect, it } from 'vitest';
import {
  CARBOXYL_A2_ADVICE,
  CARBOXYL_SMARTS,
  CARBOXYL_SOLUBILITY_NOTE,
  STRONG_HBA_SOLVENT_IDS,
  anyHasCarboxylicAcid,
  carboxylNoteApplies,
  hasStrongHbaSolvent,
  smilesHasCarboxylicAcid,
} from '../../src/core/polymer/acidSolubility';
import { getRDKit } from '../../src/core/rdkit/loader';
import type { RDKitModule } from '../../src/core/rdkit/types';
import { judgementItem } from '../../src/ui/engine/SolventBlocks';
import { CarboxylMark } from '../../src/ui/optimize/SolventSuggestPanel';
import { evaluateRules, type RuleInput } from '../../src/ui/optimize/suggestions';
import type { DetailEntry, FormulaEntry } from '../../src/ui/results/layout';

// 公開代表結構：聚醯胺酸（PMDA–ODA 型，含羧酸與醯胺）、聚丙烯酸、聚醯胺（只有醯胺，己二酸–己二胺型）、聚甲基丙烯酸甲酯（酯）
const PAA = '[*:1]Nc1ccc(Oc2ccc(NC(=O)c3cc(C(=O)O)c(C([*:2])=O)cc3C(=O)O)cc2)cc1';
const PAA_ACID = '[*:1]CC([*:2])C(=O)O';
const NYLON = '[*:1]NCCCCCCNC(=O)CCCCC([*:2])=O';
const PMMA = '[*:1]CC([*:2])(C)C(=O)OC';
const STYRENE = '[*:1]CC([*:2])c1ccccc1';

let RDKit: RDKitModule;
beforeAll(async () => {
  RDKit = await getRDKit();
});

describe('羧酸基辨識（SMARTS [CX3](=O)[OX2H1]）', () => {
  it('SMARTS 與任務卡逐字相同', () => {
    expect(CARBOXYL_SMARTS).toBe('[CX3](=O)[OX2H1]');
  });
  it('聚醯胺酸與聚丙烯酸有；只含醯胺的聚醯胺、酯、烴沒有', () => {
    expect(smilesHasCarboxylicAcid(RDKit, PAA)).toBe(true);
    expect(smilesHasCarboxylicAcid(RDKit, PAA_ACID)).toBe(true);
    expect(smilesHasCarboxylicAcid(RDKit, NYLON)).toBe(false);
    expect(smilesHasCarboxylicAcid(RDKit, PMMA)).toBe(false);
    expect(smilesHasCarboxylicAcid(RDKit, STYRENE)).toBe(false);
  });
  it('連接點接在羰基上（醯基端）不算羧酸；無法解析的結構回傳 false', () => {
    expect(smilesHasCarboxylicAcid(RDKit, '[*:1]C(=O)CC([*:2])C')).toBe(false);
    expect(smilesHasCarboxylicAcid(RDKit, 'not a molecule')).toBe(false);
  });
  it('共聚物：任一單元有羧酸就算', () => {
    expect(anyHasCarboxylicAcid(RDKit, [STYRENE, PAA_ACID])).toBe(true);
    expect(anyHasCarboxylicAcid(RDKit, [STYRENE, PMMA])).toBe(false);
    expect(anyHasCarboxylicAcid(RDKit, [])).toBe(false);
  });
});

describe('觸發條件', () => {
  it('強氫鍵受體溶劑只有 NMP、DMAc、DMF、DMSO', () => {
    expect([...STRONG_HBA_SOLVENT_IDS]).toEqual(['nmp', 'dmac', 'dmf', 'dmso']);
  });
  it('含羧酸＋NMP 觸發（DMAc、DMF、DMSO 同）', () => {
    for (const id of ['nmp', 'dmac', 'dmf', 'dmso']) expect(carboxylNoteApplies(true, [id])).toBe(true);
  });
  it('含羧酸＋MEK 不觸發（其他溶劑都不觸發）', () => {
    for (const id of ['mek', 'acetone', 'thf', 'cyclohexanone', 'gbl', 'water', 'ipa']) expect(carboxylNoteApplies(true, [id])).toBe(false);
  });
  it('只含醯胺（沒有羧酸）＋NMP 不觸發', () => {
    expect(smilesHasCarboxylicAcid(RDKit, NYLON)).toBe(false);
    expect(carboxylNoteApplies(smilesHasCarboxylicAcid(RDKit, NYLON), ['nmp'])).toBe(false);
  });
  it('雙溶劑任一個是強氫鍵受體就觸發；沒有對應溶劑資料表的溶劑（null）不算', () => {
    expect(carboxylNoteApplies(true, ['mek', 'dmso'])).toBe(true);
    expect(carboxylNoteApplies(true, ['dmso', 'mek'])).toBe(true);
    expect(carboxylNoteApplies(true, ['mek', 'ipa'])).toBe(false);
    expect(carboxylNoteApplies(true, [null, undefined])).toBe(false);
    expect(hasStrongHbaSolvent([])).toBe(false);
  });
  it('加註文字逐字', () => {
    expect(CARBOXYL_SOLUBILITY_NOTE).toBe('這個聚合物含羧酸，在醯胺類或 DMSO 溶劑中靠強氫鍵與酸鹼作用溶解，HSP 沒有反映這種作用，RED 可能明顯偏大；實際可能可溶');
  });
});

// ---------- 結果頁溶解性那一格 ----------
const reply = (solventIds: (string | null)[], red = 2.92) => ({
  polymer: { status: 'ok', quantities: {}, reasons: {} },
  r0Default: true,
  solvent: { status: 'ok', components: solventIds.map((id, i) => ({ label: `s${i}`, solventId: id, volumeFraction: 1 / solventIds.length })) },
  ra: { value: 15.46, unit: 'MPa^0.5', source: '', status: 'predicted' },
  r0: { value: 5.3, unit: 'MPa^0.5', source: '', status: 'default' },
  red: { value: red, unit: '', source: '', status: 'predicted' },
  chi: { value: 2.89, unit: '', source: '', status: 'predicted' },
  bookCenter: { ra: { value: null, unit: '', source: '', status: 'missing' }, red: { value: null, unit: '', source: '', status: 'missing' } },
  bookDistance: { value: null, unit: '', source: '', status: 'missing' },
  tableMatch: null,
  judgement: { overall: '可能不易溶解（參考）（R0 為預設值）', parts: [{ basis: 'red', text: `RED ＝ ${red}：1 以上，親和較低` }], note: '參考趨勢', rule: '只看相對距離 RED：小於 1 可能可溶，1 以上可能不易溶解' },
  reasons: {},
  notes: ['溶劑的 HSP 是 25 °C 的值'],
  temperatureK: 298.15,
});
const cell = (solventIds: (string | null)[], hasAcid: boolean, red = 2.92) => judgementItem('sol-p|s', '溶解性', reply(solventIds, red) as never, 'p', hasAcid);
const noteLines = (it: ReturnType<typeof cell>) => (it.details ?? []).filter((d) => d === CARBOXYL_SOLUBILITY_NOTE);

describe('結果頁溶解性那一格的說明', () => {
  it('含羧酸＋NMP：說明多一行加註，meta 標 carboxylNote', () => {
    const it = cell(['nmp'], true);
    expect(noteLines(it)).toHaveLength(1);
    expect(it.meta?.carboxylNote).toBe(true);
  });
  it('含羧酸＋MEK、只含醯胺＋NMP：沒有加註、meta 沒有 carboxylNote', () => {
    for (const it of [cell(['mek'], true), cell(['nmp'], false)]) {
      expect(noteLines(it)).toHaveLength(0);
      expect(it.meta).toEqual({ red: 2.92, r0Default: true, polymerId: 'p' });
    }
  });
  it('雙溶劑含 DMSO：加註', () => {
    expect(noteLines(cell(['mek', 'dmso'], true))).toHaveLength(1);
    expect(noteLines(cell(['mek', 'ipa'], true))).toHaveLength(0);
  });
  it('數值與判定不變：有無加註時，值、狀態、RED、其餘說明逐字相同（只多一行加註）', () => {
    const on = cell(['nmp'], true);
    const off = cell(['nmp'], false);
    expect(on.value).toBe(off.value);
    expect(on.status).toBe(off.status);
    expect(on.meta?.red).toBe(off.meta?.red);
    expect((on.details ?? []).filter((d) => d !== CARBOXYL_SOLUBILITY_NOTE)).toEqual(off.details);
    expect(on.value).toContain('可能不易溶解（參考）');
    expect(on.value).toContain('2.92');
  });
});

// ---------- 優化頁 A2 ----------
const solRow = (carboxylNote: boolean, red = 2.92): FormulaEntry => ({
  place: 'solubility',
  item: { key: 'sol-f-p1', label: '溶解性', value: `可能不易溶解（參考）（RED ${red.toFixed(2)}）`, meta: { red, r0Default: true, polymerId: 'p1', ...(carboxylNote ? { carboxylNote: true } : {}) } },
});
const hspRow: DetailEntry = { group: 'solvent', table: 'main', row: 'x', rowOrder: 0, col: 'p1', colLabel: '聚合物', colOrder: 0, item: { key: 'hsp-p1', label: 'HSP', value: '1', meta: { hasPm: true } } };
const input = (f: FormulaEntry[]): RuleInput => ({ formula: f, detail: [hspRow], conversionText: '100', cureTempText: '', solidIds: new Set(['p1']) });

describe('優化頁 A2', () => {
  it('觸發加註時：同一列加註同一段文字，建議改成「實際溶解確認」，不再寫換溶劑', () => {
    const a2 = evaluateRules(input([solRow(true)])).find((s) => s.rule === 'A2')!;
    expect(a2.advice).toBe(CARBOXYL_A2_ADVICE);
    expect(a2.advice).toContain('實際溶解確認');
    expect(a2.advice).not.toContain('溶劑建議');
    expect(a2.note).toBe(CARBOXYL_SOLUBILITY_NOTE);
    expect(a2.basis.text).toBe('RED 2.92（1 以上可能不易溶解（參考））'); // 依據的數值不變
  });
  it('沒有觸發加註時：和 P8-31 完全相同（建議看 B 溶劑建議，沒有補充說明）', () => {
    const a2 = evaluateRules(input([solRow(false)])).find((s) => s.rule === 'A2')!;
    expect(a2.advice).toBe('這個溶劑可能溶不了，見下方 B 溶劑建議');
    expect(a2.note).toBeUndefined();
  });
  it('RED 小於 1 不出現 A2（加註與否都一樣）', () => {
    expect(evaluateRules(input([solRow(true, 0.5)])).map((s) => s.rule)).not.toContain('A2');
  });
});

// ---------- 優化頁 B ----------
describe('優化頁 B 的列旁標記', () => {
  it('標記預設收合（只看到「含羧酸」），說明文字點開才出現；標記是按鈕，狀態用 aria-expanded', () => {
    const html = renderToStaticMarkup(createElement(CarboxylMark));
    expect(html).toContain('含羧酸');
    expect(html).toContain('aria-expanded="false"');
    expect(html).not.toContain(CARBOXYL_SOLUBILITY_NOTE);
  });
  it('候選列：聚合物含羧酸時，含強氫鍵受體溶劑的列（單一或雙溶劑）才標；其他列不標', () => {
    const mark = (acid: boolean, ids: string[]) => acid && hasStrongHbaSolvent(ids);
    expect(mark(true, ['nmp'])).toBe(true);
    expect(mark(true, ['mek', 'dmf'])).toBe(true);
    expect(mark(true, ['mek', 'toluene'])).toBe(false);
    expect(mark(false, ['nmp'])).toBe(false);
  });
});
