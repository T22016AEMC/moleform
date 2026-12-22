import { describe, expect, it } from 'vitest';
import { getRDKit } from '../../src/core/rdkit/loader';
import { bundledTexts, checkAllTables, loadTables } from '../../src/core/data/load';
import { describeIssues } from './helpers';

// 對 src/data 的實際檔案做格式檢查。
describe('src/data 實際資料表', () => {
  it('標題列正確，格式、出處、唯一性與 SMARTS 檢查全部通過', async () => {
    const RDKit = await getRDKit();
    expect(describeIssues(checkAllTables(RDKit, bundledTexts))).toEqual([]);
  });

  it('資料列數：官能基 39 列、反應規則 55 列（任務 016、P7-1A、P7-1B、P7-1C、P7-2）、溶劑 232 列（任務 P8-1、D72；P8-10 加熔點、表面張力與 γd、γp 35 列），基團貢獻只有標題列', () => {
    const { tables } = loadTables(bundledTexts);
    expect(tables.functionalGroups.rows).toHaveLength(39);
    expect(tables.functionalGroups.rows.slice(0, 2).map((r) => r.id)).toEqual(['hydroxyl.phenolic', 'ether.epoxide']);
    expect(tables.reactionRules.rows).toHaveLength(55);
    expect(tables.reactionRules.rows[0].id).toBe('epoxy+phenol');
    // P7-1A、P7-1B、P7-1C、P7-2 新增列一律 pending（D17、D22）
    expect(tables.functionalGroups.rows.slice(2).every((r) => r.review_status === 'pending')).toBe(true);
    expect(tables.reactionRules.rows.slice(1).every((r) => r.review_status === 'pending')).toBe(true);
    expect(tables.groupContributions.rows).toHaveLength(0);
    expect(tables.solvents.rows).toHaveLength(264); // 任務 P8-12：補 PGMEA、PGME、環戊酮、DMSO 的總表面張力；P8-32：23 個溶劑各加一列 water_miscibility；P8-36：補 5 列 25 °C 前後的黏度（pending）
    // 溶劑資料依 D72 先 pending；任務 P8-12：Claude 受使用者委託審核的列（熔點、已核對的表面張力）改 approved（D17 補註）
    expect(tables.solvents.rows.every((r) => r.review_status === "pending" || r.review_status === "approved")).toBe(true);
    // 任務 P8-13：PGMEA、PGME 的總表面張力也改 approved（D17 補註）
    expect(tables.solvents.rows.filter((r) => r.review_status === "approved")).toHaveLength(23 + 19 + 10 + 2 + 23);
  });

  it('四個檔案都以 UTF-8 BOM 開頭（Excel 可直接開啟中文）', () => {
    for (const text of Object.values(bundledTexts)) {
      expect(text.charCodeAt(0)).toBe(0xfeff);
    }
  });
});
