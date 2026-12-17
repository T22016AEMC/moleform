// 注意：scripts/golden/export-molGraph.ts 會掃描 tests/**/*.test.ts 內的單引號字串當作 SMILES 候選，本檔一律使用雙引號。
// 共聚物 3D 組裝測試（任務 P8-28 第 12～15 點，D05 補註）：頭尾相接、分子式、頭尾判定、原子對應、失敗回報。
// 只檢查程式照規則運作，不判斷化學正確性（D17）；用公開代表結構（D75）。
import { beforeAll, describe, expect, it } from "vitest";
import { Molecule, Resources } from "openchemlib";
import { ConformerSession } from "../../src/core/conformer/session";
import { BACKBONE_TEMPLATES } from "../../src/core/data/backboneTemplates";
import { analyzeRepeatUnit } from "../../src/core/polymer/repeatUnit";
import { assembleCopolymerUnits, describeAssembledAtom, mapUnitAtoms, type UnitAssembly } from "../../src/core/polymer/unitAssembly";
import { getRDKit } from "../../src/core/rdkit/loader";
import type { RDKitModule } from "../../src/core/rdkit/types";
import { validateStructure } from "../../src/core/structure/validate";

let RDKit: RDKitModule;
beforeAll(async () => {
  Resources.registerFromNodejs();
  RDKit = await getRDKit();
});

const UNIT_ETHYLENE = "[*:1]CC[*:2]";
const UNIT_STYRENE = "[*:1]CC([*:2])c1ccccc1";

function assemble(units: string[]): UnitAssembly {
  const r = assembleCopolymerUnits(RDKit, units);
  if (!r.ok) throw new Error(r.message);
  return r.assembly;
}
const canonical = (smiles: string) => {
  const v = validateStructure(RDKit, smiles);
  expect(v.valid).toBe(true);
  return v.canonicalSmiles;
};
const formulaOf = (unit: string) => {
  const a = analyzeRepeatUnit(RDKit, unit);
  if (!a.ok) throw new Error(a.problem.message);
  return a.formula;
};
const symbolsOf = (molblock: string) => {
  const lines = molblock.split("\n");
  const n = parseInt(lines[3].slice(0, 3), 10);
  return Array.from({ length: n }, (_, i) => lines[4 + i].slice(31, 34).trim());
};

describe("組裝：分子式＝兩單元相加、扣掉兩個 *、補兩個甲基", () => {
  it("[*:1]CC[*:2] 與 [*:1]CC([*:2])c1ccccc1", () => {
    const a = assemble([UNIT_ETHYLENE, UNIT_STYRENE]);
    expect(formulaOf(UNIT_ETHYLENE)).toBe("C2H4");
    expect(formulaOf(UNIT_STYRENE)).toBe("C8H8");
    expect(a.formula).toBe("C12H18"); // C2H4 + C8H8 + 兩個 CH3（C2H6）
    // 結構：CH3–CH2CH2–CH2CH(Ph)–CH3
    expect(a.canonicalSmiles).toBe(canonical("CCCCC(C)c1ccccc1"));
    expect(a.cappedAtoms).toHaveLength(2);
    expect(a.unitCount).toBe(2);
  });

  it("三個單元：每增加一個單元就多一個重複單元的組成，端點仍只有兩個甲基", () => {
    const MMA = "*CC(*)(C)C(=O)OC";
    const a = assemble([UNIT_ETHYLENE, UNIT_STYRENE, MMA]);
    expect(formulaOf(MMA)).toBe("C5H8O2");
    expect(a.formula).toBe("C17H26O2"); // C2H4 + C8H8 + C5H8O2 + C2H6
    expect(a.cappedAtoms).toHaveLength(2);
    expect(a.atoms.filter((x) => x.capped)).toHaveLength(2);
  });

  it("原子數＝各單元原子數 − 連接點（兩端的連接點留作甲基）", () => {
    const a = assemble([UNIT_ETHYLENE, UNIT_STYRENE]);
    expect(symbolsOf(a.molblock)).toHaveLength(2 + 8 + 2); // C2 + C8 + 兩個甲基碳（重原子）
    expect(symbolsOf(a.molblock).every((s) => s === "C")).toBe(true);
  });
});

describe("頭尾判定", () => {
  it("有編號：:1 是頭、:2 是尾——[*:2]…[*:1] 的單元反過來接", () => {
    // 單元 1：頭 :1 在分支碳那端、尾 :2 在 CH2 那端；單元 2 不對稱，頭尾寫反時連接方向也反
    const u1 = "[*:1]C(C)CC[*:2]";
    const forward = assemble([u1, "[*:1]CC(c1ccccc1)CC[*:2]"]); // 單元 2 的頭（CH2 緊鄰 CHPh 那端）接單元 1 的尾
    const reversed = assemble([u1, "[*:2]CC(c1ccccc1)CC[*:1]"]); // 編號相反：頭在 CH2CH2 那端
    expect(forward.canonicalSmiles).toBe(canonical("CC(C)CCCC(c1ccccc1)CCC"));
    expect(reversed.canonicalSmiles).toBe(canonical("CC(C)CCCCC(c1ccccc1)CC"));
    expect(forward.canonicalSmiles).not.toBe(reversed.canonicalSmiles);
    expect(forward.formula).toBe(reversed.formula);
  });

  it("沒編號：SMILES 中先出現的 * 是頭", () => {
    const a = assemble(["*C(C)CC*", "*CC(c1ccccc1)C*"]);
    const numbered = assemble(["[*:1]C(C)CC[*:2]", "[*:1]CC(c1ccccc1)C[*:2]"]);
    expect(a.canonicalSmiles).toBe(numbered.canonicalSmiles);
  });

  it("單元順序決定連接順序：A、B 與 B、A 分子式相同、結構不同", () => {
    const ab = assemble(["*C(C)CC*", "*CC(c1ccccc1)C*"]);
    const ba = assemble(["*CC(c1ccccc1)C*", "*C(C)CC*"]);
    expect(ab.formula).toBe(ba.formula);
    expect(ab.canonicalSmiles).not.toBe(ba.canonicalSmiles);
  });

  it("兩個連接點接在同一個原子上也能組裝", () => {
    const a = assemble(["[*:1]C([*:2])(C)c1ccccc1", UNIT_ETHYLENE]);
    expect(a.formula).toBe("C12H18"); // C8H8 + C2H4 + C2H6
  });
});

describe("原子對應：每個原子屬於哪個單元", () => {
  it("atoms 記錄單元與原單元原子編號；封端甲基碳標為端點", () => {
    const a = assemble([UNIT_ETHYLENE, UNIT_STYRENE]);
    expect(a.atoms).toHaveLength(12);
    expect(a.atoms.filter((x) => x.unit === 1)).toHaveLength(3); // 單元 1：2 個碳＋1 個端點甲基
    expect(a.atoms.filter((x) => x.unit === 2)).toHaveLength(9); // 單元 2：8 個碳＋1 個端點甲基
    const caps = a.cappedAtoms.map((i) => a.atoms[i]);
    expect(caps.map((c) => c.unit).sort()).toEqual([1, 2]);
    expect(caps.every((c) => c.capped)).toBe(true);
  });

  it("單元的原子編號（原單元 0 起算）可對到組裝後的編號，元素相同", () => {
    const a = assemble([UNIT_ETHYLENE, UNIT_STYRENE]);
    // 單元 2 的苯環碳（原單元 SMILES 順序：* C C * c1ccccc1 → 索引 4–9）
    const mapped = mapUnitAtoms(a, 1, [4, 5, 6, 7, 8, 9]);
    expect(mapped).toHaveLength(6);
    const lines = a.molblock.split("\n");
    for (const i of mapped) expect(lines[4 + i].slice(31, 34).trim()).toBe("C");
    expect(mapped.every((i) => a.atoms[i].unit === 2)).toBe(true);
    // 連接點不在對應表內（-1，被略過）
    expect(mapUnitAtoms(a, 0, [0]).length).toBe(1); // 單元 1 的頭是整段端點，變成甲基碳，保留
    expect(mapUnitAtoms(a, 0, [3])).toEqual([]); // 單元 1 的尾已與單元 2 相連，不再是原子
  });

  it("點選原子的說明寫出單元（「單元 2 的…」）", () => {
    const a = assemble([UNIT_ETHYLENE, UNIT_STYRENE]);
    const idx = mapUnitAtoms(a, 1, [4])[0];
    expect(describeAssembledAtom(a, idx)).toBe("單元 2 的第 5 號原子");
    expect(describeAssembledAtom(a, a.cappedAtoms[0])).toMatch(/^單元 [12] 的連接點/);
  });
});

describe("失敗要寫明是哪個單元或哪個連接處", () => {
  it("單元沒有連接點", () => {
    const r = assembleCopolymerUnits(RDKit, [UNIT_ETHYLENE, "CCO"]);
    expect(r.ok).toBe(false);
    if (!r.ok) {
      expect(r.where).toEqual({ kind: "unit", unit: 2 });
      expect(r.message).toMatch(/^單元 2：/);
    }
  });

  it("連接點接在雙鍵上，無法用單鍵組裝，並寫明單元", () => {
    const r = assembleCopolymerUnits(RDKit, [UNIT_ETHYLENE, "*=CC*"]);
    expect(r.ok).toBe(false);
    if (!r.ok) {
      expect(r.where).toEqual({ kind: "unit", unit: 2 });
      expect(r.message).toContain("單元 2");
      expect(r.message).toContain("雙鍵");
    }
  });

  it("單元少於兩個", () => {
    const r = assembleCopolymerUnits(RDKit, [UNIT_ETHYLENE]);
    expect(r.ok).toBe(false);
  });
});

describe("組裝後能產生 3D（OpenChemLib）", () => {
  it("兩單元與骨架範本的組合：構象與最佳化", () => {
    const t = BACKBONE_TEMPLATES;
    const pairs: [string, string][] = [[UNIT_ETHYLENE, UNIT_STYRENE], [t[0].unitSmiles, t[1].unitSmiles]];
    for (const [x, y] of pairs) {
      const a = assemble([x, y]);
      const batch = new ConformerSession(a.molblock).generate(2);
      expect(batch.conformers.length).toBeGreaterThan(0);
      expect(batch.optimized).toBe(true);
      const m = Molecule.fromMolfile(batch.conformers[0].molfile);
      // 3D 的原子編號與組裝後相同：封端甲基碳是碳、連 3 個氫
      for (const i of a.cappedAtoms) {
        expect(m.getAtomicNo(i)).toBe(6);
        let h = 0;
        for (let k = 0; k < m.getAllConnAtoms(i); k++) if (m.getAtomicNo(m.getConnAtom(i, k)) === 1) h++;
        expect(h).toBe(3);
      }
    }
  }, 90000);
});
