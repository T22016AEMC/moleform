"""pkasolver 的工作程序（任務 P8-14）：由 `pkasolver_adapter.predict_states` 啟動，不要直接執行。

協定：stdin 每行一個 JSON：{"op": "predict", "mol": "<RDKit Mol.ToBinary() 的十六進位字串>"}；stdout 每行一個 JSON：
{"ok": true, "result": {...}} 或 {"ok": false, "error": "..."}。stdin 關閉（引擎結束）就結束。
Dimorphite-DL 與 PyTorch 會往 stdout 印東西，所以把真正的 stdout 複製一份專供協定用，原本的 fd 1 轉到空裝置。
"""

from __future__ import annotations

import json
import os
import sys

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)


def main() -> int:
    proto = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 1)
    sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115

    from rdkit import Chem

    from moleform_core import pkasolver_adapter as ad

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
            if msg.get("op") != "predict":
                raise ValueError("未知的 op")
            mol = Chem.Mol(bytes.fromhex(msg["mol"]))
            res = ad.predict_states_local(mol)
            out = {"ok": True, "result": res}
        except Exception as e:  # noqa: BLE001
            out = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        proto.write(json.dumps(out) + "\n")
        proto.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
