"""xtb（GFN2-xTB）的 Fukui 指數（任務 P8-14，D06 補註、D77 補註；LGPL-3.0 的執行檔以子程序呼叫，不連結）。

xtb 6.8.0（grimme-lab 官方 Windows／Linux 執行檔，由 `engine/scripts/fetch_native.py` 依 `engine/native-lock.json` 取得；
安裝檔內放在引擎旁的 `xtb/bin/xtb.exe`，用相對路徑呼叫；使用者不需要安裝，也沒有路徑設定欄）。

流程（一個分子）：RDKit ETKDGv3（randomSeed 42、1 個構型）＋MMFF94 預最佳化 → `xtb --gfn 2 --opt` 最佳化 →
在最佳化後的結構上 `xtb --gfn 2 --vfukui`（有限差分：中性、陰離子、陽離子三次單點，用原子電荷差）。
（xtb 6.8.0 同時給 `--opt --vfukui` 時只做最佳化，不輸出 Fukui，所以分兩步。）
每次計算用獨立的暫存資料夾（算完刪除）；執行緒數固定（OMP／MKL／OpenBLAS 都設為 THREADS）；每個結構有逾時；xtb 失敗回報原因，不丟例外。
同一結構（同一個輸入分子）在同一次執行內只算一次（程序內快取）。

**正負號慣例**（查 xtb 6.8.0 原始碼 `src/vertical.F90` 的 `vfukui`）：
  f(+) = q(N) − q(N+1)（中性減陰離子的原子電荷，電荷以「失去電子為正」記），f(−) = q(N−1) − q(N)，f(0) = [q(N−1) − q(N+1)] / 2。
  所以 f(+) 是「多一個電子時該原子多得的電子密度」（正值、各原子總和 ≈ +1），數值愈大＝愈容易被親核試劑攻擊（親電位點）；
  f(−) 是「少一個電子時該原子失去的電子密度」（正值、總和 ≈ +1），愈大＝愈容易被親電試劑攻擊（親核位點）。
  輸出表頭 `f(+) f(−) f(0)` 與此一致；氫也在表內（本模組只取重原子，所以重原子總和 < 1）。個別原子可為小的負值。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Any

from rdkit import Chem
from rdkit.Chem import AllChem, rdDistGeom

THREADS = 2
TIMEOUT_SECONDS = 240.0
XTB_VERSION_EXPECTED = "6.8.0"
FUKUI_MODEL = "xtb GFN2-xTB（Bannwarth, Ehlert & Grimme 2019）有限差分 Fukui 指數（xtb --vfukui；f(+) 用於親電位點、f(−) 用於親核位點）"
MAX_HEAVY_ATOMS = 150

_lock = threading.RLock()
_cache: dict[str, dict[str, Any]] = {}
_version: dict[str, str | None] = {}


class XtbError(RuntimeError):
    pass


def find_xtb() -> str | None:
    """安裝檔／開發環境的 xtb：環境變數 MOLEFORM_XTB_BUNDLE ＞ 引擎旁的 xtb/bin（安裝檔）＞ engine/.native/xtb/bin（開發與 CI 由 fetch_native.py 放入）。
    不看 PATH、也不看 MOLEFORM_XTB（那是描述值舊流程的路徑設定）。找不到回傳 None。"""
    exe = "xtb.exe" if os.name == "nt" else "xtb"
    env = os.environ.get("MOLEFORM_XTB_BUNDLE")
    if env:
        return env if os.path.isfile(env) else None
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 引擎資料夾（內有 moleform_core）
    for cand in (os.path.join(here, "xtb", "bin", exe), os.path.join(here, ".native", "xtb", "bin", exe)):
        if os.path.isfile(cand):
            return cand
    return None


def xtb_version(exe: str) -> str | None:
    with _lock:
        if exe in _version:
            return _version[exe]
    ver = None
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, creationflags=flags, stdin=subprocess.DEVNULL).stdout
        m = re.search(r"xtb version\s+([0-9][0-9.]*)", out)
        ver = m.group(1) if m else None
    except (OSError, subprocess.SubprocessError):
        ver = None
    with _lock:
        _version[exe] = ver
    return ver


def _xyz(mh: Chem.Mol) -> str:
    conf = mh.GetConformer()
    lines = [str(mh.GetNumAtoms()), "moleform"]
    for a in mh.GetAtoms():
        p = conf.GetAtomPosition(a.GetIdx())
        lines.append(f"{a.GetSymbol()} {p.x:.6f} {p.y:.6f} {p.z:.6f}")
    return "\n".join(lines) + "\n"


_FUKUI_ROW = re.compile(r"^\s*(\d+)([A-Za-z]{1,2})\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s*$")


def parse_fukui(text: str) -> list[tuple[int, str, float, float, float]]:
    """xtb 標準輸出裡最後一個 `Fukui functions:` 表：(1 起算的原子編號, 元素, f(+), f(−), f(0))。"""
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip().startswith("Fukui functions:"):
            start = i
    if start is None:
        return []
    rows = []
    for line in lines[start + 2 :]:
        m = _FUKUI_ROW.match(line)
        if not m:
            break
        rows.append((int(m.group(1)), m.group(2), float(m.group(3)), float(m.group(4)), float(m.group(5))))
    return rows


def _run(exe: str, args: list[str], cwd: str, deadline: float, threads: int | None = None) -> str:
    env = dict(os.environ)
    n = str(THREADS if threads is None else threads)
    env.update({"OMP_NUM_THREADS": n, "OPENBLAS_NUM_THREADS": n, "MKL_NUM_THREADS": n, "OMP_STACKSIZE": "500M"})
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    left = deadline - time.monotonic()
    if left <= 0:
        raise XtbError("超過逾時")
    out_path = os.path.join(cwd, "out.txt")
    with open(out_path, "w", encoding="utf-8", errors="replace") as out:
        proc = subprocess.Popen([exe, *args], cwd=cwd, stdout=out, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=env, creationflags=flags)
        try:
            proc.wait(timeout=left)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise XtbError(f"超過逾時（{TIMEOUT_SECONDS:g} 秒）") from None
    with open(out_path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    if proc.returncode != 0 and "normal termination of xtb" not in text:
        raise XtbError(f"xtb 結束代碼 {proc.returncode}")
    return text


def compute_fukui(mol: Chem.Mol, timeout: float | None = None) -> dict[str, Any]:
    """一個分子（無連接點、無明示氫）的重原子 Fukui 指數。
    回傳 {"status": "ok"|"missing", "fPlus"/"fMinus"/"f0": [每個重原子], "reason", "seconds", "xtbSeconds", "version", "cached"}。"""
    key = Chem.MolToSmiles(mol, canonical=False)
    with _lock:
        hit = _cache.get(key)
    if hit is not None:
        return {**hit, "cached": True}
    t0 = time.monotonic()

    def fail(reason: str) -> dict[str, Any]:
        return {"status": "missing", "reason": reason, "seconds": time.monotonic() - t0, "xtbSeconds": 0.0, "version": None, "cached": False}

    exe = find_xtb()
    if exe is None:
        return fail("沒有找到 xtb 執行檔（安裝檔應內含；開發環境請執行 engine/scripts/fetch_native.py）")
    if mol.GetNumHeavyAtoms() > MAX_HEAVY_ATOMS:
        return fail(f"分子太大（重原子超過 {MAX_HEAVY_ATOMS}），不做 xtb")
    charge = sum(a.GetFormalCharge() for a in mol.GetAtoms())
    if any(a.GetNumRadicalElectrons() for a in mol.GetAtoms()):
        return fail("含自由基，xtb 的 Fukui 指數只做閉殼層分子")
    mh = Chem.AddHs(mol)
    ps = rdDistGeom.ETKDGv3()
    ps.randomSeed = 42
    ps.numThreads = 1
    if rdDistGeom.EmbedMolecule(mh, ps) != 0:
        return fail("無法產生 3D 構型")
    try:
        if AllChem.MMFFHasAllMoleculeParams(mh):
            AllChem.MMFFOptimizeMolecule(mh, maxIters=2000, mmffVariant="MMFF94")
    except Exception:  # noqa: BLE001
        pass  # 預最佳化失敗不影響，xtb 會自己最佳化
    version = xtb_version(exe)
    work = tempfile.mkdtemp(prefix="moleform-fukui-")
    deadline = t0 + (TIMEOUT_SECONDS if timeout is None else timeout)
    try:
        with open(os.path.join(work, "in.xyz"), "w", encoding="ascii", newline="\n") as f:
            f.write(_xyz(mh))
        tx = time.monotonic()
        try:
            opt_text = _run(exe, ["in.xyz", "--gfn", "2", "--opt", "--chrg", str(charge), "--parallel", str(THREADS)], work, deadline)
            if "GEOMETRY OPTIMIZATION CONVERGED" not in opt_text:
                raise XtbError("xtb 幾何最佳化沒有收斂")
            if not os.path.isfile(os.path.join(work, "xtbopt.xyz")):
                raise XtbError("xtb 沒有輸出最佳化後的結構")
            text = _run(exe, ["xtbopt.xyz", "--gfn", "2", "--vfukui", "--chrg", str(charge), "--parallel", str(THREADS)], work, deadline)
        except XtbError as e:
            return {**fail(f"xtb 失敗：{e}"), "xtbSeconds": time.monotonic() - tx, "version": version}
        xtb_seconds = time.monotonic() - tx
        rows = parse_fukui(text)
        if len(rows) != mh.GetNumAtoms():
            return {**fail(f"xtb 的 Fukui 表有 {len(rows)} 列，應為 {mh.GetNumAtoms()}"), "xtbSeconds": xtb_seconds, "version": version}
        n = mol.GetNumAtoms()
        for i in range(n):
            if rows[i][1].capitalize() != mh.GetAtomWithIdx(i).GetSymbol():
                return {**fail("xtb 輸出的元素順序與輸入不符"), "xtbSeconds": xtb_seconds, "version": version}
        res = {
            "status": "ok",
            "reason": None,
            "fPlus": [rows[i][2] for i in range(n)],
            "fMinus": [rows[i][3] for i in range(n)],
            "f0": [rows[i][4] for i in range(n)],
            "sumPlusAll": sum(r[2] for r in rows),
            "sumMinusAll": sum(r[3] for r in rows),
            "seconds": time.monotonic() - t0,
            "xtbSeconds": xtb_seconds,
            "version": version,
            "charge": charge,
            "cached": False,
        }
        with _lock:
            _cache[key] = res
        return res
    finally:
        shutil.rmtree(work, ignore_errors=True)


def clear_cache() -> None:
    with _lock:
        _cache.clear()
