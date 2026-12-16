"""本機計算描述值（任務 P8-7；DECISIONS D05、D06、D07、D15 的 2026-12-10 補註）。

只做「描述值」：3D 體積、表面積、Crippen、計數類（RDKit，即時），以及 xtb（GFN2-xTB）的偶極矩、極化率、HOMO–LUMO 能隙、
Wiberg 鍵級。物性的校準關係在 `descriptor_models.py`；本模組不含任何物性公式，也不改任何既有模組。

重複單元（恰好兩個 `*`）：
- 以寡聚物代表：把 `*` 接成三聚體（頭接尾，兩端的 `*` 補氫），另算兩端補氫的單體；
- 可加成的描述值換算成「每個重複單元」＝（三聚體 − 單體）÷ 2：兩者都有兩個端氫，端基效應相減抵銷；
- 偶極矩不可加成：每單元 μ² ＝ μ²(三聚體) ÷ 3（視各單元偶極彼此不相關）；能隙取三聚體值；
- 鍵級取三聚體「中間單元」主鏈（兩個連接原子之間的最短路徑）與兩側連接鍵中最小的 Wiberg 鍵級。
`*` 不是 0 或 2 個時：全部補氫當成一個分子計算，並在 notes 註明。

xtb 不可用、使用者取消或超過呼叫端指定的時間時，退回只用 RDKit 的估算並標明方法，不回缺值：
- 極化率體積 α′ ＝ 3·MR ÷ (4π·N_A)（Lorentz–Lorenz 的莫耳折射率定義；MR 為 Crippen 莫耳折射率）；
- 偶極矩 ＝ |Σ qᵢ·rᵢ|（Gasteiger 部分電荷 × MMFF94 最佳化後的 3D 座標）。
能隙沒有 RDKit 退路（回缺值並說明；本卡的物性關係不使用能隙）；鍵級退回 RDKit 的形式鍵級。
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from typing import Any, Callable

from rdkit import Chem
from rdkit.Chem import AllChem, Crippen, Descriptors, rdFreeSASA, rdMolDescriptors
from rdkit.Chem import rdPartialCharges

DESCRIPTOR_VERSION = "P8-7.1"
"""換算方式或設定改了就要改這個字串（快取鍵的一部分）。"""
EMBED_SEED = 20261210
GRID_SPACING = 0.2
"""ComputeMolVolume 的格點間距（Å）"""
BOX_MARGIN = 2.0
"""ComputeMolVolume 的邊界（Å）"""
OLIGOMER_N = 3
N_A = 6.02214076e23
AU_TO_A3 = 0.1481847
"""極化率原子單位 → Å³（a₀³ = 0.1481847 Å³）"""
E_A_TO_DEBYE = 4.80320
"""1 e·Å = 4.80320 D"""

MODEL_RDKIT = "RDKit 2026.09.1：ETKDGv3（固定亂數種子 20261210）＋MMFF94 最佳化，單一構象；ComputeMolVolume 格點 0.2 Å、邊界 2.0 Å；FreeSASA（探針 1.4 Å）；Crippen（Wildman & Crippen 1999）"
MODEL_XTB = "xtb GFN2-xTB（Bannwarth, Ehlert & Grimme 2019），由 RDKit 構象出發做幾何最佳化"
MODEL_ALPHA_XTB = "xtb GFN2-xTB 最佳化後的分子各向同性極化率 α(0)（D4 模型）"
MODEL_ALPHA_RDKIT = "RDKit 退路：α′ = 3·MR ÷ (4π·N_A)，MR 為 Crippen 莫耳折射率（Wildman & Crippen 1999）"
MODEL_DIPOLE_XTB = "xtb GFN2-xTB 最佳化後的分子偶極矩"
MODEL_DIPOLE_RDKIT = "RDKit 退路：Gasteiger 部分電荷 × MMFF94 3D 座標的偶極矩"
DISCLAIMER = "描述值為本機計算的中間值（非實測），供物性校準關係使用；本卡不替換任何既有算法。"


class Cancelled(Exception):
    """使用者取消。"""


# ---------------------------------------------------------------- 結構前處理


def _dummies(mol: Chem.Mol) -> list[int]:
    return [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 0]


def parse_input(smiles: str) -> Chem.Mol:
    if not isinstance(smiles, str) or smiles.strip() == "":
        raise ValueError("沒有結構（SMILES 是空的）")
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError("RDKit 無法解析這個 SMILES")
    if len(Chem.GetMolFrags(mol)) > 1:
        raise ValueError("含多個分子（以 . 分隔）；共聚物請每個單元各送一次")
    if all(a.GetAtomicNum() == 0 for a in mol.GetAtoms()):
        raise ValueError("沒有重原子")
    return mol


def build_oligomer(unit: Chem.Mol, n: int) -> tuple[Chem.Mol, dict[tuple[int, int], int]]:
    """恰好兩個 `*` 的重複單元接成 n 聚體（頭接尾），剩下兩端的 `*` 換成氫。

    回傳（含所有原子的分子、{(第幾個單元, 單元內原子編號): 寡聚物原子編號}）。編號小的 `*` 視為頭、大的為尾。
    """
    d = _dummies(unit)
    if len(d) != 2:
        raise ValueError("重複單元需要恰好兩個連接點 *")
    head, tail = d
    nbr_head = unit.GetAtomWithIdx(head).GetNeighbors()
    nbr_tail = unit.GetAtomWithIdx(tail).GetNeighbors()
    if len(nbr_head) != 1 or len(nbr_tail) != 1:
        raise ValueError("連接點 * 必須各接一個原子")
    a_head, a_tail = nbr_head[0].GetIdx(), nbr_tail[0].GetIdx()
    rw = Chem.RWMol()
    size = unit.GetNumAtoms()
    for k in range(n):
        for atom in unit.GetAtoms():
            new = Chem.Atom(atom)
            new.SetAtomMapNum(0)
            new.SetIntProp("mf_unit", k)
            new.SetIntProp("mf_orig", atom.GetIdx())
            rw.AddAtom(new)
        off = k * size
        for b in unit.GetBonds():
            rw.AddBond(b.GetBeginAtomIdx() + off, b.GetEndAtomIdx() + off, b.GetBondType())
    for k in range(n - 1):
        rw.AddBond(k * size + a_tail, (k + 1) * size + a_head, Chem.BondType.SINGLE)
    remove = [k * size + tail for k in range(n - 1)] + [(k + 1) * size + head for k in range(n - 1)]
    for i in sorted(remove, reverse=True):
        rw.RemoveAtom(i)
    for atom in rw.GetAtoms():
        if atom.GetAtomicNum() == 0:
            atom.SetAtomicNum(1)
            atom.SetIsotope(0)
            atom.SetFormalCharge(0)
            atom.SetNoImplicit(True)
            atom.SetNumExplicitHs(0)
    mol = rw.GetMol()
    Chem.SanitizeMol(mol)
    mapping = {}
    for atom in mol.GetAtoms():
        if atom.HasProp("mf_unit"):
            mapping[(atom.GetIntProp("mf_unit"), atom.GetIntProp("mf_orig"))] = atom.GetIdx()
    return mol, mapping


def cap_with_h(mol: Chem.Mol) -> Chem.Mol:
    """所有 `*` 換成氫（`*` 不是 0 或 2 個時用）。"""
    rw = Chem.RWMol(mol)
    for atom in rw.GetAtoms():
        if atom.GetAtomicNum() == 0:
            atom.SetAtomicNum(1)
            atom.SetIsotope(0)
            atom.SetAtomMapNum(0)
            atom.SetNoImplicit(True)
    m = rw.GetMol()
    Chem.SanitizeMol(m)
    return m


def backbone_bonds(unit: Chem.Mol, mapping: dict[tuple[int, int], int], middle: int) -> list[tuple[int, int]]:
    """三聚體中間單元的主鏈鍵（連接原子之間的最短路徑）加上兩側的連接鍵；回傳寡聚物原子編號對。"""
    head, tail = _dummies(unit)
    a_head = unit.GetAtomWithIdx(head).GetNeighbors()[0].GetIdx()
    a_tail = unit.GetAtomWithIdx(tail).GetNeighbors()[0].GetIdx()
    path = list(Chem.GetShortestPath(unit, a_head, a_tail)) if a_head != a_tail else [a_head]
    pairs = [(mapping[(middle, path[i])], mapping[(middle, path[i + 1])]) for i in range(len(path) - 1)]
    pairs.append((mapping[(middle - 1, a_tail)], mapping[(middle, a_head)]))
    pairs.append((mapping[(middle, a_tail)], mapping[(middle + 1, a_head)]))
    return pairs


# ---------------------------------------------------------------- RDKit 描述值


def embed_3d(mol: Chem.Mol) -> tuple[Chem.Mol, str]:
    """加氫、ETKDGv3（固定種子）產生單一構象，MMFF94 最佳化（沒有參數時 UFF）。回傳（分子, 力場名稱）。"""
    mh = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = EMBED_SEED
    cid = AllChem.EmbedMolecule(mh, params)
    if cid < 0:
        params.useRandomCoords = True
        cid = AllChem.EmbedMolecule(mh, params)
    if cid < 0:
        raise RuntimeError("RDKit 無法產生 3D 構象")
    if AllChem.MMFFHasAllMoleculeParams(mh):
        AllChem.MMFFOptimizeMolecule(mh, maxIters=2000)
        ff = "MMFF94"
    else:
        AllChem.UFFOptimizeMolecule(mh, maxIters=2000)
        ff = "UFF"
    return mh, ff


def _fused_ring_count(mol: Chem.Mol) -> int:
    rings = [set(r) for r in mol.GetRingInfo().BondRings()]
    return sum(1 for i, r in enumerate(rings) if any(i != j and r & s for j, s in enumerate(rings)))


def rdkit_raw(mol: Chem.Mol) -> dict[str, Any]:
    """一個（不含 *）分子的 RDKit 描述值；全部為「整個分子」的值。"""
    mh, ff = embed_3d(mol)
    radii = rdFreeSASA.classifyAtoms(mh)
    sasa = rdFreeSASA.CalcSASA(mh, radii)
    heavy = mol.GetNumHeavyAtoms()
    rdPartialCharges.ComputeGasteigerCharges(mh)
    conf = mh.GetConformer()
    mu = [0.0, 0.0, 0.0]
    for atom in mh.GetAtoms():
        q = atom.GetDoubleProp("_GasteigerCharge")
        if not math.isfinite(q):
            q = 0.0
        p = conf.GetAtomPosition(atom.GetIdx())
        mu[0] += q * p.x
        mu[1] += q * p.y
        mu[2] += q * p.z
    dipole = math.sqrt(mu[0] ** 2 + mu[1] ** 2 + mu[2] ** 2) * E_A_TO_DEBYE
    return {
        "mol3d": mh,
        "forceField": ff,
        "vdwVolume": AllChem.ComputeMolVolume(mh, confId=-1, gridSpacing=GRID_SPACING, boxMargin=BOX_MARGIN),
        "sasa": sasa,
        "tpsa": rdMolDescriptors.CalcTPSA(mol),
        "logP": Crippen.MolLogP(mol),
        "molarRefractivity": Crippen.MolMR(mol),
        "rotatableBonds": rdMolDescriptors.CalcNumRotatableBonds(mol),
        "rings": rdMolDescriptors.CalcNumRings(mol),
        "fusedRings": _fused_ring_count(mol),
        "aromaticAtoms": sum(1 for a in mol.GetAtoms() if a.GetIsAromatic()),
        "heavyAtoms": heavy,
        "hbd": rdMolDescriptors.CalcNumHBD(mol),
        "hba": rdMolDescriptors.CalcNumHBA(mol),
        "molWeight": Descriptors.MolWt(mol),
        "gasteigerDipole": dipole,
    }


ADDITIVE = (
    "vdwVolume", "sasa", "tpsa", "logP", "molarRefractivity", "rotatableBonds", "rings", "fusedRings",
    "aromaticAtoms", "heavyAtoms", "hbd", "hba", "molWeight",
)  # fmt: skip


# ---------------------------------------------------------------- xtb


def find_xtb() -> str | None:
    """xtb 執行檔：環境變數 MOLEFORM_XTB ＞ 引擎旁的 xtb/bin/xtb(.exe) ＞ PATH。找不到回傳 None。"""
    env = os.environ.get("MOLEFORM_XTB")
    if env:
        return env if os.path.isfile(env) else None
    exe = "xtb.exe" if os.name == "nt" else "xtb"
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for cand in (os.path.join(here, "xtb", "bin", exe), os.path.join(here, "..", "xtb", "bin", exe)):
        if os.path.isfile(cand):
            return os.path.normpath(cand)
    return shutil.which("xtb")


def _xyz(mh: Chem.Mol) -> str:
    conf = mh.GetConformer()
    lines = [str(mh.GetNumAtoms()), "moleform"]
    for a in mh.GetAtoms():
        p = conf.GetAtomPosition(a.GetIdx())
        lines.append(f"{a.GetSymbol()} {p.x:.6f} {p.y:.6f} {p.z:.6f}")
    return "\n".join(lines) + "\n"


def parse_xtb_output(text: str) -> dict[str, float | None]:
    """xtb 標準輸出：最後一次的 HOMO–LUMO gap（eV）、Mol. α(0)（au）、molecular dipole 的 full 列（Debye）。"""
    gap = alpha = dipole = None
    lines = text.splitlines()
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith(":: HOMO-LUMO gap"):
            gap = float(s.split()[3])
        elif s.startswith("Mol. α(0) /au") or s.startswith("Mol. alpha(0) /au"):
            alpha = float(s.split(":")[-1])
        elif s.startswith("molecular dipole:"):
            for t in lines[i + 1 : i + 6]:
                if t.strip().startswith("full:"):
                    dipole = float(t.split()[-1])
                    break
    return {"gapEv": gap, "alphaAu": alpha, "dipoleDebye": dipole}


def parse_wbo(text: str) -> dict[tuple[int, int], float]:
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 3:
            i, j = int(parts[0]) - 1, int(parts[1]) - 1
            out[(min(i, j), max(i, j))] = float(parts[2])
    return out


class XtbRunner:
    """以子程序呼叫 xtb；可由另一個執行緒呼叫 cancel()。"""

    def __init__(self, exe: str, threads: int | None = None):
        self.exe = exe
        self.threads = threads
        self._proc: subprocess.Popen | None = None
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()
        proc = self._proc
        if proc is not None and proc.poll() is None:
            proc.kill()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def run(self, mh: Chem.Mol, deadline: float | None) -> dict[str, Any]:
        if self._cancel.is_set():
            raise Cancelled()
        work = tempfile.mkdtemp(prefix="moleform-xtb-")
        try:
            with open(os.path.join(work, "in.xyz"), "w", encoding="ascii", newline="\n") as f:
                f.write(_xyz(mh))
            env = dict(os.environ)
            n = str(self.threads or max(1, (os.cpu_count() or 2) // 2))
            env.update({"OMP_NUM_THREADS": n, "OPENBLAS_NUM_THREADS": n, "MKL_NUM_THREADS": n, "OMP_STACKSIZE": "500M"})
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            with open(os.path.join(work, "out.txt"), "w", encoding="utf-8", errors="replace") as out:
                self._proc = subprocess.Popen(
                    [self.exe, "in.xyz", "--gfn", "2", "--opt", "--chrg", "0"], cwd=work, stdout=out, stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL, env=env, creationflags=flags,
                )  # fmt: skip
                while True:
                    try:
                        code = self._proc.wait(timeout=0.2)
                        break
                    except subprocess.TimeoutExpired:
                        if self._cancel.is_set():
                            self._proc.kill()
                            self._proc.wait()
                            raise Cancelled()
                        if deadline is not None and time.monotonic() > deadline:
                            self._proc.kill()
                            self._proc.wait()
                            raise TimeoutError("超過指定的時間")
            self._proc = None
            if self._cancel.is_set():  # cancel() 直接 kill 時，wait 會先返回非 0 的結束代碼
                raise Cancelled()
            with open(os.path.join(work, "out.txt"), encoding="utf-8", errors="replace") as f:
                text = f.read()
            if code != 0 and "normal termination of xtb" not in text:
                raise RuntimeError(f"xtb 結束代碼 {code}")
            res: dict[str, Any] = parse_xtb_output(text)
            wbo_path = os.path.join(work, "wbo")
            res["wbo"] = parse_wbo(open(wbo_path, encoding="ascii").read()) if os.path.isfile(wbo_path) else {}
            if res["alphaAu"] is None or res["dipoleDebye"] is None:
                raise RuntimeError("xtb 輸出缺少極化率或偶極矩")
            return res
        finally:
            self._proc = None
            shutil.rmtree(work, ignore_errors=True)


def xtb_version(exe: str) -> str | None:
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30, creationflags=flags).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        if "xtb version" in line:
            return line.strip().lstrip("*").strip()
    return None


# ---------------------------------------------------------------- 快取


def cache_dir() -> str:
    """快取資料夾：MOLEFORM_CACHE_DIR ＞ %LOCALAPPDATA%/MoleForm/descriptor-cache ＞ ~/.cache/moleform/descriptor-cache。"""
    env = os.environ.get("MOLEFORM_CACHE_DIR")
    if env:
        return os.path.join(env, "descriptor-cache")
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return os.path.join(base, "MoleForm", "descriptor-cache")
    return os.path.join(os.path.expanduser("~"), ".cache", "moleform", "descriptor-cache")


def _cache_path(canonical: str, mode: str, smiles: str | None = None) -> str:
    """任務 P8-19：鍵加上原輸入的寫法。3D 構象（ETKDG 固定種子）依輸入的原子順序產生，同一結構的不同寫法（例如 `*CC(*)C` 與
    `*CC(C)*`）描述值不同；只用標準 SMILES 當鍵時，先算的寫法會被另一種寫法讀到（P8-18 介電 g 對不上、P8-10 係數擬合到錯值的原因）。
    舊版本（只用標準 SMILES 的鍵）的快取檔不會再被讀到。"""
    tail = "" if smiles is None else f"|{smiles}"
    key = hashlib.sha256(f"{DESCRIPTOR_VERSION}|{mode}|{canonical}{tail}".encode("utf-8")).hexdigest()
    return os.path.join(cache_dir(), f"{key}.json")


def cache_get(canonical: str, mode: str, smiles: str | None = None) -> dict | None:
    """smiles：原輸入的寫法（compute_descriptors 一律傳入）；快取內容的寫法不同就不算命中。"""
    try:
        with open(_cache_path(canonical, mode, smiles), encoding="utf-8") as f:
            data = json.load(f)
        if data.get("canonical") != canonical or (smiles is not None and data.get("smiles") != smiles):
            return None
        return data
    except (OSError, ValueError):
        return None


def cache_put(canonical: str, mode: str, result: dict, smiles: str | None = None) -> None:
    try:
        os.makedirs(cache_dir(), exist_ok=True)
        path = _cache_path(canonical, mode, smiles)
        tmp = path + f".{uuid.uuid4().hex}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        pass  # 快取失敗不影響計算


def cache_clear() -> int:
    d = cache_dir()
    n = 0
    if os.path.isdir(d):
        for name in os.listdir(d):
            if name.endswith(".json") or name.endswith(".tmp"):
                try:
                    os.remove(os.path.join(d, name))
                    n += 1
                except OSError:
                    pass
    return n


# ---------------------------------------------------------------- 主流程


def _q(value: float | None, unit: str, source: str, status: str = "predicted") -> dict[str, Any]:
    if value is None:
        return {"value": None, "unit": unit, "source": source, "status": "missing"}
    return {"value": value, "unit": unit, "source": source, "status": status}


def compute_descriptors(
    smiles: str,
    use_xtb: bool = True,
    use_cache: bool = True,
    timeout_seconds: float | None = None,
    progress: Callable[[str, float], None] | None = None,
    runner_hook: Callable[[XtbRunner], None] | None = None,
    xtb_threads: int | None = None,
) -> dict[str, Any]:
    """計算一個成分（小分子或重複單元）的描述值。ValueError：輸入不合法。"""
    t0 = time.monotonic()
    report = progress or (lambda stage, frac: None)
    mol = parse_input(smiles)
    canonical = Chem.MolToSmiles(mol)
    exe = find_xtb() if use_xtb else None
    want_mode = "xtb" if exe else "rdkit"
    if use_cache:
        hit = cache_get(canonical, want_mode, smiles)
        if hit is not None:
            hit["cached"] = True
            hit["timings"] = {**hit.get("timings", {}), "thisCallSeconds": round(time.monotonic() - t0, 3)}
            report("完成（快取）", 1.0)
            return hit
    notes: list[str] = []
    nd = len(_dummies(mol))
    if nd == 2:
        kind = "repeat-unit"
        report("RDKit：建立三聚體與單體", 0.05)
        trimer, mapping = build_oligomer(mol, OLIGOMER_N)
        monomer, _ = build_oligomer(mol, 1)
        parts = {"trimer": trimer, "monomer": monomer}
        bb = backbone_bonds(mol, mapping, 1)
    else:
        kind = "molecule"
        if nd != 0:
            notes.append(f"連接點 * 有 {nd} 個（不是 0 或 2）：全部補氫後當成一個分子計算，描述值為整個分子的值")
        single = cap_with_h(mol) if nd else mol
        parts = {"molecule": single}
        bb = [(b.GetBeginAtomIdx(), b.GetEndAtomIdx()) for b in single.GetBonds() if b.GetBeginAtom().GetAtomicNum() > 1 and b.GetEndAtom().GetAtomicNum() > 1]

    raw: dict[str, dict[str, Any]] = {}
    for i, (name, m) in enumerate(parts.items()):
        report(f"RDKit：3D 構象與描述值（{name}）", 0.1 + 0.2 * i)
        raw[name] = rdkit_raw(m)
    t_rdkit = time.monotonic() - t0

    def per_unit(key: str) -> float:
        if kind == "repeat-unit":
            return (raw["trimer"][key] - raw["monomer"][key]) / (OLIGOMER_N - 1)
        return float(raw["molecule"][key])

    main = "trimer" if kind == "repeat-unit" else "molecule"
    vals = {k: per_unit(k) for k in ADDITIVE}
    mu_rdkit = raw[main]["gasteigerDipole"]
    mu2_rdkit = mu_rdkit * mu_rdkit / (OLIGOMER_N if kind == "repeat-unit" else 1)
    alpha_rdkit = vals["molarRefractivity"] * 3.0 / (4.0 * math.pi * N_A) * 1e24  # Å³

    # xtb
    xtb_info: dict[str, Any] = {"used": False, "executable": exe, "version": None, "reason": None}
    xres: dict[str, dict[str, Any]] = {}
    t_xtb0 = time.monotonic()
    if not use_xtb:
        xtb_info["reason"] = "呼叫端要求不用 xtb"
    elif exe is None:
        xtb_info["reason"] = "xtb 未安裝（找不到執行檔）"
    else:
        xtb_info["version"] = xtb_version(exe)
        runner = XtbRunner(exe, xtb_threads)
        if runner_hook is not None:
            runner_hook(runner)
        deadline = None if timeout_seconds is None else t0 + timeout_seconds
        try:
            for i, name in enumerate(parts):
                report(f"xtb：幾何最佳化與性質（{name}）", 0.4 + 0.5 * i / len(parts))
                xres[name] = runner.run(raw[name]["mol3d"], deadline)
            xtb_info["used"] = True
        except Cancelled:
            xtb_info["reason"] = "使用者取消 xtb 計算"
        except TimeoutError:
            xtb_info["reason"] = f"超過指定的時間（{timeout_seconds} 秒）"
        except (OSError, RuntimeError, ValueError) as e:
            xtb_info["reason"] = f"xtb 執行失敗：{e}"
        if not xtb_info["used"]:
            xres = {}
    t_xtb = time.monotonic() - t_xtb0

    rd = MODEL_RDKIT
    d: dict[str, dict[str, Any]] = {
        "molWeight": _q(vals["molWeight"], "g/mol", "RDKit Descriptors.MolWt"),
        "vdwVolume3d": _q(vals["vdwVolume"], "Å³", rd),
        "sasa": _q(vals["sasa"], "Å²", rd),
        "tpsa": _q(vals["tpsa"], "Å²", "RDKit CalcTPSA（Ertl 2000，2D）"),
        "logP": _q(vals["logP"], "", "RDKit Crippen MolLogP（Wildman & Crippen 1999）"),
        "molarRefractivity": _q(vals["molarRefractivity"], "cm³/mol", "RDKit Crippen MolMR（Wildman & Crippen 1999）"),
        "rotatableBonds": _q(vals["rotatableBonds"], "", "RDKit CalcNumRotatableBonds"),
        "rings": _q(vals["rings"], "", "RDKit CalcNumRings（SSSR）"),
        "fusedRings": _q(vals["fusedRings"], "", "與其他環共用至少一個鍵的環數（RDKit RingInfo）"),
        "aromaticFraction": _q(vals["aromaticAtoms"] / vals["heavyAtoms"] if vals["heavyAtoms"] else 0.0, "", "芳香重原子 ÷ 重原子（RDKit）"),
        "heavyAtoms": _q(vals["heavyAtoms"], "", "RDKit"),
        "hbd": _q(vals["hbd"], "", "RDKit CalcNumHBD"),
        "hba": _q(vals["hba"], "", "RDKit CalcNumHBA"),
    }
    if xres:
        alpha = (xres["trimer"]["alphaAu"] - xres["monomer"]["alphaAu"]) / (OLIGOMER_N - 1) if kind == "repeat-unit" else xres["molecule"]["alphaAu"]
        mu = xres[main]["dipoleDebye"]
        mu2 = mu * mu / (OLIGOMER_N if kind == "repeat-unit" else 1)
        wbo = xres[main]["wbo"]
        weakest = [wbo.get((min(i, j), max(i, j))) for i, j in bb]
        weakest = [w for w in weakest if w is not None]
        d["polarizability"] = _q(alpha * AU_TO_A3, "Å³", MODEL_ALPHA_XTB)
        d["dipoleSquared"] = _q(mu2, "D²", MODEL_DIPOLE_XTB + ("；每單元 μ² ＝ μ²(三聚體) ÷ 3" if kind == "repeat-unit" else ""))
        d["dipole"] = _q(mu, "D", MODEL_DIPOLE_XTB + ("（三聚體整體）" if kind == "repeat-unit" else ""))
        gap = xres[main]["gapEv"]
        d["homoLumoGap"] = _q(gap, "eV", MODEL_XTB + ("（三聚體）" if kind == "repeat-unit" else ""))
        d["weakestBackboneWbo"] = _q(min(weakest) if weakest else None, "", "xtb Wiberg 鍵級：中間單元主鏈與連接鍵的最小值" if kind == "repeat-unit" else "xtb Wiberg 鍵級：重原子間鍵的最小值")
        methods = {"polarizability": "xtb", "dipole": "xtb"}
    else:
        d["polarizability"] = _q(alpha_rdkit, "Å³", MODEL_ALPHA_RDKIT)
        d["dipoleSquared"] = _q(mu2_rdkit, "D²", MODEL_DIPOLE_RDKIT + ("；每單元 μ² ＝ μ²(三聚體) ÷ 3" if kind == "repeat-unit" else ""))
        d["dipole"] = _q(mu_rdkit, "D", MODEL_DIPOLE_RDKIT + ("（三聚體整體）" if kind == "repeat-unit" else ""))
        d["homoLumoGap"] = _q(None, "eV", "能隙需要 xtb；沒有 RDKit 退路（本卡物性關係不使用能隙）")
        m = parts[main]
        orders = [m.GetBondBetweenAtoms(i, j).GetBondTypeAsDouble() for i, j in bb if m.GetBondBetweenAtoms(i, j) is not None]
        d["weakestBackboneWbo"] = _q(min(orders) if orders else None, "", "RDKit 退路：形式鍵級（芳香鍵 1.5）的最小值", "assumed")
        methods = {"polarizability": "rdkit", "dipole": "rdkit"}
        notes.append(f"xtb 描述值改用 RDKit 估算：{xtb_info['reason']}")
    result = {
        "smiles": smiles,
        "canonical": canonical,
        "kind": kind,
        "perUnit": kind == "repeat-unit",
        "conversion": "每單元 ＝（三聚體 − 兩端補氫的單體）÷ 2；μ² ＝ μ²(三聚體) ÷ 3；能隙取三聚體；鍵級取中間單元" if kind == "repeat-unit" else "整個分子",
        "forceField": raw[main]["forceField"],
        "descriptors": d,
        "methods": methods,
        "rdkitEstimates": {
            "polarizability": _q(alpha_rdkit, "Å³", MODEL_ALPHA_RDKIT),
            "dipoleSquared": _q(mu2_rdkit, "D²", MODEL_DIPOLE_RDKIT),
        },
        "xtb": xtb_info,
        "notes": notes,
        "version": DESCRIPTOR_VERSION,
        "timings": {"rdkitSeconds": round(t_rdkit, 3), "xtbSeconds": round(t_xtb, 3), "totalSeconds": round(time.monotonic() - t0, 3)},
        "cached": False,
        "disclaimer": DISCLAIMER,
    }
    mode = "xtb" if xtb_info["used"] else "rdkit"
    # 退路結果只在「本來就不用 xtb」時寫入快取；取消、逾時、失敗的退路不快取，下次仍會嘗試 xtb
    if use_cache and (mode == "xtb" or exe is None):
        cache_put(canonical, mode, result, smiles)
    report("完成", 1.0)
    return result


# ---------------------------------------------------------------- 背景工作（進度與取消）


class _Job:
    def __init__(self, job_id: str):
        self.id = job_id
        self.stage = "排隊中"
        self.fraction = 0.0
        self.done = False
        self.result: dict | None = None
        self.error: str | None = None
        self.runner: XtbRunner | None = None
        self.cancel_requested = False
        self.started = time.monotonic()


_JOBS: dict[str, _Job] = {}
_JOBS_LOCK = threading.Lock()
MAX_FINISHED_JOBS = 50


def start_job(smiles: str, use_xtb: bool = True, timeout_seconds: float | None = None) -> str:
    parse_input(smiles)  # 先檢查輸入（ValueError 交給呼叫端）
    job = _Job(uuid.uuid4().hex)

    def hook(r: XtbRunner) -> None:
        job.runner = r
        if job.cancel_requested:
            r.cancel()

    def prog(stage: str, frac: float) -> None:
        job.stage, job.fraction = stage, frac

    def work() -> None:
        try:
            job.result = compute_descriptors(smiles, use_xtb, True, timeout_seconds, prog, hook)
        except Exception as e:  # noqa: BLE001
            job.error = str(e)
        job.done = True

    with _JOBS_LOCK:
        finished = [j for j in _JOBS.values() if j.done]
        for j in finished[: max(0, len(finished) - MAX_FINISHED_JOBS)]:
            _JOBS.pop(j.id, None)
        _JOBS[job.id] = job
    threading.Thread(target=work, name=f"descriptors-{job.id[:8]}", daemon=True).start()
    return job.id


def job_status(job_id: str) -> dict | None:
    job = _JOBS.get(job_id)
    if job is None:
        return None
    out = {"jobId": job.id, "done": job.done, "stage": job.stage, "fraction": job.fraction, "elapsedSeconds": round(time.monotonic() - job.started, 1)}
    if job.done:
        out["result"] = job.result
        out["error"] = job.error
    return out


def cancel_job(job_id: str) -> bool:
    job = _JOBS.get(job_id)
    if job is None:
        return False
    job.cancel_requested = True
    if job.runner is not None:
        job.runner.cancel()
    return True
