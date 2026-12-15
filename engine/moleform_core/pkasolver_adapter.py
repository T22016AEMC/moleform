"""pkasolver（MIT；Mayr et al. 2022）的包裝層（任務 P8-14，D77 補註）。

pkasolver 不在 PyPI，由 `engine/scripts/fetch_native.py` 依 `engine/native-lock.json` 的固定 commit 與 SHA-256 從 GitHub 下載、
把 `pkasolver/` 套件資料夾（含 50 個預訓練模型）放進 site-packages；依賴的 PyTorch（CPU）、torch_geometric、pandas 等在 requirements.txt。
Dimorphite-DL（Apache-2.0）是 pkasolver 內附的 `pkasolver/dimorphite_dl/`。

這個檔案做三件事，都不改 pkasolver 的檔案：
1. **模型結構**：pkasolver 主線（commit 96db973）的 `GINpKa` 沒有 BatchNorm 與最後的線性層，和它自己附的 `best_model_*.pt` 對不上
   （載入會報 Missing／Unexpected key）。這裡用 PyG 2.0 的 GIN 結構（每層 GINConv(Linear–BatchNorm–ReLU–Linear)、每層之後 ReLU、最後 `lin`）取代，
   鍵名與檔案相符。檢查：pkasolver 自己的測試（`pkasolver/tests/test_query.py`）給吡啶 5.217、乙酸 4.619、哌啶 11.142；本結構給 4.99、4.19、10.98
   （差 0.15–0.4，同一方向；原因不明，可能是 RDKit 版本造成特徵不同；本卡不調整）。
2. **numpy 2**：`float(np.average(...))` 在 numpy 2.x 對形狀 (1,) 的陣列會報錯，改取 `[0]`。
3. **Dimorphite-DL 讀 sys.argv**：它內部用 argparse 解析 `sys.argv`，引擎的命令列參數會讓它失敗；呼叫期間暫時換成空的 argv（鎖保護）。
另外 `pkasolver.query` 在最上面匯入 cairosvg（LGPL）與 svgutils 只為了畫圖；引擎不畫圖，這裡放入空模組擋掉，**不安裝這兩個套件**。

只做推論，不訓練。ensemble 為 25 個模型（pkasolver 預設）；`pka_stddev` 是 25 個模型輸出的標準差。

**執行方式**：引擎主程序**不匯入 PyTorch**。第一次要算時才啟動一個工作程序（`pkasolver_worker.py`，同一個 Python），用一行一個 JSON 的管線溝通；
原因：(1) 引擎啟動有 20 秒的等待上限，而 PyTorch 匯入加 25 個模型載入要十幾秒；(2) 引擎 main() 的註解記載 Windows 上「另一個執行緒卡在讀 stdin 時，
請求中途第一次載入大型擴充模組會卡死整個引擎」；(3) 逾時可以直接結束工作程序，不會拖住引擎。工作程序在引擎結束時（stdin 關閉）自己結束。
`predict_states_local` 是工作程序內（與測試）用的同程序版本；環境變數 MOLEFORM_PKASOLVER_INPROC=1 讓 `predict_states` 也走同程序。
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
import types
from typing import Any

from rdkit import Chem

TORCH_THREADS = 2
NUM_MODELS = 25
PKASOLVER_NAME = "pkasolver（Mayr et al. 2022，MIT）pkasolver-lite 25 模型 ensemble"

_lock = threading.RLock()
_model: Any = None
_load_error: str | None = None
_loaded_seconds: float | None = None
_cache: dict[str, dict[str, Any]] = {}


def _install_stubs() -> None:
    for name in ("cairosvg", "svgutils", "svgutils.transform"):
        if name not in sys.modules:
            sys.modules[name] = types.ModuleType(name)


def _patch_architecture() -> None:
    import torch
    import torch.nn.functional as F
    from torch.nn import BatchNorm1d, Linear, ModuleList, ReLU, Sequential
    from torch_geometric.nn import GINConv

    import pkasolver.ml_architecture as ma

    class GINCompat(torch.nn.Module):
        """PyG 2.0 的 GIN（與 pkasolver 附的 .pt 檔鍵名一致）。"""

        def __init__(self, in_channels: int, hidden_channels: int, num_layers: int, out_channels: int, dropout: float):
            super().__init__()
            self.dropout = dropout
            convs = []
            for i in range(num_layers):
                ic = in_channels if i == 0 else hidden_channels
                convs.append(GINConv(Sequential(Linear(ic, hidden_channels), BatchNorm1d(hidden_channels), ReLU(), Linear(hidden_channels, hidden_channels))))
            self.convs = ModuleList(convs)
            self.lin = Linear(hidden_channels, out_channels)

        def forward(self, x, edge_index):  # noqa: ANN001
            for conv in self.convs:
                x = F.relu(conv(x, edge_index))
                x = F.dropout(x, p=self.dropout, training=self.training)
            return self.lin(x)

        _return_lin = staticmethod(ma.GINpKa._return_lin)

    ma.GINpKa = GINCompat

    import numpy as np

    import pkasolver.query as q

    def predict_pka_value(self, loader):  # noqa: ANN001
        assert len(loader) == 1
        out: list[float] = []
        for data in loader:
            data.to(device=self.device)
            consensus = []
            for model in self.models:
                y = model(x_p=data.x_p, x_d=data.x_d, edge_attr_p=data.edge_attr_p, edge_attr_d=data.edge_attr_d, data=data).reshape(-1).detach()
                consensus.append(y.tolist())
            out.extend((float(np.average(consensus, axis=0)[0]), float(np.std(consensus, axis=0)[0])))
        return out

    q.QueryModel.predict_pka_value = predict_pka_value


def load_model() -> tuple[Any, str | None]:
    """載入 25 個模型（第一次約數秒到十幾秒，之後同一程序內重用）。回傳 (模型, 失敗原因)。"""
    global _model, _load_error, _loaded_seconds
    with _lock:
        if _model is not None or _load_error is not None:
            return _model, _load_error
        t0 = time.monotonic()
        try:
            _install_stubs()
            import torch

            torch.set_num_threads(TORCH_THREADS)
            _patch_architecture()
            from pkasolver.query import QueryModel

            old_argv = sys.argv
            sys.argv = [old_argv[0] if old_argv else "moleform"]
            try:
                _model = QueryModel(num_models=NUM_MODELS, device="cpu")
            finally:
                sys.argv = old_argv
        except Exception as e:  # noqa: BLE001
            _load_error = f"pkasolver 無法載入：{type(e).__name__}: {e}"
        _loaded_seconds = time.monotonic() - t0
        return _model, _load_error


def available() -> tuple[bool, str | None]:
    _, err = load_model()
    return err is None, err


def loaded_seconds() -> float | None:
    return _loaded_seconds


def _skeleton(m: Chem.Mol) -> Chem.Mol:
    """原子種類與連結不變，其餘（電荷、氫、鍵級、芳香性）全部抹掉：只用來找兩個結構的原子對應。"""
    rw = Chem.RWMol(m)
    for a in rw.GetAtoms():
        a.SetFormalCharge(0)
        a.SetNumExplicitHs(0)
        a.SetNoImplicit(True)
        a.SetIsAromatic(False)
        a.SetIsotope(0)
        a.SetAtomMapNum(0)
    for b in rw.GetBonds():
        b.SetBondType(Chem.BondType.SINGLE)
        b.SetIsAromatic(False)
    return rw.GetMol()


def map_to_input(mol: Chem.Mol, state_mol: Chem.Mol) -> list[int] | None:
    """state_mol 的原子編號 → 輸入分子的原子編號。pkasolver 內部的 Dimorphite-DL 會重寫 SMILES，原子順序常和輸入不同。
    先試相同順序；不同時找骨架（原子種類與連結）的同構對應，取第一個（對稱位置等價）。找不到回傳 None。"""
    if mol.GetNumAtoms() != state_mol.GetNumAtoms():
        return None
    ident = all(x.GetAtomicNum() == y.GetAtomicNum() for x, y in zip(mol.GetAtoms(), state_mol.GetAtoms())) and (
        {tuple(sorted((b.GetBeginAtomIdx(), b.GetEndAtomIdx()))) for b in mol.GetBonds()} == {tuple(sorted((b.GetBeginAtomIdx(), b.GetEndAtomIdx()))) for b in state_mol.GetBonds()}
    )
    if ident:
        return list(range(mol.GetNumAtoms()))
    match = _skeleton(mol).GetSubstructMatch(_skeleton(state_mol))
    # GetSubstructMatch(query) 回傳「query 的第 i 個原子 → 目標的原子編號」；query 是 state_mol
    return list(match) if match else None


def equivalent_acid_atoms(mol: Chem.Mol, atom: int) -> list[int]:
    """羧酸、磺酸、磷酸的氧在去質子後共振等價：回傳與 atom 同屬一個酸根中心的所有末端氧（含 atom）。"""
    a = mol.GetAtomWithIdx(atom)
    if a.GetAtomicNum() != 8:
        return [atom]
    out = {atom}
    for nb in a.GetNeighbors():
        if nb.GetAtomicNum() in (6, 15, 16):
            for o in nb.GetNeighbors():
                if o.GetAtomicNum() == 8 and o.GetDegree() == 1:
                    out.add(o.GetIdx())
    return sorted(out)


def predict_states_local(mol: Chem.Mol) -> dict[str, Any]:
    """一個分子（無連接點、無明示氫）的所有可解離位點。回傳
    {"status": "ok"|"none"|"error", "states": [...], "reason": ..., "seconds": ..., "unmapped": [...]}。
    states 每項：pka、stddev、atom（輸入分子的原子編號）、atoms（含共振等價的氧）、acidSide（質子化態 SMILES）、baseSide（去質子態）、charge 變化。
    同一個輸入只算一次（程序內快取）。"""
    key = Chem.MolToSmiles(mol, canonical=False)
    with _lock:
        hit = _cache.get(key)
    if hit is not None:
        return {**hit, "cached": True}
    model, err = load_model()
    t0 = time.monotonic()
    if model is None:
        res: dict[str, Any] = {"status": "error", "states": [], "reason": err, "seconds": 0.0, "unmapped": []}
        return res
    try:
        from pkasolver.query import calculate_microstate_pka_values

        with _lock:
            old_argv = sys.argv
            sys.argv = [old_argv[0] if old_argv else "moleform"]
            try:
                states = calculate_microstate_pka_values(Chem.Mol(mol), query_model=model)
            finally:
                sys.argv = old_argv
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "states": [], "reason": f"pkasolver 執行失敗：{type(e).__name__}: {e}", "seconds": time.monotonic() - t0, "unmapped": []}
    out: list[dict[str, Any]] = []
    unmapped: list[dict[str, Any]] = []
    for s in states:
        prot, deprot = s.protonated_mol, s.deprotonated_mol
        center = int(s.reaction_center_idx)
        item = {
            "pka": float(s.pka),
            "stddev": float(s.pka_stddev),
            "protonated": Chem.MolToSmiles(prot),
            "deprotonated": Chem.MolToSmiles(deprot),
            "centerCharges": [prot.GetAtomWithIdx(center).GetFormalCharge(), deprot.GetAtomWithIdx(center).GetFormalCharge()],
        }
        mapping = map_to_input(mol, prot)
        if mapping is not None and center < len(mapping):
            item["atom"] = mapping[center]
            item["atoms"] = equivalent_acid_atoms(mol, mapping[center])
            out.append(item)
        else:
            item["atom"] = None
            unmapped.append(item)
    out.sort(key=lambda x: (x["atom"], x["pka"]))
    res = {
        "status": "ok" if out else "none",
        "states": out,
        "reason": None if out else ("pkasolver 找不到可解離位點" if not unmapped else "pkasolver 的結構與輸入的原子編號對不上"),
        "seconds": time.monotonic() - t0,
        "unmapped": unmapped,
    }
    with _lock:
        _cache[key] = res
    return {**res, "cached": False}


def clear_cache() -> None:
    with _lock:
        _cache.clear()
    with _client_lock:
        _client_cache.clear()


# ---------------------------------------------------------------- 工作程序（引擎主程序用）

WORKER_FIRST_TIMEOUT = 240.0
WORKER_TIMEOUT = 120.0
_client_lock = threading.RLock()
_client_cache: dict[str, dict[str, Any]] = {}
_proc: subprocess.Popen | None = None
_lines: "queue.Queue[str | None]" = queue.Queue()
_proc_requests = 0


def _worker_alive() -> bool:
    return _proc is not None and _proc.poll() is None


def _start_worker() -> None:
    global _proc, _lines, _proc_requests
    engine_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = os.path.join(engine_dir, "moleform_core", "pkasolver_worker.py")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    _lines = queue.Queue()
    _proc = subprocess.Popen(
        [sys.executable, "-I", "-u", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=engine_dir, env=env,
        creationflags=flags, text=True, encoding="utf-8", bufsize=1,
    )
    _proc_requests = 0
    q, pr = _lines, _proc

    def reader() -> None:
        assert pr.stdout is not None
        for line in pr.stdout:
            q.put(line)
        q.put(None)

    threading.Thread(target=reader, daemon=True, name="pkasolver-reader").start()


def _stop_worker() -> None:
    global _proc
    pr = _proc
    _proc = None
    if pr is not None and pr.poll() is None:
        try:
            pr.kill()
            pr.wait(timeout=10)
        except Exception:  # noqa: BLE001
            pass


def _worker_call(msg: dict[str, Any], timeout: float) -> dict[str, Any]:
    if not _worker_alive():
        _start_worker()
    assert _proc is not None and _proc.stdin is not None
    _proc.stdin.write(json.dumps(msg) + "\n")
    _proc.stdin.flush()
    try:
        line = _lines.get(timeout=timeout)
    except queue.Empty:
        _stop_worker()
        raise TimeoutError(f"pkasolver 工作程序超過 {timeout:g} 秒沒有回應，已結束它") from None
    if line is None:
        _stop_worker()
        raise RuntimeError("pkasolver 工作程序意外結束")
    return json.loads(line)


def predict_states(mol: Chem.Mol) -> dict[str, Any]:
    """同 predict_states_local，但在工作程序裡算（見模組說明）。同一個輸入在同一次執行內只算一次。"""
    if os.environ.get("MOLEFORM_PKASOLVER_INPROC") == "1":
        return predict_states_local(mol)
    key = Chem.MolToSmiles(mol, canonical=False)
    with _client_lock:
        hit = _client_cache.get(key)
        if hit is not None:
            return {**hit, "cached": True}
        global _proc_requests
        t0 = time.monotonic()
        try:
            first = _proc_requests == 0
            reply = _worker_call({"op": "predict", "mol": mol.ToBinary().hex()}, WORKER_FIRST_TIMEOUT if first else WORKER_TIMEOUT)
            _proc_requests += 1
        except (OSError, RuntimeError, TimeoutError, ValueError) as e:
            return {"status": "error", "states": [], "reason": f"pkasolver 工作程序失敗：{e}", "seconds": time.monotonic() - t0, "unmapped": [], "cached": False}
        if not reply.get("ok"):
            return {"status": "error", "states": [], "reason": reply.get("error") or "pkasolver 工作程序回報錯誤", "seconds": time.monotonic() - t0, "unmapped": [], "cached": False}
        res = reply["result"]
        res["seconds"] = time.monotonic() - t0  # 含程序間傳輸；第一次含載入模型
        _client_cache[key] = res
        return {**res, "cached": False}


def shutdown_worker() -> None:
    with _client_lock:
        _stop_worker()
