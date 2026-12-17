// 共聚物 3D 組裝（任務 P8-28 第 12～15 點，D05 補註）：把各單元依單元清單順序頭尾相接，成為一段示意結構。
//  - 每種單元一個；單元 i 的「尾」* 與單元 i＋1 的「頭」* 拿掉，兩個連接點原本接的原子以單鍵相連。
//  - 頭尾判定：有 [*:1]、[*:2] 時 :1 是頭、:2 是尾；沒有編號時 SMILES 中先出現的 * 是頭（與 analyzeRepeatUnit 的規則相同）。
//  - 整段兩端剩下的兩個 * 換成甲基（與單元片段 capRepeatUnit 相同的做法）；端基不接。
//  - 不代表組成比例，也不代表實際序列（隨機共聚物的單元順序沒有定義）。
// 做法：以 RDKit 的 CommonChem JSON 組合原子與鍵（保留原子元素、電荷與隱含氫），不經過 SMILES 字串拼接，所以任何位置的 * 都能處理。
// 純 TypeScript（需傳入 RDKit）。
import type { CommonChemAtom, CommonChemBond, CommonChemJson, CommonChemMolecule, RDKitModule } from '../rdkit/types';
import { analyzeRepeatUnit, ELEMENTS, hillFormula } from './repeatUnit';

/** 組裝後每個原子的來源（0 起算，順序與 molblock 的原子順序相同） */
export interface AssembledAtom {
  /** 來自第幾個單元（1 起算，與畫面上的「單元 N」相同） */
  unit: number;
  /** 在原單元中的原子編號（1 起算，與該單元的 2D 圖相同）；封端甲基碳是原單元連接點的編號 */
  atom: number;
  /** 整段兩端的封端甲基碳（原本是連接點） */
  capped: boolean;
}

export interface UnitAssembly {
  /** 組裝後的 canonical SMILES（比較結構用） */
  canonicalSmiles: string;
  /** 分子式（Hill 順序，含氫） */
  formula: string;
  /** V2000 Molfile（2D 座標，原子順序與 atoms 相同），交給 3D 構象產生器 */
  molblock: string;
  /** 兩端的封端甲基碳（0 起算） */
  cappedAtoms: number[];
  atoms: AssembledAtom[];
  /** 各單元的原子在組裝後的編號：unitAtomIndex[u][原單元原子編號 0 起算] ＝ 組裝後編號（連接點為 -1；兩端封端者為封端甲基碳） */
  unitAtomIndex: number[][];
  /** 單元數 */
  unitCount: number;
}

/** 失敗位置：某個單元，或單元 after 與單元 after＋1 之間的連接處（皆 1 起算） */
export type AssemblyWhere = { kind: 'unit'; unit: number } | { kind: 'join'; after: number } | { kind: 'whole' };
export type AssemblyOutcome = { ok: true; assembly: UnitAssembly } | { ok: false; message: string; where: AssemblyWhere };

const failAt = (where: AssemblyWhere, message: string): AssemblyOutcome => ({ ok: false, message, where });
const unitFail = (unit: number, message: string): AssemblyOutcome => failAt({ kind: 'unit', unit }, `單元 ${unit}：${message}`);

interface ParsedUnit {
  molecule: CommonChemMolecule;
  head: number;
  tail: number;
  /** 連接點原子連到的原子 */
  headNeighbor: number;
  tailNeighbor: number;
}

/** 讀一個單元：恰好兩個連接點，各以單鍵接在一個原子上 */
function parseUnit(RDKit: RDKitModule, smiles: string, unit: number): { ok: true; parsed: ParsedUnit } | { ok: false; outcome: AssemblyOutcome } {
  const analysis = analyzeRepeatUnit(RDKit, smiles);
  if (!analysis.ok) return { ok: false, outcome: unitFail(unit, analysis.problem.message) };
  const mol = RDKit.get_mol(smiles.trim());
  if (!mol) return { ok: false, outcome: unitFail(unit, '無法解析這個重複單元。') };
  try {
    const molecule = (JSON.parse(mol.get_json()) as CommonChemJson).molecules[0];
    const dummies = molecule.atoms.map((a, i) => ((a.z ?? 6) === 0 ? i : -1)).filter((i) => i >= 0);
    if (dummies.length !== 2) return { ok: false, outcome: unitFail(unit, `需要恰好兩個連接點（*），目前有 ${dummies.length} 個。`) };
    // attachmentOrder[k] 是第 k 個連接點（依原子順序）的編號：1 是頭、2 是尾
    const [d0, d1] = dummies;
    const [head, tail] = analysis.attachmentOrder[0] === 1 ? [d0, d1] : [d1, d0];
    const neighborOf = (star: number, name: string): { ok: true; atom: number } | { ok: false; outcome: AssemblyOutcome } => {
      const bonds = molecule.bonds.filter((b) => b.atoms[0] === star || b.atoms[1] === star);
      if (bonds.length !== 1) return { ok: false, outcome: unitFail(unit, `${name}連接點（*）必須只接一個原子，無法用單鍵組裝。`) };
      const order = bonds[0].bo ?? 1;
      if (order !== 1) return { ok: false, outcome: unitFail(unit, `${name}連接點（*）接在${order === 2 ? '雙鍵' : order === 3 ? '三鍵' : '芳香鍵或環'}上，無法用單鍵組裝。`) };
      return { ok: true, atom: bonds[0].atoms[0] === star ? bonds[0].atoms[1] : bonds[0].atoms[0] };
    };
    const hn = neighborOf(head, '頭端');
    if (!hn.ok) return hn;
    const tn = neighborOf(tail, '尾端');
    if (!tn.ok) return tn;
    return { ok: true, parsed: { molecule, head, tail, headNeighbor: hn.atom, tailNeighbor: tn.atom } };
  } finally {
    mol.delete();
  }
}

/** 把頭尾相接的兩個原子上與立體化學有關的標記拿掉（連接處的鄰接順序改變，示意結構不保留該處的手性） */
function withoutStereo(atom: CommonChemAtom): CommonChemAtom {
  const { stereo: _stereo, ...rest } = atom;
  return rest;
}

/** 依單元清單順序組裝；units 是各單元的 SMILES（含兩個 *），至少兩個 */
export function assembleCopolymerUnits(RDKit: RDKitModule, units: readonly string[]): AssemblyOutcome {
  if (units.length < 2) return failAt({ kind: 'whole' }, '共聚物至少需要兩個單元才能組裝。');
  const parsed: ParsedUnit[] = [];
  for (let i = 0; i < units.length; i++) {
    const r = parseUnit(RDKit, units[i], i + 1);
    if (!r.ok) return r.outcome;
    parsed.push(r.parsed);
  }

  const atoms: CommonChemAtom[] = [];
  const bonds: CommonChemBond[] = [];
  const origin: AssembledAtom[] = [];
  const cappedAtoms: number[] = [];
  const unitAtomIndex: number[][] = [];
  const joinStereoStrip = new Set<number>();

  // 原子：每個單元依原順序加入；單元之間的連接點（單元 1 以外的頭、最後單元以外的尾）略過，整段兩端的連接點變成甲基碳
  parsed.forEach((p, u) => {
    const map: number[] = [];
    const isFirst = u === 0;
    const isLast = u === parsed.length - 1;
    p.molecule.atoms.forEach((atom, i) => {
      const isHead = i === p.head;
      const isTail = i === p.tail;
      if ((isHead && !isFirst) || (isTail && !isLast)) {
        map.push(-1);
        return;
      }
      map.push(atoms.length);
      if (isHead || isTail) {
        atoms.push({ z: 6, impHs: 3 }); // 封端甲基碳（與 capRepeatUnit 相同：* 換成 C，補氫）
        cappedAtoms.push(atoms.length - 1);
        origin.push({ unit: u + 1, atom: i + 1, capped: true });
      } else {
        atoms.push({ ...atom });
        origin.push({ unit: u + 1, atom: i + 1, capped: false });
      }
    });
    unitAtomIndex.push(map);
  });

  // 鍵：單元內的鍵照搬（連到被略過的連接點的鍵除外）；相鄰單元的連接處用單鍵相連
  parsed.forEach((p, u) => {
    const map = unitAtomIndex[u];
    for (const bond of p.molecule.bonds) {
      const [a, b] = bond.atoms;
      if (map[a] < 0 || map[b] < 0) continue;
      const { stereo: _s, ...rest } = bond;
      bonds.push({ ...rest, atoms: [map[a], map[b]] });
    }
  });
  for (let u = 0; u + 1 < parsed.length; u++) {
    const tailAtom = unitAtomIndex[u][parsed[u].tailNeighbor];
    const headAtom = unitAtomIndex[u + 1][parsed[u + 1].headNeighbor];
    if (tailAtom < 0 || headAtom < 0) return failAt({ kind: 'join', after: u + 1 }, `單元 ${u + 1} 與單元 ${u + 2} 的連接處：連接點旁的原子不存在，無法相連。`);
    bonds.push({ atoms: [tailAtom, headAtom] });
    joinStereoStrip.add(tailAtom);
    joinStereoStrip.add(headAtom);
  }
  for (const i of joinStereoStrip) atoms[i] = withoutStereo(atoms[i]);

  // 交給 RDKit 做原子價與芳香性檢查（不帶 extensions，芳香性由 RDKit 重新判斷）
  const json = JSON.stringify({ commonchem: { version: 10 }, defaults: { atom: { z: 6, impHs: 0, chg: 0, nRad: 0, isotope: 0, stereo: 'unspecified' }, bond: { bo: 1, stereo: 'unspecified' } }, molecules: [{ atoms, bonds }] });
  let mol;
  try {
    mol = RDKit.get_mol(json);
  } catch {
    mol = null;
  }
  if (!mol || !mol.is_valid()) {
    mol?.delete();
    return failAt({ kind: 'whole' }, '組裝後的結構無法解析（原子價或鍵結不合），請檢查各單元的連接點位置。');
  }
  try {
    const canonicalSmiles = mol.get_smiles();
    const molblock = mol.get_molblock();
    const withH = RDKit.get_mol(canonicalSmiles);
    if (!withH) return failAt({ kind: 'whole' }, '組裝後的結構無法解析。');
    const counts = new Map<string, number>();
    try {
      withH.add_hs_in_place();
      for (const atom of (JSON.parse(withH.get_json()) as CommonChemJson).molecules[0].atoms) {
        const symbol = ELEMENTS[atom.z ?? 6] ?? `#${atom.z}`;
        counts.set(symbol, (counts.get(symbol) ?? 0) + 1);
      }
    } finally {
      withH.delete();
    }
    // 原子順序檢查：molblock 的原子數與元素須與組裝時相同（3D 與反應原子的編號都靠這個順序）
    const lines = molblock.split(/\r?\n/);
    const n = parseInt(lines[3].slice(0, 3), 10);
    const sameOrder = n === atoms.length && atoms.every((a, i) => (ELEMENTS[a.z ?? 6] ?? '') === lines[4 + i].slice(31, 34).trim());
    if (!sameOrder) return failAt({ kind: 'whole' }, '組裝後的原子順序與預期不一致，無法對應各單元的原子。');
    return { ok: true, assembly: { canonicalSmiles, formula: hillFormula(counts), molblock, cappedAtoms, atoms: origin, unitAtomIndex, unitCount: units.length } };
  } finally {
    mol.delete();
  }
}

/** 單元 u（0 起算）的原子編號（0 起算）→ 組裝後的原子編號；連接點與不存在者略過 */
export function mapUnitAtoms(assembly: UnitAssembly, unit: number, atoms: readonly number[]): number[] {
  const map = assembly.unitAtomIndex[unit] ?? [];
  return atoms.map((a) => map[a] ?? -1).filter((i) => i >= 0);
}

/** 3D 點選原子時的說明：屬於哪個單元的第幾號原子（編號與該單元的 2D 圖相同） */
export function describeAssembledAtom(assembly: Pick<UnitAssembly, 'atoms'>, index: number): string {
  const a = assembly.atoms[index];
  if (!a) return '';
  return a.capped ? `單元 ${a.unit} 的連接點（整段端點，換成甲基）` : `單元 ${a.unit} 的第 ${a.atom} 號原子`;
}
