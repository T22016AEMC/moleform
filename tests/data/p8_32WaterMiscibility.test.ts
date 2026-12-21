// 任務 P8-32：solvents.csv 的 water_miscibility（文字值）、格式檢查、資料庫溶劑分頁的「與水互溶」欄。
import { describe, expect, it } from 'vitest';
import { bundledTexts, loadTables } from '../../src/core/data/load';
import { WATER_MISCIBILITY_TEXT, solventSummaries } from '../../src/core/data/databaseTables';
import { readSolvents } from '../../src/core/data/readers';
import { validateSolvents } from '../../src/core/data/validate';

const rows = loadTables(bundledTexts).tables.solvents.rows;
const classOf = (value: string) => rows.filter((r) => r.property === 'water_miscibility' && r.value === value).map((r) => r.solvent_id).sort();

describe('water_miscibility 資料列', () => {
  it('23 個溶劑各恰好一列，單位「分類」，Claude 審核（使用者委託）', () => {
    const w = rows.filter((r) => r.property === 'water_miscibility');
    expect(w).toHaveLength(23);
    expect(new Set(w.map((r) => r.solvent_id)).size).toBe(23);
    for (const r of w) {
      expect(r.unit).toBe('分類');
      expect(r.review_status).toBe('approved');
      expect(r.notes).toContain('Claude 2026-12-21 審核（使用者委託）');
      expect(r.source).toBe('Claude 依常用溶劑手冊的一般分類整理，2026-12-21');
    }
  });

  it('三種分類的成員', () => {
    expect(classOf('miscible')).toEqual(['acetone', 'dmac', 'dmf', 'dmso', 'ethanol', 'ethyl_lactate', 'gbl', 'ipa', 'nmp', 'pgme', 'thf', 'water']);
    expect(classOf('partial')).toEqual(['cyclohexanone', 'cyclopentanone', 'ethyl_acetate', 'mek', 'pgmea']);
    expect(classOf('immiscible')).toEqual(['2_heptanone', 'anisole', 'butyl_acetate', 'mibk', 'toluene', 'xylene']);
  });

  it('實際資料表通過格式檢查', () => {
    expect(validateSolvents(loadTables(bundledTexts).tables.solvents)).toEqual([]);
  });
});

describe('讀取器與格式檢查', () => {
  const check = (text: string) => validateSolvents(readSolvents(text));
  const withText = (fn: (t: string) => string) => fn(bundledTexts.solvents);

  it('water_miscibility 的值不在三種之內：報錯', () => {
    const issues = check(withText((t) => t.replace('water_miscibility,partial,', 'water_miscibility,sometimes,')));
    expect(issues.some((i) => i.column === 'value' && i.message.includes('water_miscibility 只能是'))).toBe(true);
  });

  it('某溶劑沒有 water_miscibility、或有兩列：報錯', () => {
    const lines = bundledTexts.solvents.split('\n');
    const missing = lines.filter((l) => !(l.startsWith('nmp,') && l.includes(',water_miscibility,'))).join('\n');
    expect(check(missing).some((i) => i.column === 'water_miscibility' && i.message.includes('nmp') && i.message.includes('恰好一列'))).toBe(true);
    const nmpRow = lines.find((l) => l.startsWith('nmp,') && l.includes(',water_miscibility,'))!;
    const dup = bundledTexts.solvents.trimEnd() + '\n' + nmpRow.replace('water_miscibility,miscible,分類,', 'water_miscibility,miscible,分類,25') + '\n';
    expect(check(dup).some((i) => i.column === 'water_miscibility' && i.message.includes('nmp') && i.message.includes('恰好一列'))).toBe(true);
  });

  it('只有 water_miscibility 可以是文字，其他物性的值仍須是數字', () => {
    const bad = withText((t) => t.replace(',density,0.969,', ',density,abc,'));
    expect(check(bad).some((i) => i.column === 'value' && i.message.includes('無法轉成數字'))).toBe(true);
    // 數字照數字讀
    const ok = readSolvents(bundledTexts.solvents).rows.find((r) => r.property === 'density')!;
    expect(typeof ok.value).toBe('number');
  });
});

describe('資料庫溶劑分頁的「與水互溶」', () => {
  const all = solventSummaries(rows);
  it('每個溶劑都有分類，顯示文字為「互溶／部分互溶／不互溶」', () => {
    expect(all).toHaveLength(23);
    expect(all.every((s) => s.waterMiscibility !== null)).toBe(true);
    expect(WATER_MISCIBILITY_TEXT).toEqual({ miscible: '互溶', partial: '部分互溶', immiscible: '不互溶' });
    const text = (id: string) => WATER_MISCIBILITY_TEXT[all.find((s) => s.id === id)!.waterMiscibility!];
    expect(text('nmp')).toBe('互溶');
    expect(text('water')).toBe('互溶');
    expect(text('mek')).toBe('部分互溶');
    expect(text('ethyl_acetate')).toBe('部分互溶');
    expect(text('toluene')).toBe('不互溶');
  });
});
