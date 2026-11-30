// 任務 P8-4：k／Tg 表的結構（SMILES）附表 src/data/packing_coefficient_k_smiles.csv（原表不動）。
// 只供介面「參考材料 A」下拉選單帶出 A 的 SMILES；計算在引擎（engine/moleform_core/packing_k_smiles.py）。
// 欄位：id（對應原表）、材料名稱（與原表逐字相同）、smiles（留空＝結構有疑義，原因在備註）、依據、review_status（一律 pending）、備註。
import smilesCsv from '../../data/packing_coefficient_k_smiles.csv?raw';
import { parseCsv } from './csv';
import { PACKING_K_ROWS, tableTgOf, type PackingKRow } from './packingCoefficientK';

export const PACKING_K_SMILES_COLUMNS = ['id', '材料名稱', 'smiles', '依據', 'review_status', '備註'] as const;

export interface PackingKSmilesRow {
  id: string;
  name: string;
  smiles: string;
  basis: string;
  reviewStatus: string;
  notes: string;
}

function readRows(text: string): PackingKSmilesRow[] {
  const records = parseCsv(text);
  const header = records[0] ?? [];
  if (header.join(',') !== PACKING_K_SMILES_COLUMNS.join(',')) return [];
  return records
    .slice(1)
    .filter((r) => r.length === PACKING_K_SMILES_COLUMNS.length)
    .map((r) => {
      const [id, name, smiles, basis, reviewStatus, notes] = r.map((s) => s.trim());
      return { id, name, smiles, basis, reviewStatus, notes };
    });
}

export const PACKING_K_SMILES_ROWS: readonly PackingKSmilesRow[] = readRows(smilesCsv);

/** 下拉選單的一列：原表（名稱、結構類別、k、Tg）＋結構附表（SMILES） */
export interface ReferenceChoice {
  row: PackingKRow;
  smiles: string;
  smilesNote: string;
  /** 表內 Tg 是單一數值時的 °C；範圍或空白時為 null（畫面顯示原文） */
  singleTgC: number | null;
}

export function referenceChoices(): ReferenceChoice[] {
  return PACKING_K_ROWS.map((row) => {
    const s = PACKING_K_SMILES_ROWS.find((x) => x.id === row.id);
    const t = tableTgOf(row);
    return {
      row,
      smiles: s?.smiles ?? '',
      smilesNote: s?.notes ?? '',
      singleTgC: t.status === 'ok' && row.tgLowerC === row.tgUpperC ? t.tgC : null,
    };
  });
}

export function referenceChoice(id: string): ReferenceChoice | null {
  return referenceChoices().find((c) => c.row.id === id) ?? null;
}
