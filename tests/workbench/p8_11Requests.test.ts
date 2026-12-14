// 任務 P8-11：網路形成樹脂旗標只做資料搬運（判斷由引擎的反應判定與可結晶規則完成）。
import { describe, expect, it } from 'vitest';
import { thermalRequests } from '../../src/ui/engine/propertyRequests';
import type { Component } from '../../src/core/formulation/types';

const novolac = { id: 's1', name: '公開酚醛', canonicalSmiles: '*Cc1cc(*)ccc1O', category: 'Resin', amount: 1 } as unknown as Component;

describe('P8-11 請求', () => {
  it('每分子官能度 ≥ 3 的交聯樹脂：/tm 帶 networkResin: true；沒有時不送', () => {
    const tm = (resin: boolean) => thermalRequests(novolac, undefined, resin).find((r) => r.path === '/tm')?.body;
    expect(tm(true)?.networkResin).toBe(true);
    expect(tm(false)).not.toHaveProperty('networkResin');
  });

  it('使用者選的可結晶照送（與 networkResin 並存，由引擎決定使用者優先）', () => {
    const body = thermalRequests({ ...novolac, crystallizable: 'yes' } as Component, undefined, true).find((r) => r.path === '/tm')?.body;
    expect(body?.crystallizable).toBe(true);
    expect(body?.networkResin).toBe(true);
  });
});
