"""引擎原型的自動檢查（任務 039 B-6）：只監聽 127.0.0.1、權杖、握手、格式驗證、stdin 關閉即結束。

執行：python -m unittest discover -s engine/tests -v
"""

from __future__ import annotations

import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import unittest

ENGINE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "moleform_engine.py")


class EngineProcessTest(unittest.TestCase):
    def setUp(self) -> None:
        self.token = secrets.token_hex(32)
        self.proc = subprocess.Popen(
            [sys.executable, "-I", ENGINE],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        assert self.proc.stdin and self.proc.stdout
        self.proc.stdin.write(self.token + "\n")
        self.proc.stdin.flush()
        line = json.loads(self.proc.stdout.readline())
        self.assertEqual(line["event"], "listening")
        self.host, self.port = line["host"], line["port"]

    def tearDown(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=10)
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            if stream and not stream.closed:
                stream.close()

    def request(self, method: str, path: str, body: object | None = None, headers: dict | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Authorization": f"Bearer {self.token}"}
        h.update(headers or {})
        data = None if body is None else json.dumps(body).encode("utf-8")
        if data is not None:
            h["Content-Type"] = "application/json"
        conn.request(method, path, body=data, headers=h)
        resp = conn.getresponse()
        payload = json.loads(resp.read().decode("utf-8"))
        conn.close()
        return resp.status, payload

    def test_binds_loopback_only(self) -> None:
        self.assertEqual(self.host, "127.0.0.1")
        self.assertGreater(self.port, 0)
        # 用本機其他位址（若有）連線應失敗
        try:
            others = {ai[4][0] for ai in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
        except socket.gaierror:
            others = set()
        for addr in others - {"127.0.0.1"}:
            with self.subTest(addr=addr), self.assertRaises(OSError):
                socket.create_connection((addr, self.port), timeout=1).close()

    def test_rejects_missing_or_wrong_token(self) -> None:
        self.assertEqual(self.request("GET", "/handshake", headers={"Authorization": ""})[0], 401)
        self.assertEqual(self.request("GET", "/handshake", headers={"Authorization": "Bearer wrong"})[0], 401)

    def test_rejects_browser_origin(self) -> None:
        self.assertEqual(self.request("GET", "/handshake", headers={"Origin": "http://example.com"})[0], 403)

    def test_handshake_reports_versions(self) -> None:
        status, body = self.request("GET", "/handshake")
        self.assertEqual(status, 200)
        self.assertEqual(body["engine"], "moleform-engine")
        self.assertEqual(body["protocol"], 1)
        self.assertEqual(body["python"].split(".")[:2], [str(sys.version_info.major), str(sys.version_info.minor)])
        self.assertEqual(set(body["packages"]), {"numpy", "scipy", "rdkit"})
        self.assertEqual(body["statuses"], ["measured", "literature", "fitted", "predicted", "assumed", "missing"])

    def test_quantity_format_roundtrip(self) -> None:
        q = {"value": 1.05, "unit": "g/cm3", "source": "格式示範（非真實數值）", "status": "assumed"}
        status, body = self.request("POST", "/demo/quantity", {"quantity": q})
        self.assertEqual(status, 200)
        self.assertEqual(body["quantity"], q)
        missing = {"value": None, "unit": "K", "source": "", "status": "missing"}
        self.assertEqual(self.request("POST", "/demo/quantity", {"quantity": missing})[0], 200)

    def test_quantity_format_errors(self) -> None:
        bad = [
            {"value": 1, "unit": "K", "source": "x", "status": "guessed"},
            {"value": 1, "unit": "K", "source": "x", "status": "missing"},
            {"value": None, "unit": "K", "source": "x", "status": "measured"},
            {"value": "1", "unit": "K", "source": "x", "status": "fitted"},
            {"value": 1, "unit": "K", "status": "fitted"},
            {"value": 1, "unit": "K", "source": "x", "status": "fitted", "extra": 1},
        ]
        for q in bad:
            with self.subTest(q=q):
                status, body = self.request("POST", "/demo/quantity", {"quantity": q})
                self.assertEqual(status, 400)
                self.assertFalse(body["ok"])

    def test_vw_ok_missing_invalid(self) -> None:
        """任務 M01：POST /vw。與 TypeScript 黃金輸出的數值相同（聚苯乙烯單元），缺基團回 missing，無效 SMILES 回 400。"""
        status, body = self.request("POST", "/vw", {"smiles": "[*:1]CC([*:2])c1ccccc1"})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        q = body["quantity"]
        self.assertEqual(set(q), {"value", "unit", "source", "status", "methodId"})
        self.assertEqual(q["status"], "predicted")
        self.assertEqual(q["unit"], "cm³/mol")
        self.assertAlmostEqual(q["value"], 62.83, places=9)  # 10.23 + 52.6（Table 4.2）
        self.assertTrue(body["polymer"])
        self.assertEqual([g["id"] for g in body["groups"]], ["V01", "V02"])
        # 缺基團（噻吩的 S 與芳香碳）：書不計算，列出原子
        # 任務 P8-9（D77）：書的 Table 4.2 缺基團時改用 3D 凡德瓦體積補值並標明來源（原本綁「缺值」）
        status, body = self.request("POST", "/vw", {"smiles": "c1ccsc1"})
        self.assertEqual(status, 200)
        self.assertEqual(body["quantity"]["status"], "predicted")
        self.assertEqual(body["vwSource"], "3d")
        self.assertIn("3D 凡德瓦體積", body["quantity"]["source"])
        self.assertTrue(body["missing"])
        self.assertEqual({m["element"] for m in body["missing"]} >= {"S"}, True)
        # 無法解析、空字串、多個分子、缺欄位、型別錯誤
        for bad in ({"smiles": "xyz"}, {"smiles": ""}, {"smiles": "CC.CC"}, {}, {"smiles": 1}, {"smiles": "C" * 10001}):
            with self.subTest(bad=str(bad)[:40]):
                status, body = self.request("POST", "/vw", bad)
                self.assertEqual(status, 400)
                self.assertFalse(body["ok"])

    def test_vw_requires_token(self) -> None:
        self.assertEqual(self.request("POST", "/vw", {"smiles": "CC"}, headers={"Authorization": "Bearer wrong"})[0], 401)

    def test_tg_ok_calibrated_missing_invalid(self) -> None:
        """任務 M02：POST /tg。書中基團算得出（PVC：ΣYg 22.1／ΣM 62.5）、含校準基團（PVPh）、缺基團回 missing，無效輸入回 400。"""
        # 任務 P8-51：最相似結構的相似度 ≥ 0.65 時先用公開資料法（PVC 在公開資料集內，相似度 1.0）；書的基團加成仍由 method_resolve.book_tg 提供
        status, body = self.request("POST", "/tg", {"smiles": "*CC(Cl)*"})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        q = body["quantity"]
        self.assertEqual(set(q), {"value", "unit", "source", "status", "uncertainty", "methodId"})
        self.assertEqual((q["status"], q["unit"], body["method"], q["methodId"]), ("predicted", "K", "publicTg", "tg.public"))
        self.assertGreater(q["uncertainty"]["value"], 0)
        self.assertIn("非實測值", body["disclaimer"])
        from moleform_core import method_resolve as mr

        book = mr.book_tg("*CC(Cl)*")
        self.assertAlmostEqual(book["tgK"], 1000 * 22.1 / 62.5, places=9)
        self.assertFalse(book["containsCalibrated"])
        # 含校準基團（酚羥基，D54）：書的方法仍算得出且標示；聚羥基苯乙烯在公開資料集內，端點改用公開資料法（153.0 °C）
        book = mr.book_tg("[*:1]CC([*:2])c1ccc(O)cc1")
        self.assertTrue(book["containsCalibrated"])
        status, body = self.request("POST", "/tg", {"smiles": "[*:1]CC([*:2])c1ccc(O)cc1"})
        self.assertEqual(status, 200)
        self.assertEqual(body["quantity"]["status"], "predicted")
        self.assertEqual(body["method"], "publicTg")
        self.assertAlmostEqual(body["quantity"]["value"] - 273.15, 153.0, delta=0.5)
        # 書的基團缺值（鄰甲酚酚醛，公開代表結構；與公開資料集的相似度 0.62 < 0.65，不用公開資料法）：任務 P8-8（D74 補註、D75）改為新方法補值並標明，書缺的原子仍列出
        # （任務 P8-51：原本用的聚丙烯腈在公開資料集內，端點改用公開資料法，所以換結構）
        status, body = self.request("POST", "/tg", {"smiles": "*Cc1cc(C)c(O)c(*)c1"})
        self.assertEqual(status, 200)
        self.assertEqual(body["quantity"]["status"], "predicted")
        self.assertEqual(body["method"], "newMethod")
        self.assertTrue(body["bookMissing"])
        # 無法解析、空字串、空白、沒有重原子、缺欄位、型別錯誤、太長
        for bad in ({"smiles": "xyz"}, {"smiles": ""}, {"smiles": "   "}, {"smiles": "[H+]"}, {"smiles": "*"}, {}, {"smiles": 1}, {"smiles": "C" * 10001}):
            with self.subTest(bad=str(bad)[:40]):
                status, body = self.request("POST", "/tg", bad)
                self.assertEqual(status, 400)
                self.assertFalse(body["ok"])

    def test_tg_requires_token(self) -> None:
        self.assertEqual(self.request("POST", "/tg", {"smiles": "CC"}, headers={"Authorization": "Bearer wrong"})[0], 401)

    def test_vm_ok_missing_unsupported_invalid(self) -> None:
        """任務 M03：POST /vm。聚苯乙烯（Vm = ΣVa 100.53、玻璃態）、聚乙烯（橡膠態）、缺基團、小分子（不支援）、無效輸入回 400。"""
        status, body = self.request("POST", "/vm", {"smiles": "[*:1]CC([*:2])c1ccccc1"})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        q = body["quantity"]
        self.assertEqual(set(q), {"value", "unit", "source", "status"})
        self.assertEqual((q["status"], q["unit"]), ("predicted", "cm³/mol"))
        self.assertAlmostEqual(q["value"], 16.37 + 84.16, places=9)
        self.assertEqual((body["density"]["status"], body["density"]["unit"]), ("predicted", "g/cm³"))
        self.assertAlmostEqual(body["density"]["value"], body["unitMass"] / q["value"], places=12)
        self.assertEqual(body["state"]["state"], "glassy")
        self.assertEqual(body["glassy"], body["rubbery"])
        self.assertIn("非實測", body["disclaimer"])
        status, body = self.request("POST", "/vm", {"smiles": "*CC*"})
        self.assertEqual((status, body["state"]["state"]), (200, "rubbery"))
        # 缺基團：不計算，列出原子與補充說明
        status, body = self.request("POST", "/vm", {"smiles": "*CC(=O)OCC*"})
        self.assertEqual(status, 200)
        self.assertEqual(body["quantity"]["status"], "missing")
        self.assertIsNone(body["quantity"]["value"])
        self.assertTrue(body["missing"])
        # 不含 * 的小分子：200、missing、unsupported
        status, body = self.request("POST", "/vm", {"smiles": "CCO"})
        self.assertEqual(status, 200)
        self.assertTrue(body["unsupported"])
        self.assertEqual(body["quantity"]["status"], "missing")
        # 無法解析、空字串、空白、沒有重原子、多個分子、缺欄位、型別錯誤、太長
        bad_requests = ({"smiles": "xyz"}, {"smiles": ""}, {"smiles": "   "}, {"smiles": "[H+]"}, {"smiles": "*"}, {"smiles": "*CC*.*OC*"}, {}, {"smiles": 1}, {"smiles": "C" * 10001})
        for bad in bad_requests:
            with self.subTest(bad=str(bad)[:40]):
                status, body = self.request("POST", "/vm", bad)
                self.assertEqual(status, 400)
                self.assertFalse(body["ok"])

    def test_cte_ok_missing_notapplicable_invalid(self) -> None:
        """任務 M03：POST /cte。聚苯乙烯（α_l = 6.25e-4、α_g = 2.8125e-4）、Tg 缺基團（式 4.27 回 missing）、缺 VW、小分子、無效輸入回 400。"""
        status, body = self.request("POST", "/cte", {"smiles": "[*:1]CC([*:2])c1ccccc1"})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        quantities = body["quantities"]
        self.assertEqual(set(quantities), {"rubberyAlpha", "rubberyBeta", "glassyAlpha", "glassyBeta", "glassyFromTgAlpha", "glassyFromTgBeta", "glassyAlphaSimilar", "glassyBetaSimilar"})  # 任務 P8-51 多了相似結構修正的兩個量
        for q in quantities.values():
            # 任務 P8-10：多了預估誤差（書 Table 4.12 的平均相對誤差換成絕對值）
            self.assertEqual(set(q), {"value", "unit", "source", "status", "uncertainty"} - ({"uncertainty"} if q is quantities["glassyAlphaSimilar"] else set()))
            self.assertEqual((q["status"], q["unit"]), ("predicted", "K⁻¹"))
        self.assertAlmostEqual(quantities["rubberyAlpha"]["value"], 6.25e-4, places=12)
        self.assertAlmostEqual(quantities["glassyAlpha"]["value"], 2.8125e-4, places=12)
        self.assertAlmostEqual(quantities["rubberyBeta"]["value"], quantities["rubberyAlpha"]["value"] / 3, places=15)
        self.assertEqual(body["glassyFromTg"]["status"], "ok")
        self.assertIn("非實測", body["disclaimer"])
        # VW 可算、書的 Tg 缺基團（聚丙烯腈）：任務 P8-8（D74 補註）式 4.27 改用新方法補的 Tg，並標明
        status, body = self.request("POST", "/cte", {"smiles": "[*:1]CC([*:2])C#N"})
        self.assertEqual(status, 200)
        self.assertEqual(body["quantities"]["glassyAlpha"]["status"], "predicted")
        self.assertEqual(body["quantities"]["glassyFromTgAlpha"]["status"], "predicted")
        # 任務 P8-51：聚丙烯腈在公開資料集內，式 4.27 用的 Tg 改為公開資料法（順序 公開資料 ＞ 書 ＞ 新方法）
        self.assertEqual(body["glassyFromTg"]["tgMethod"], "publicTg")
        # 缺 VW
        status, body = self.request("POST", "/cte", {"smiles": "[*:1]C[Se]C[*:2]"})
        self.assertEqual(status, 200)
        # 任務 P8-11：Tg 以上（橡膠態）用式 4.17、4.24 與 3D 凡德瓦體積，書缺 VW 基團時也有值；玻璃態式 4.18 仍缺
        self.assertEqual(body["quantities"]["rubberyAlpha"]["status"], "predicted")
        self.assertAlmostEqual(body["quantities"]["rubberyAlpha"]["value"], 6.25e-4, places=12)
        self.assertEqual(body["quantities"]["glassyAlpha"]["status"], "missing")
        self.assertTrue(body["missing"])
        # 小分子：不適用（D56）
        status, body = self.request("POST", "/cte", {"smiles": "CCO"})
        self.assertEqual(status, 200)
        self.assertTrue(body["notApplicable"])
        self.assertEqual(body["quantities"]["glassyAlpha"]["status"], "missing")
        for bad in ({"smiles": "xyz"}, {"smiles": ""}, {"smiles": "   "}, {"smiles": "[H+]"}, {"smiles": "*"}, {}, {"smiles": 1}, {"smiles": "C" * 10001}):
            with self.subTest(bad=str(bad)[:40]):
                status, body = self.request("POST", "/cte", bad)
                self.assertEqual(status, 400)
                self.assertFalse(body["ok"])

    def test_vm_cte_require_token(self) -> None:
        for path in ("/vm", "/cte"):
            self.assertEqual(self.request("POST", path, {"smiles": "*CC*"}, headers={"Authorization": "Bearer wrong"})[0], 401)

    def test_polymer_endpoints(self) -> None:
        """任務 M04：聚合物基礎五個端點（value/unit/source/status；輸入無效回 400）。"""
        status, body = self.request("POST", "/polymer/repeat-unit", {"smiles": "*CC*"})
        self.assertEqual(status, 200)
        q = body["quantity"]
        self.assertEqual(set(q), {"value", "unit", "source", "status"})
        self.assertEqual((q["unit"], q["status"], body["formula"]), ("g/mol", "predicted", "C2H4"))
        self.assertAlmostEqual(q["value"], 2 * 12.011 + 4 * 1.008, places=2)
        for bad in ({"smiles": "CCO"}, {"smiles": "*CC"}, {"smiles": "[*:1]CC[*:3]"}, {"smiles": "[*+]CC*"}, {"smiles": ""}, {}, {"smiles": 1}):
            with self.subTest(bad=str(bad)):
                status, body = self.request("POST", "/polymer/repeat-unit", bad)
                self.assertEqual((status, body["ok"]), (400, False))
        status, body = self.request("POST", "/polymer/end-groups", {"endGroups": {"end1": {"smiles": "[*]CCCC"}, "end2": {"smiles": "[*][H]"}}})
        self.assertEqual(status, 200)
        self.assertAlmostEqual(body["quantity"]["value"], 58.124, places=3)
        self.assertEqual((body["filled"], body["note"]), ([True, True], ""))
        status, body = self.request("POST", "/polymer/end-groups", {"endGroups": {"end1": {"smiles": "CCO"}}})
        self.assertEqual((status, body["errors"]), (400, ["端基 1：端基需要恰好一個連接點（*），目前有 0 個。"]))
        status, body = self.request("POST", "/polymer/copolymer", {"smiles": "*CC*", "units": [{"smiles": "*CC*", "fraction": 50}, {"smiles": "*CC(*)C", "fraction": 50}]})
        self.assertEqual(status, 200)
        self.assertEqual(body["note"], "共聚物以平均組成計算，未考慮鏈間組成分布")
        self.assertAlmostEqual(sum(u["molFraction"] for u in body["units"]), 1.0, places=12)
        status, body = self.request("POST", "/polymer/copolymer", {"smiles": "*CC*", "units": [{"smiles": "*CC*", "fraction": 60}, {"smiles": "*CC(*)C", "fraction": 30}]})
        self.assertEqual((status, body["code"]), (400, "BAD_FRACTION"))
        status, body = self.request("POST", "/polymer/convert", {"polymer": {"mwInput": 6000, "pdiInput": 1.8}, "mUnit": 200})
        self.assertEqual(status, 200)
        self.assertAlmostEqual(body["quantities"]["mn"]["value"], 6000 / 1.8, places=9)
        self.assertAlmostEqual(body["quantities"]["dpW"]["value"], 30, places=9)
        for bad in ({"polymer": {"mwInput": 6000, "mnInput": 3000}, "mUnit": 200}, {"polymer": {"mwInput": 6000, "pdiInput": 0.5}, "mUnit": 200}, {"polymer": {"mwInput": 6000}}, {}):
            with self.subTest(bad=str(bad)):
                self.assertEqual(self.request("POST", "/polymer/convert", bad)[0], 400)
        status, body = self.request("POST", "/polymer/distribution", {"mw": 6000, "mn": 6000 / 1.8})
        self.assertEqual((status, body["lowMw"], len(body["species"])), (200, False, 2))
        status, body = self.request("POST", "/polymer/distribution", {"mw": 1000, "mn": 500, "mEnds": 340.41})
        self.assertEqual((status, body["lowMw"]), (200, True))
        for bad in ({"mw": 1000, "mn": 500, "mEnds": 600}, {"mw": -1, "mn": 5}, {"mw": "x", "mn": 5}):
            with self.subTest(bad=str(bad)):
                self.assertEqual(self.request("POST", "/polymer/distribution", bad)[0], 400)
        for path in ("/polymer/repeat-unit", "/polymer/end-groups", "/polymer/copolymer", "/polymer/convert", "/polymer/distribution"):
            self.assertEqual(self.request("POST", path, {"smiles": "*CC*"}, headers={"Authorization": "Bearer wrong"})[0], 401)

    def test_m05_endpoints(self) -> None:
        """任務 M05：其餘計算模組的端點（value/unit/source/status；輸入無效回 400；沒有權杖回 401）。"""
        PS = "*CC(*)c1ccccc1"
        status, body = self.request("POST", "/free-volume", {"smiles": PS})
        self.assertEqual((status, body["quantity"]["unit"], body["quantity"]["status"]), (200, "cm³/mol", "predicted"))
        # 任務 P8-9（D77）：Vω 表缺基團（–C≡N）時改用 3D 凡德瓦體積，不再缺值
        self.assertEqual(self.request("POST", "/free-volume", {"smiles": "*C#N"})[1]["quantity"]["status"], "predicted")
        status, body = self.request("POST", "/joback", {"smiles": "CCO"})
        # 任務 P8-10：乙醇在溶劑資料表有沸點文獻值，優先於 Joback（D72、D76）
        self.assertEqual((status, body["quantities"]["tb"]["unit"], body["quantities"]["tb"]["status"]), (200, "K", "literature"))
        self.assertEqual(self.request("POST", "/joback", {"smiles": "CCCCCCCO"})[1]["quantities"]["tb"]["status"], "predicted")
        self.assertTrue(self.request("POST", "/joback", {"smiles": PS})[1]["notApplicable"])
        status, body = self.request("POST", "/dielectric", {"smiles": PS})
        self.assertEqual((status, body["quantities"]["epsilon"]["status"], body["quantities"]["alpha"]["status"]), (200, "literature", "predicted"))  # 任務 P11-5：聚苯乙烯有公開文獻值
        status, body = self.request("POST", "/tpsa-logp", {"smiles": "*CC(*)c1ccccc1O"})
        self.assertEqual((status, body["capped"], body["quantities"]["tpsa"]["unit"]), (200, True, "Å²"))
        status, body = self.request(
            "POST", "/relative-tg", {"a": {"monomers": [{"name": "PMMA", "smiles": "*CC(*)(C)C(=O)OC"}]}, "b": {"monomers": [{"name": "X", "smiles": "*CC(*)(C)C(=O)OCC"}]}}
        )
        self.assertEqual((status, body["quantity"]["status"], body["confidence"]), (200, "predicted", "參考趨勢"))
        status, body = self.request("POST", "/tg/flory-fit", {"points": [{"mn": 1000, "tgK": 300}, {"mn": 2000, "tgK": 330}, {"mn": 4000, "tgK": 345}]})
        self.assertEqual((status, body["quantities"]["tgInf"]["status"]), (200, "fitted"))
        status, body = self.request(
            "POST",
            "/tg/mixing",
            {"components": [{"id": "p", "name": "P", "category": "Resin", "canonicalSmiles": "[*:1]Cc1cc([*:2])ccc1O"}], "wtPct": {"p": 100}, "mn": {"p": 1000}},
        )
        self.assertEqual((status, body["status"]), (200, "complete"))
        comps = [
            {"id": "E", "name": "E", "category": "Resin", "canonicalSmiles": "[*:1]CC([*:2])(C)C(=O)OCC1CO1", "polymer": {"dpInput": 21}},
            {"id": "P", "name": "P", "category": "Resin", "canonicalSmiles": "[*:1]Cc1cc([*:2])ccc1O", "polymer": {"mnInput": 6000}},
        ]
        status, analysis = self.request("POST", "/crosslink/analyze", {"components": comps})
        self.assertEqual((status, analysis["verdict"]), (200, "network"))
        solid = {"unit": "wt", "components": [{**c, "amount": a} for c, a in zip(comps, (20, 80))]}
        status, prep = self.request("POST", "/crosslink/prepare", {"result": analysis, "solid": solid, "wtPct": {"E": 20, "P": 80}})
        self.assertEqual((status, prep["ok"]), (200, True))
        status, body = self.request("POST", "/crosslink/layer1", {"setup": prep["setup"], "conversion": 1, "stoichiometric": True})
        self.assertEqual((status, body["result"]["gelled"], body["stoichiometric"]["result"]["limiting"]), (200, True, "equal"))
        status, body = self.request(
            "POST", "/crosslink/layer1/scan", {"setup": prep["setup"], "conversion": 1, "option": {"property": "crosslinkDensity", "direction": "max"}, "settings": {"min": 0.8, "max": 1.2, "points": 5}}
        )
        self.assertEqual((status, len(body["points"])), (200, 5))
        for path, bad in (
            ("/free-volume", {"smiles": ""}),
            ("/free-volume", {"smiles": "CCO.CC"}),
            ("/joback", {"smiles": "not a smiles"}),
            ("/dielectric", {"smiles": "not a smiles"}),
            ("/tpsa-logp", {"smiles": "*"}),
            ("/relative-tg", {"a": {"monomers": []}, "b": {"monomers": []}}),
            ("/tg/flory-fit", {"points": [{"mn": 1000, "tgK": 300}]}),
            ("/tg/mixing", {"components": [{"id": "p"}]}),
            ("/crosslink/analyze", {"components": [{"id": 1}]}),
            ("/crosslink/layer1", {"setup": prep["setup"], "conversion": 2}),
            ("/crosslink/layer1/scan", {"setup": prep["setup"], "conversion": 1, "option": {"property": "nope", "direction": "max"}}),
            ("/crosslink/prepare", {}),
        ):
            with self.subTest(path=path, bad=str(bad)):
                status, body = self.request("POST", path, bad)
                self.assertEqual((status, body["ok"]), (400, False))
        for path in ("/free-volume", "/relative-tg", "/joback", "/tg/mixing", "/tg/flory-fit", "/dielectric", "/tpsa-logp", "/crosslink/analyze", "/crosslink/prepare", "/crosslink/layer1", "/crosslink/layer1/scan"):
            self.assertEqual(self.request("POST", path, {"smiles": PS}, headers={"Authorization": "Bearer wrong"})[0], 401)

    def test_exits_when_stdin_closes(self) -> None:
        assert self.proc.stdin
        self.proc.stdin.close()
        self.assertEqual(self.proc.wait(timeout=10), 0)
        time.sleep(0.2)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", self.port), timeout=1).close()


if __name__ == "__main__":
    unittest.main()
