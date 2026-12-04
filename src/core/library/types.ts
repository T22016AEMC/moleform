// 本機化合物庫的資料模型（任務 012）。純資料，不含分子量、官能基數量或當量（D09）。

import type { EndGroups, FractionBasis, PolymerSpec, PolymerUnit } from '../polymer/types';

// 任務 015 新增的 polymer 是選用欄位，沒有它的舊版檔案照舊可讀，所以版本維持 1。
export const SCHEMA_VERSION = 1;
export const NAME_MAX = 100;
export const NOTES_MAX = 1000;

export interface Compound {
  /** 隨機唯一碼 */
  id: string;
  /** 名稱，1–100 字 */
  name: string;
  /** RDKit canonical SMILES */
  canonicalSmiles: string;
  /** 使用者畫的 2D Molfile（保留圖面排列）；沒有時為空字串 */
  molfile: string;
  /** 備註，最多 1000 字；沒有時為空字串 */
  notes: string;
  /**
   * 均聚物設定（任務 015，D42）：有值表示這筆是聚合物，canonicalSmiles／molfile 是含兩個連接點的重複單元，
   * Mn 或 DP 擇一。舊版檔案沒有這個欄位，視為一般化合物。
   */
  polymer?: PolymerSpec;
  /**
   * 還沒填分子量的聚合物或共聚物（任務 P8-5）：單元與比例、端基先存，Mw、PDI 等加回配方時再填。
   * 有 polymer（已填分子量）時不會有這個欄位；共聚物仍是一筆（canonicalSmiles 是第一種單元，units 含所有單元）。舊資料沒有，視為沒有。
   */
  polymerSetup?: PolymerSetup;
  /** ISO 時間 */
  createdAt: string;
  updatedAt: string;
}

/** 聚合物的結構設定（不含分子量）：單元與比例、比例基準、端基；都可省略（均聚物、沒有端基） */
export interface PolymerSetup {
  units?: PolymerUnit[];
  fractionBasis?: FractionBasis;
  endGroups?: EndGroups;
}

/** 化合物庫整體格式（匯出檔的內容；schemaVersion 供日後轉換舊資料） */
export interface LibraryFile {
  schemaVersion: number;
  exportedAt: string;
  compounds: Compound[];
}

export type Library = readonly Compound[];

export interface ImportSummary {
  added: number;
  updated: number;
  skipped: number;
  /** 略過的原因（已合併相同原因並附筆數） */
  reasons: string[];
  /** 匯入 SDF 時，結構與現有化合物相同但名稱不同（仍已新增）的名稱 */
  sameStructureNames?: string[];
}

export interface ImportOutcome {
  /** false 表示整個檔案被拒絕（例如不認得的 schemaVersion），library 維持原樣 */
  ok: boolean;
  /** ok 為 false 時的說明 */
  error?: string;
  library: Library;
  summary: ImportSummary;
}

/** 把「新增 N 筆、更新 N 筆、略過 N 筆（原因…）」組成畫面文字 */
export function summaryText(summary: ImportSummary): string {
  const base = `新增 ${summary.added} 筆、更新 ${summary.updated} 筆、略過 ${summary.skipped} 筆`;
  const text = summary.reasons.length ? `${base}（${summary.reasons.join('；')}）` : base;
  const same = summary.sameStructureNames ?? [];
  return same.length ? `${text}；結構重複但名稱不同 ${same.length} 筆（${same.join('、')}）` : text;
}
