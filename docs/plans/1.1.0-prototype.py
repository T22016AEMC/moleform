"""1.1.0 試算程式（Claude 2026-12-29）。只供寫任務卡與核對數字，不是正式程式，不要直接併入引擎。

執行（在專案根目錄，用引擎的 Python）：
    python docs/plans/1.1.0-prototype.py engine
內容：
1. 一級＋二級胺（DETA、TETA、TEPA、AEP）的理想凝膠轉化率與完全固化 Tg
2. 環氧＋酸酐的完全固化 Tg（側邊的 O 也接同一種酸酐，甲酯封端）
"""
import sys
from itertools import combinations

sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else "engine")
from rdkit import Chem  # noqa: E402
from rdkit.Chem import Descriptors  # noqa: E402

from moleform_core import cured_segment as cs, tg_public  # noqa: E402

K = (3.9e4, 5.2e4)  # K_crl 下限、上限（K·g/mol），與引擎相同
S, D = Chem.BondType.SINGLE, Chem.BondType.DOUBLE
DGEBA = "CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1"
TGDDM = "C(N(CC1CO1)c1ccc(Cc2ccc(N(CC3CO3)CC3CO3)cc2)cc1)C1CO1"
PRI = Chem.MolFromSmarts("[NX3;H2;!$(NC=O)]")
SEC = Chem.MolFromSmarts("[NX3;H1;!$(NC=O);$(N(-[#6])-[#6])]")
ANH = Chem.MolFromSmarts("[CX3](=O)[OX2;r5][CX3](=O)")
EPO = Chem.MolFromSmarts("[CH2]1[OX2][CX4]1")


def mw(s):
    return Descriptors.MolWt(Chem.MolFromSmiles(s))


def smi(w):
    m = w.GetMol()
    Chem.SanitizeMol(m)
    return Chem.MolToSmiles(m)


def segment(units_a, units_b):
    joined = sorted({s for a in units_a for b in units_b for s in cs._join(a, b)})
    p = [x for x in (tg_public.predict(s) for s in joined) if x]
    return sum(x["tgK"] for x in p) / len(p), max(x["similarity"] for x in p)


def amine_units(s):
    """選兩個 N 接鏈，其餘 N–H 以甲基代表。回傳（單元, 胺氫總數 f）。"""
    m = Chem.MolFromSmiles(s)
    at = [(a[0], 1) for a in m.GetSubstructMatches(PRI)] + [(a[0], 0) for a in m.GetSubstructMatches(SEC)]
    out = set()
    for ch in combinations(range(len(at)), 2):
        w = Chem.RWMol(m)
        for k, (a, p) in enumerate(at):
            w.AddBond(a, w.AddAtom(Chem.Atom(0 if k in ch else 6)), S)
            if p:
                w.AddBond(a, w.AddAtom(Chem.Atom(6)), S)
        for a in w.GetAtoms():
            a.SetNoImplicit(False)
            a.SetNumExplicitHs(0)
        out.add(smi(w))
    return sorted(out), sum(2 if p else 1 for _, p in at)


def anhydride_unit(s):
    """酸酐開環：兩個羰基各留一個連接點（O 由環氧側提供）。"""
    m = Chem.MolFromSmiles(s)
    c1, _, o, c2, _ = m.GetSubstructMatches(ANH)[0]
    w = Chem.RWMol(m)
    w.RemoveBond(o, c1)
    w.RemoveBond(o, c2)
    w.AddBond(c1, w.AddAtom(Chem.Atom(0)), S)
    w.AddBond(c2, w.AddAtom(Chem.Atom(0)), S)
    w.RemoveAtom(o)
    return smi(w)


def half_ester(s, flip):
    m = Chem.MolFromSmiles(anhydride_unit(s))
    d = [a.GetIdx() for a in m.GetAtoms() if a.GetAtomicNum() == 0]
    w = Chem.RWMol(m)
    k = d[1 - flip]
    w.GetAtomWithIdx(k).SetAtomicNum(8)
    w.AddBond(k, w.AddAtom(Chem.Atom(6)), S)
    g = w.GetMol()
    Chem.SanitizeMol(g)
    return g


def epoxy_units(epoxy, anhydride):
    """每個環氧開環成兩個 O：一個接鏈，另一個接同一種酸酐的半酯；主鏈走末端 O 或仲碳 O 都算。"""
    m = Chem.MolFromSmiles(epoxy)
    sites = m.GetSubstructMatches(EPO)
    out = []
    for main in "ps":
        for flip in (0, 1):
            cap = half_ester(anhydride, flip)
            for ch in combinations(range(len(sites)), 2):
                w = Chem.RWMol(m)
                for k, (c, o, _) in enumerate(sites):
                    w.RemoveBond(c, o)
                    o2 = w.AddAtom(Chem.Atom(8))
                    w.AddBond(c, o2, S)
                    chain, other = (o2, o) if main == "p" else (o, o2)
                    if k in ch:
                        w.AddBond(chain, w.AddAtom(Chem.Atom(0)), S)
                    for t in [other] if k in ch else [other, chain]:
                        n = w.GetNumAtoms()
                        w.InsertMol(cap)
                        x = next(a.GetIdx() for a in w.GetAtoms() if a.GetIdx() >= n and a.GetAtomicNum() == 0)
                        w.AddBond(t, w.GetAtomWithIdx(x).GetNeighbors()[0].GetIdx(), S)
                        w.RemoveAtom(x)
                out.append(smi(w))
    return out


def report(name, tg, sim, mc, extra=""):
    lo, hi = (tg + k / mc - 273.15 for k in K)
    print(f"{name:12s} {lo:6.1f} – {hi:6.1f} °C  鏈段 {tg - 273.15:6.1f}  相似度 {sim:.2f}  Mc {mc:5.0f} {extra}")


AMINES = {"EDA": "NCCN", "DETA": "NCCNCCN", "TETA": "NCCNCCNCCN", "TEPA": "NCCNCCNCCNCCN", "AEP": "NCCN1CCNCC1", "IPDA": "CC1(C)CC(N)CC(C)(CN)C1"}
ANHYDRIDES = {"DDSA": "CCCCCCCCCC=CCC1CC(=O)OC1=O", "MTHPA": "CC1=CCC2C(C1)C(=O)OC2=O", "HHPA": "O=C1OC(=O)C2CCCCC12",
              "MHHPA": "CC1CCC2C(C1)C(=O)OC2=O", "NMA": "CC1=CC2CC1C1C(=O)OC(=O)C21", "NA": "O=C1OC(=O)C2C1C1C=CC2C1"}

if __name__ == "__main__":
    print("DGEBA＋胺（當量配比、完全反應）")
    base = cs.segment_units(DGEBA, cs.EPOXIDE)
    for n, s in AMINES.items():
        u, f = amine_units(s)
        tg, sim = segment(base, u)
        report(n, tg, sim, (f / 2 * mw(DGEBA) + mw(s)) / ((f - 2) / 2), f"f={f} 理想凝膠轉化率 {(f - 1) ** -0.5:.3f}")
    print("DGEBA＋酸酐（環氧基：酸酐 1:1、完全反應）")
    for n, s in ANHYDRIDES.items():
        tg, sim = segment(epoxy_units(DGEBA, s), [anhydride_unit(s)])
        report(n, tg, sim, mw(DGEBA) + 2 * mw(s))
    print("TGDDM＋酸酐")
    for n, s in {"HHPA": ANHYDRIDES["HHPA"], "THPA": "O=C1OC(=O)C2CC=CCC12"}.items():
        tg, sim = segment(epoxy_units(TGDDM, s), [anhydride_unit(s)])
        report(n, tg, sim, (mw(TGDDM) + 4 * mw(s)) / 3)
