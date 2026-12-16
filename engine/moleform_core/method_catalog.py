"""方法目錄（任務 P8-20）：引擎回傳每個結果時帶上所用方法的 id。

目錄只有一份：`src/data/method_catalog.json`（畫面的「計算方法」頁、結果頁說明、測試都讀它）。本模組只讀目錄的 `engine` 欄
（物性代號 p、引擎的 method 值 k、小分子 small／聚合物 polymer 的區分 size），把引擎自己的 method 值對應成目錄的 id；
對不上時拋出 KeyError，不回傳猜的 id。引擎的 method 值（book、newMethod、literature、bouteloup2019…）仍是引擎與介面之間的內部代號，
使用者看得到的名稱一律由目錄的 id 查出。
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from .tables import read_data_file

CATALOG_FILE = "method_catalog.json"


@lru_cache(maxsize=1)
def catalog() -> dict[str, Any]:
    return json.loads(read_data_file(CATALOG_FILE))


@lru_cache(maxsize=1)
def _engine_index() -> dict[tuple[str, str, str | None], str]:
    out: dict[tuple[str, str, str | None], str] = {}
    for m in catalog()["methods"]:
        for e in m.get("engine", []):
            key = (e["p"], e["k"], e.get("size"))
            if key in out and out[key] != m["id"]:
                raise ValueError(f"方法目錄的 engine 欄重複：{key} 同時對應 {out[key]} 與 {m['id']}")
            out[key] = m["id"]
    return out


def method_ids() -> set[str]:
    return {m["id"] for m in catalog()["methods"]}


def method_id(prop: str, key: str, size: str | None = None) -> str:
    """引擎的（物性代號、method 值、small／polymer）→ 目錄的 id。先找指定 size 的，再找不分 size 的。"""
    idx = _engine_index()
    for k in ((prop, key, size), (prop, key, None)):
        if k in idx:
            return idx[k]
    raise KeyError(f"方法目錄沒有 {prop}／{key}／{size}")


def size_of(smiles: str | None) -> str:
    """小分子（不含連接點 *）或聚合物。"""
    return "polymer" if smiles and "*" in smiles else "small"
