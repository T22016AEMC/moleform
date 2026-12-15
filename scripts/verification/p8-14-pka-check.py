"""任務 P8-14：pkasolver 與 Hammett／Taft 在 Perrin 1981 書中全部實驗 pKa 上的檢驗（**只跑一次，不調參數**）。

事先定好的規則（跑之前寫下，結果出來後不改）：
1. 檢驗資料＝`docs/verification/phase7-pKa-輸出.md` 裡 Perrin 書的**實驗值**：§4–§5 算例（A 節各列備註「書的實驗值」的 13 筆；
   1,8-二胺基-3,6-二硫雜辛烷書給兩個值 9.06、9.47，取平均 9.265 當一筆，兩種方法也各取兩個氮的平均），再加 Table 1.2（13 筆）、Table 3.1（17 筆）、Table 3.2（11 筆），共 54 筆。
   書自己的「預測值」不是實驗值，不用。
2. 每筆的「目標位點」＝p7-5 腳本（`p7-5-pka.py`）用 `pick()` 選到的 Hammett／Taft 基團的 keyAtom（兩種方法比同一個原子；
   該分子沒有 Hammett／Taft 基團時這筆兩種方法都記算不出）。
3. pkasolver 在目標位點上的值：該分子所有 pkasolver 微態中，反應中心（含共振等價的酸根氧）落在目標原子的那些；
   有多個時取「類型相同」的：目標是胺（Hammett／Taft 的胺類式子）取共軛酸型（質子化態中心帶 +1 電荷），其餘取酸型（去質子態中心帶 −1）；仍有多個取標準差最小者。
   沒有微態落在目標位點、或 pkasolver 出錯 → 這筆 pkasolver「算不出」。
4. 誤差＝|估算 − 實驗|；平均絕對誤差（MAE）各自對「自己算得出的那些筆」計；另在「兩者都算得出的筆」上並列。
5. **採用規則**：在兩者都算得出的那些筆上，pkasolver 的 MAE 不比 Hammett／Taft 的 MAE 大超過 0.5，**且** pkasolver 算得出的筆數比 Hammett／Taft 多 → 採用；否則不採用。
6. 採用後結果頁 pKa 顯示「± pkasolver 在自己算得出的那些筆上的 MAE」；Hammett／Taft 退路顯示它自己的 MAE。
輸出：`docs/verification/p8-14-pka-檢驗.md`、`src/data/pka_test_errors.csv`（引擎讀這張表決定用不用 pkasolver 與 ±）。
執行：engine/.venv/Scripts/python scripts/verification/p8-14-pka-check.py
"""

from __future__ import annotations

import csv
import importlib.util
import io
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from rdkit import Chem  # noqa: E402

from moleform_core import pka, pkasolver_adapter  # noqa: E402

OUT_MD = ROOT / "docs" / "verification" / "p8-14-pka-檢驗.md"
OUT_CSV = ROOT / "src" / "data" / "pka_test_errors.csv"

spec = importlib.util.spec_from_file_location("p75", ROOT / "scripts" / "verification" / "p7-5-pka.py")
p75 = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
spec.loader.exec_module(p75)  # type: ignore[union-attr]

# A 節（§4–§5）書的實驗值：標籤 → 實驗值（只有書印了「書的實驗值」的列）
A_EXP = {
    "4-氯-3,5-二甲基酚": 9.71,
    "苯六酚": 9.0,
    "苦味酸": 0.33,
    "2,6-二氯-1,4-苯二酚，C1 上的 −OH": 7.30,
    "3,4,5-三羥基苯甲酸，−COOH": 4.46,
    "4-溴-1,2-苯二甲酸，較強的 −COOH": 2.50,
    "4-羥基-3,5-二甲氧基苯甲酸，−COOH": 4.34,
    "3-碘-4-甲硫基苯胺": 3.44,
    "4-溴-3-硝基苯胺": 1.80,
    "2-(甲胺基)乙醯胺": 8.31,
    "乙酸 2-(二甲胺基)乙酯": 8.35,
    "2,3-二羥基-2-羥甲基丙酸": 3.29,
    "1,8-二胺基-3,6-二硫雜辛烷": (9.06 + 9.47) / 2,
}


def entries() -> list[dict]:
    rows: list[dict] = []
    for label, smi, how, _book, where, _stat, _note in p75.WORKED:
        if label in A_EXP:
            rows.append({"set": "A", "label": label, "smiles": smi, "how": how, "exp": A_EXP[label], "where": where})
    for set_name, table in (("1.2", p75.TABLE_1_2), ("3.1", p75.TABLE_3_1), ("3.2", p75.TABLE_3_2)):
        for label, smi, exp in table:
            rows.append({"set": set_name, "label": label, "smiles": smi, "how": 0, "exp": exp, "where": f"Table {set_name}"})
    return rows


def pk_value(mol: Chem.Mol, target: int, is_base: bool, states: list[dict]) -> dict | None:
    cands = [s for s in states if target in s["atoms"]]
    if not cands:
        return None
    want = [s for s in cands if (s["centerCharges"][0] == 1) == is_base]
    pool = want or cands
    return min(pool, key=lambda s: s["stddev"])


def main() -> None:
    t0 = time.monotonic()
    ok, err = pkasolver_adapter.available()
    if not ok:
        raise SystemExit(f"pkasolver 無法載入，檢驗不能做：{err}")
    rows = entries()
    assert sum(1 for r in rows if r["set"] == "A") == len(A_EXP) == 13, "A 節實驗值的標籤對不上"
    assert len(rows) == 54, len(rows)
    out: list[dict] = []
    for r in rows:
        smi = r["smiles"]
        mol = Chem.MolFromSmiles(smi)
        groups = pka.groups_for_mol(pka.cap_attachments(mol))  # 只用 Hammett／Taft（不經過 /pka 的新流程）
        g = p75.pick(groups, r["how"])
        ht_val = None
        ht_class = ""
        target = None
        is_base = False
        if g is not None:
            target = g["keyAtom"]
            ht_class = g["className"]
            is_base = "conj_acid" in g["classId"]
            if g["quantity"]["status"] == "predicted":
                ht_val = g["quantity"]["value"]
        pk_val = pk_std = None
        pk_note = ""
        res = pkasolver_adapter.predict_states(mol)
        if res["status"] == "error":
            pk_note = res["reason"] or "pkasolver 出錯"
        elif target is None:
            pk_note = "沒有 Hammett／Taft 基團，無法決定目標位點"
        else:
            if r["label"] == "1,8-二胺基-3,6-二硫雜辛烷":
                ns = [a.GetIdx() for a in mol.GetAtoms() if a.GetAtomicNum() == 7]
                vals = []
                for n in ns:
                    s = pk_value(mol, n, True, res["states"])
                    if s is not None:
                        vals.append(s["pka"])
                if vals:
                    pk_val = sum(vals) / len(vals)
                    pk_std = 0.0
                    pk_note = f"兩個氮取平均（{len(vals)} 個有值）"
                else:
                    pk_note = "pkasolver 沒有微態落在兩個氮上"
                if g is not None:
                    ns_ht = [x for x in groups if x["quantity"]["status"] == "predicted"]
                    if ns_ht:
                        ht_val = sum(x["quantity"]["value"] for x in ns_ht) / len(ns_ht)
            else:
                s = pk_value(mol, target, is_base, res["states"])
                if s is not None:
                    pk_val, pk_std = s["pka"], s["stddev"]
                else:
                    pk_note = "pkasolver 沒有微態落在目標位點" + (f"（{res['reason']}）" if res["reason"] else "")
        out.append({**r, "ht": ht_val, "ht_class": ht_class, "pk": pk_val, "pk_std": pk_std, "pk_note": pk_note, "target": target, "ht_reason": (g or {}).get("reason") if ht_val is None else None})

    def mae(vals: list[float]) -> float | None:
        return sum(vals) / len(vals) if vals else None

    pk_err = [abs(o["pk"] - o["exp"]) for o in out if o["pk"] is not None]
    ht_err = [abs(o["ht"] - o["exp"]) for o in out if o["ht"] is not None]
    common = [o for o in out if o["pk"] is not None and o["ht"] is not None]
    pk_c = [abs(o["pk"] - o["exp"]) for o in common]
    ht_c = [abs(o["ht"] - o["exp"]) for o in common]
    mae_pk, mae_ht = mae(pk_err), mae(ht_err)
    mae_pk_c, mae_ht_c = mae(pk_c), mae(ht_c)
    n_pk, n_ht = len(pk_err), len(ht_err)
    adopt = bool(mae_pk_c is not None and mae_ht_c is not None and mae_pk_c <= mae_ht_c + 0.5 and n_pk > n_ht)

    # ---- 寫 CSV（引擎讀）----
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["method", "n_total", "n_computed", "mae", "max_error", "n_common", "mae_common", "adopted", "source"])
    src = "任務 P8-14 檢驗（scripts/verification/p8-14-pka-check.py 只跑一次）；Perrin 1981 書中實驗值 §4–§5 算例、Table 1.2、3.1、3.2"
    w.writerow(["pkasolver", len(out), n_pk, f"{mae_pk:.3f}", f"{max(pk_err):.2f}", len(common), f"{mae_pk_c:.3f}", "yes" if adopt else "no", src])
    w.writerow(["hammett_taft", len(out), n_ht, f"{mae_ht:.3f}", f"{max(ht_err):.2f}", len(common), f"{mae_ht_c:.3f}", "yes", src])
    OUT_CSV.write_text(buf.getvalue(), encoding="utf-8", newline="\n")

    # ---- 寫 Markdown ----
    L: list[str] = []
    L += ["# 任務 P8-14 輸出：pkasolver 與 Hammett／Taft 對 Perrin 1981 書中實驗 pKa 的檢驗", ""]
    L += [
        "產生方式：`engine/.venv/Scripts/python scripts/verification/p8-14-pka-check.py`（**只跑一次，沒有調任何參數**；規則在該檔開頭，跑之前就寫好）。",
        f"pkasolver：{pkasolver_adapter.PKASOLVER_NAME}（模型載入 {pkasolver_adapter.loaded_seconds():.1f} 秒，全部 {len(out)} 筆共 {time.monotonic() - t0:.1f} 秒含模型載入與 Hammett／Taft）。",
        "實驗值全是書中印出的數字（Perrin, Dempsey & Serjeant 1981）；沒有使用者的實測值（D02）。差＝估算 − 實驗。SMILES 不用反引號標示（避免改動黃金檔）。",
        "",
        "## 結果",
        "",
        "| | 筆數（共 %d） | 平均絕對誤差 | 最大誤差 | 兩者都算得出的筆（%d）上的平均絕對誤差 |" % (len(out), len(common)),
        "|---|---|---|---|---|",
        f"| pkasolver | {n_pk} | {mae_pk:.3f} | {max(pk_err):.2f} | {mae_pk_c:.3f} |",
        f"| Hammett／Taft | {n_ht} | {mae_ht:.3f} | {max(ht_err):.2f} | {mae_ht_c:.3f} |",
        "",
        f"採用規則（事先定好）：兩者都算得出的筆上 pkasolver 的 MAE（{mae_pk_c:.3f}）不比 Hammett／Taft（{mae_ht_c:.3f}）大超過 0.5，且 pkasolver 算得出的筆數（{n_pk}）比 Hammett／Taft（{n_ht}）多。",
        f"**判定：{'採用 pkasolver（Hammett／Taft 作為 pkasolver 算不出時的退路）' if adopt else '不採用 pkasolver（維持 Hammett／Taft），回報使用者'}。**",
        "",
        "## 逐筆",
        "",
        "| 來源 | 分子 | SMILES | 實驗 | pkasolver | 差 | ± 模型間標準差 | Hammett／Taft | 差 | 說明 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for o in out:
        pk_t = "—" if o["pk"] is None else f"{o['pk']:.2f}"
        pk_d = "" if o["pk"] is None else f"{o['pk'] - o['exp']:+.2f}"
        sd = "" if o["pk_std"] is None else f"{o['pk_std']:.2f}"
        ht_t = "—" if o["ht"] is None else f"{o['ht']:.2f}"
        ht_d = "" if o["ht"] is None else f"{o['ht'] - o['exp']:+.2f}"
        note = "；".join(x for x in (o["pk_note"], (o["ht_reason"] or "")[:60]) if x)
        L.append(f"| {o['set']} | {o['label']} | {o['smiles']} | {o['exp']:.2f} | {pk_t} | {pk_d} | {sd} | {ht_t} | {ht_d} | {note} |")
    L += [""]
    OUT_MD.write_text("\n".join(L), encoding="utf-8", newline="\n")
    print(f"wrote {OUT_MD} and {OUT_CSV}")
    print(f"pkasolver n={n_pk} MAE={mae_pk:.3f}; H/T n={n_ht} MAE={mae_ht:.3f}; common n={len(common)} pk={mae_pk_c:.3f} ht={mae_ht_c:.3f}; adopt={adopt}")


if __name__ == "__main__":
    main()
