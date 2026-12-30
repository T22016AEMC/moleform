// 底材表（substrates.csv，任務 P11-1）→ 配方頁「塗佈底材」的選項。只做資料搬運，不計算任何物性；表面能由引擎算。
import { parseCsv } from './csv';

export interface SubstrateOption {
  id: string;
  name: string;
  group: string;
  hmds: boolean;
  metal: boolean;
  /** 沒有公開的表面能，要填接觸角才算 */
  noData: boolean;
  /** 表層厚度欄位的名稱；沒有表層（塊材、金屬）為 null */
  layerLabel: string | null;
  /** 表層厚度的預設值（nm） */
  layerNm: string;
}

export interface SubstrateBase extends SubstrateOption {
  /** 同一底材做過 HMDS 的那一列；不會加 HMDS 的底材為 null */
  withHmds: SubstrateOption | null;
}

export interface SubstrateGroup {
  group: string;
  items: SubstrateBase[];
}

const LAYER_LABEL: Readonly<Record<string, string>> = { oxide: '氧化層厚度', layer: '膜層厚度' };

export function readSubstrates(text: string): SubstrateBase[] {
  const [head, ...rows] = parseCsv(text);
  const records = rows.map((r) => Object.fromEntries(head.map((h, i) => [h, (r[i] ?? '').trim()])));
  const option = (r: Record<string, string>): SubstrateOption => ({
    id: r.id,
    name: r.name,
    group: r.group,
    hmds: r.treatment === 'hmds',
    metal: r.metal === 'yes',
    noData: r.basis === 'none',
    layerLabel: LAYER_LABEL[r.layer_kind] ?? null,
    layerNm: r.layer_nm,
  });
  return records
    .filter((r) => r.treatment !== 'hmds')
    .map((r) => {
      const h = records.find((x) => x.treatment === 'hmds' && x.base_id === r.id);
      return { ...option(r), withHmds: h ? option(h) : null };
    });
}

export function groupSubstrates(list: readonly SubstrateBase[]): SubstrateGroup[] {
  const out: SubstrateGroup[] = [];
  for (const s of list) {
    const g = out.find((x) => x.group === s.group);
    if (g) g.items.push(s);
    else out.push({ group: s.group, items: [s] });
  }
  return out;
}
