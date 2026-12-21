// 含羧酸聚合物的溶解性加註（任務 P8-33，D77 補註）：只判斷「要不要加註」，不計算任何數值。
// 觸發條件（兩個都成立）：(1) 聚合物在任一重複單元上有羧酸基 –COOH（SMARTS [CX3](=O)[OX2H1]）；
// (2) 溶劑（或雙溶劑任一個）是強氫鍵受體：NMP、DMAc、DMF、DMSO（依溶劑資料表的 solvent_id 判斷）。
// 觸發時只在結果頁溶解性的說明、優化頁 A2 與 B 加一段文字；RED 與可溶／不易溶解的判定照算，不受影響。
// 出處：P8-32 的聚醯胺酸／NMP 診斷（docs/reports/P8-32-結果.md 第三部分）：Hansen 方法把予體與受體合成一個 δH，不反映這種酸鹼作用。
import type { RDKitModule } from '../rdkit/types';

export const CARBOXYL_SMARTS = '[CX3](=O)[OX2H1]';

/** 強氫鍵受體溶劑（溶劑資料表 solvent_id） */
export const STRONG_HBA_SOLVENT_IDS: readonly string[] = ['nmp', 'dmac', 'dmf', 'dmso'];

/** 結果頁溶解性說明、優化頁 A2 與 B 的加註文字（逐字） */
export const CARBOXYL_SOLUBILITY_NOTE = '這個聚合物含羧酸，在醯胺類或 DMSO 溶劑中靠強氫鍵與酸鹼作用溶解，HSP 沒有反映這種作用，RED 可能明顯偏大；實際可能可溶';

/** A2 觸發加註時的建議（取代「建議換溶劑」） */
export const CARBOXYL_A2_ADVICE = '建議實際溶解確認';

export const isStrongHbaSolvent = (solventId: string | null | undefined): boolean => solventId != null && STRONG_HBA_SOLVENT_IDS.includes(solventId);

/** 溶劑清單（單一或雙溶劑的 solvent_id；找不到對應溶劑資料表的溶劑是 null）裡有沒有強氫鍵受體 */
export const hasStrongHbaSolvent = (solventIds: readonly (string | null | undefined)[]): boolean => solventIds.some(isStrongHbaSolvent);

/** 兩個條件都成立才加註 */
export const carboxylNoteApplies = (polymerHasCarboxylicAcid: boolean, solventIds: readonly (string | null | undefined)[]): boolean =>
  polymerHasCarboxylicAcid && hasStrongHbaSolvent(solventIds);

/** 單一結構（SMILES，可含連接點 *）有沒有羧酸基；結構解析失敗回傳 false */
export function smilesHasCarboxylicAcid(RDKit: RDKitModule, smiles: string): boolean {
  let mol = null;
  let query = null;
  try {
    mol = RDKit.get_mol(smiles);
    if (!mol || !mol.is_valid()) return false;
    query = RDKit.get_qmol(CARBOXYL_SMARTS);
    if (!query || !query.is_valid()) return false;
    const parsed = JSON.parse(mol.get_substruct_matches(query)) as unknown;
    return Array.isArray(parsed) && parsed.length > 0;
  } catch {
    return false;
  } finally {
    query?.delete();
    mol?.delete();
  }
}

/** 聚合物任一重複單元有羧酸基（共聚物：每個單元都檢查） */
export const anyHasCarboxylicAcid = (RDKit: RDKitModule, smilesList: readonly string[]): boolean => smilesList.some((s) => smilesHasCarboxylicAcid(RDKit, s));
