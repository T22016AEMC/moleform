// 任務 P8-10：共聚物送各單元、可結晶的使用者選擇、新的欄位規則。只檢查資料搬運（不計算化學量）。
import { describe, expect, it } from 'vitest';
import { thermalRequests, unitRequests } from '../../src/ui/engine/propertyRequests';
import { wettingRequest } from '../../src/ui/engine/viscositySurfaceRequests';
import { FIELD_RULES, usedInText } from '../../src/ui/workbench/fieldRules';
import { unitRows } from '../../src/ui/engine/propertyRows';
import type { Component } from '../../src/core/formulation/types';

const units = [
  { smiles: '*C1c2cccc3cccc(c23)C1*', fraction: 30 },
  { smiles: '*CC(*)(C)C(=O)OC', fraction: 70 },
];
const copolymer = {
  id: 's1',
  name: '公開共聚物',
  canonicalSmiles: units[0].smiles,
  category: 'Resin',
  amount: 1,
  polymer: { units, fractionBasis: 'mol' },
} as unknown as Component;

describe('P8-10 請求', () => {
  it('Tm、Td、模數、熱膨脹送共聚物各單元（不以第一種單元代表）', () => {
    const t = thermalRequests(copolymer);
    for (const path of ['/tm', '/td', '/modulus']) {
      const req = t.find((r) => r.path === path);
      expect(req?.body.units).toEqual(units);
      expect(req?.body.fractionBasis).toBe('mol');
    }
    expect(unitRequests(copolymer).find((r) => r.path === '/cte')?.body.units).toEqual(units);
  });

  it('可結晶：沒選＝不送（自動判斷）；是／否送 true／false 給 /tm', () => {
    const tm = (c: Partial<Component>) => thermalRequests({ ...copolymer, polymer: undefined, ...c } as Component).find((r) => r.path === '/tm')?.body;
    expect(tm({})).not.toHaveProperty('crystallizable');
    expect(tm({ crystallizable: 'yes' })?.crystallizable).toBe(true);
    expect(tm({ crystallizable: 'no' })?.crystallizable).toBe(false);
  });

  it('潤濕的固體送共聚物各單元', () => {
    const r = wettingRequest(copolymer, null, { materialId: 'SE-L06' });
    expect((r.request?.body.solid as Record<string, unknown>).units).toEqual(units);
  });

  it('欄位規則：可結晶用在熔點 Tm，預設自動', () => {
    expect(FIELD_RULES.crystallizable.defaultText).toContain('自動');
    expect(usedInText('crystallizable')).toBe('用在：熔點 Tm');
  });

  it('Tm 列帶出方法、可結晶判斷依據與預估誤差；不適用時原因以「不適用」開頭', () => {
    const reply = (body: Record<string, unknown>) => ({ ok: true as const, status: 200, body: { ok: true, ...body } });
    const rows = unitRows(
      {
        '/tm': reply({
          quantity: { value: 500, unit: 'K', source: 'x', status: 'predicted', uncertainty: { value: 35.7 } },
          method: 'newMethod',
          methodNote: '書的 Ym 表缺基團，改用新方法補',
          crystallizable: { verdict: 'yes', reason: '主鏈沒有帶不同取代基的原子（書頁 27）' },
        }),
      },
      true,
    );
    const tm = rows.find((r) => r.key === 'tm');
    expect(tm?.quantity.uncertainty?.value).toBe(35.7);
    expect(tm?.reason).toContain('書頁 27');
    expect(tm?.reason).toContain('新方法');
    const na = unitRows({ '/tm': reply({ quantity: { value: null, unit: 'K', source: 'x', status: 'missing' }, notApplicable: true, message: '不適用：判斷不出能否結晶' }) }, true);
    expect(na.find((r) => r.key === 'tm')?.reason?.startsWith('不適用')).toBe(true);
  });
});
