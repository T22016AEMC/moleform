"""任務 P8-14：下載並安裝引擎需要、但不在 PyPI 的兩個東西（版本與雜湊值固定在 engine/native-lock.json）。

1. pkasolver（MIT）：從 GitHub 固定 commit 的原始碼壓縮檔取出 `pkasolver/` 套件資料夾（含 50 個預訓練模型與內附的 Dimorphite-DL），
   放進指定的 site-packages；逐檔核對 SHA-256（不依賴 GitHub 壓縮檔本身的雜湊值是否穩定）。測試資料不收。
2. xtb（LGPL-3.0；grimme-lab 官方 6.8.0 正式版）：下載對應平臺的官方執行檔壓縮檔（核對 SHA-256），只取 `bin/xtb(.exe)` 與授權文字。

用法（路徑都是資料夾）：
  python engine/scripts/fetch_native.py --platform win|linux --site-packages <site-packages> --xtb-dir <放 xtb 的資料夾（內有 bin/、share/licenses/）> --cache <下載快取>
  python engine/scripts/fetch_native.py --write-lock          # 只有更新固定版本時用：重新計算 pkasolver 檔案的 SHA-256 寫回 native-lock.json
下載來的檔案一律視為不可信：只用 zipfile／tarfile 解開指定的成員，不執行其中任何程式碼；成員路徑不得含 `..`。
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
LOCK = ENGINE / "native-lock.json"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        return dest
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url, timeout=300) as r, open(tmp, "wb") as f:  # noqa: S310
        shutil.copyfileobj(r, f)
    os.replace(tmp, dest)
    return dest


def safe_rel(name: str) -> str:
    p = Path(name)
    if p.is_absolute() or ".." in p.parts:
        raise SystemExit(f"壓縮檔成員路徑不安全：{name}")
    return p.as_posix()


def pkasolver_members(zf: zipfile.ZipFile, prefix: str) -> dict[str, zipfile.ZipInfo]:
    out: dict[str, zipfile.ZipInfo] = {}
    for info in zf.infolist():
        if info.is_dir():
            continue
        rel = safe_rel(info.filename)
        if not rel.startswith(prefix):
            continue
        rel = rel[len(prefix) :]
        if not rel.startswith("pkasolver/") or "/tests/" in rel or "__pycache__" in rel or rel.endswith(".pyc"):
            continue
        out[rel] = info
    return out


def fetch_pkasolver(lock: dict, site: Path, cache: Path, write_lock: bool) -> None:
    spec = lock["pkasolver"]
    z = download(spec["url"], cache / f"pkasolver-{spec['commit'][:7]}.zip")
    with zipfile.ZipFile(z) as zf:
        top = zf.namelist()[0].split("/")[0]
        members = pkasolver_members(zf, top + "/")
        license_info = zf.getinfo(f"{top}/LICENSE.md")
        hashes = {rel: sha256_bytes(zf.read(i)) for rel, i in sorted(members.items())}
        hashes["LICENSE.md"] = sha256_bytes(zf.read(license_info))
        if write_lock:
            spec["files"] = hashes
            LOCK.write_text(json.dumps(lock, ensure_ascii=True, indent=1) + "\n", encoding="ascii")
            print(f"wrote {len(hashes)} file hashes to {LOCK}")
            return
        want = spec["files"]
        if set(want) != set(hashes) or any(want[k] != hashes[k] for k in want):
            bad = sorted(k for k in set(want) | set(hashes) if want.get(k) != hashes.get(k))
            raise SystemExit(f"pkasolver 檔案與 native-lock.json 不符：{bad[:5]} …")
        dest = site / "pkasolver"
        if dest.exists():
            shutil.rmtree(dest)
        for rel, info in members.items():
            target = site / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(info))
        (dest / "LICENSE.md").write_bytes(zf.read(license_info))
        (dest / "_version.py").write_text(f"__version__ = '0.0.0+{spec['commit'][:7]}'\n", encoding="ascii")
    print(f"pkasolver {spec['commit'][:7]} -> {dest} ({len(members)} files)")


def fetch_xtb(lock: dict, platform: str, xtb_dir: Path, cache: Path) -> None:
    spec = lock["xtb"][platform]
    archive = download(spec["url"], cache / Path(spec["url"]).name)
    got = hashlib.sha256(archive.read_bytes()).hexdigest()
    if got != spec["sha256"]:
        raise SystemExit(f"xtb 壓縮檔 SHA-256 不符：{got}")
    if xtb_dir.exists():
        shutil.rmtree(xtb_dir)
    (xtb_dir / "bin").mkdir(parents=True)
    exe = "xtb.exe" if platform == "win" else "xtb"
    keep_exe = f"stage/bin/{exe}"
    n_lic = 0
    if platform == "win":
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                rel = safe_rel(info.filename)
                if info.is_dir():
                    continue
                if rel == keep_exe:
                    (xtb_dir / "bin" / exe).write_bytes(zf.read(info))
                elif rel.startswith("stage/share/licenses/"):
                    t = xtb_dir / rel[len("stage/") :]
                    t.parent.mkdir(parents=True, exist_ok=True)
                    t.write_bytes(zf.read(info))
                    n_lic += 1
    else:
        with tarfile.open(archive, "r:xz") as tf:
            for m in tf.getmembers():
                if not m.isfile():
                    continue
                rel = safe_rel(m.name)
                data = tf.extractfile(m)
                assert data is not None
                if rel == keep_exe:
                    (xtb_dir / "bin" / exe).write_bytes(data.read())
                    (xtb_dir / "bin" / exe).chmod(0o755)
                elif rel.startswith("stage/share/licenses/"):
                    t = xtb_dir / rel[len("stage/") :]
                    t.parent.mkdir(parents=True, exist_ok=True)
                    t.write_bytes(data.read())
                    n_lic += 1
    if not (xtb_dir / "bin" / exe).is_file():
        raise SystemExit("壓縮檔裡沒有 xtb 執行檔")
    (xtb_dir / "VERSION.txt").write_text(f"xtb {lock['xtb']['version']} ({platform}) from {spec['url']}\nsha256 {spec['sha256']}\n", encoding="ascii")
    print(f"xtb {lock['xtb']['version']} -> {xtb_dir} ({n_lic} license files)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", choices=["win", "linux"])
    ap.add_argument("--site-packages", type=Path)
    ap.add_argument("--xtb-dir", type=Path)
    ap.add_argument("--cache", type=Path, default=ENGINE / ".native-cache")
    ap.add_argument("--write-lock", action="store_true")
    ap.add_argument("--only", choices=["pkasolver", "xtb"])
    a = ap.parse_args()
    lock = json.loads(LOCK.read_text(encoding="ascii"))
    if a.write_lock:
        fetch_pkasolver(lock, Path("."), a.cache, True)
        return
    platform = a.platform or ("win" if sys.platform == "win32" else "linux")
    if a.only != "xtb":
        if not a.site_packages:
            raise SystemExit("--site-packages 必填")
        fetch_pkasolver(lock, a.site_packages, a.cache, False)
    if a.only != "pkasolver":
        if not a.xtb_dir:
            raise SystemExit("--xtb-dir 必填")
        fetch_xtb(lock, platform, a.xtb_dir, a.cache)


if __name__ == "__main__":
    main()
    _ = io  # keep import for readers who extend the script
