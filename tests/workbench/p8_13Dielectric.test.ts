// 任務 P8-13：介電常數的方法名稱顯示（Bouteloup 2019 片段式模型）。
import { describe, expect, it } from 'vitest';
import { methodText } from '../../src/ui/engine/propertyRows';
import { DIELECTRIC_MISSING_NOTE } from '../../src/ui/engine/propertyRows';

describe('P8-13 介電常數方法顯示', () => {
  it('Bouteloup 2019 顯示方法名稱；文獻值與新方法不變', () => {
    expect(methodText('bouteloup2019')).toContain('Bouteloup & Mathieu 2019');
    expect(methodText('literature')).toBe('方法：文獻值');
    expect(methodText('newMethod')).toBe('方法：RDKit 3D 描述值＋文獻資料校準');
    expect(methodText('book')).toBe('方法：書的方法');
    expect(methodText('unknown')).toBe('');
  });

  it('缺值說明寫出使用順序：實測值、Bouteloup、描述值估算', () => {
    expect(DIELECTRIC_MISSING_NOTE).toMatch(/實測值（文獻值）.*Bouteloup 2019.*描述值估算/);
  });
});
