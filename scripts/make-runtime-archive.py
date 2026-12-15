"""任務 P8-15：把內嵌 Python（含 Lib/site-packages）壓成單一封存檔 python.zip（標準 ZIP，deflate）。
用法：python scripts/make-runtime-archive.py <python 資料夾> <輸出 zip> <輸出 manifest.json 的其餘欄位 JSON 路徑>
同樣內容產生同樣的封存檔（檔名排序、固定時間戳記），所以封存檔的 SHA-256 能當「內容有沒有改」的依據。
封存檔內的路徑以 python/ 開頭（解壓後是 <解壓資料夾>/python/python.exe）。"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import zipfile

FIXED_TIME = (2026, 1, 1, 0, 0, 0)


def main() -> int:
    src, out, info = sys.argv[1], sys.argv[2], sys.argv[3]
    names: list[tuple[str, str]] = []
    for base, dirs, files in os.walk(src):
        dirs.sort()
        for f in sorted(files):
            full = os.path.join(base, f)
            rel = os.path.relpath(full, src).replace(os.sep, "/")
            names.append(("python/" + rel, full))
    names.sort()
    total = 0
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=False) as z:
        for arc, full in names:
            zi = zipfile.ZipInfo(arc, FIXED_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            with open(full, "rb") as fh:
                data = fh.read()
            total += len(data)
            z.writestr(zi, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    h = hashlib.sha256()
    with open(out, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 22), b""):
            h.update(chunk)
    with open(info, "w", encoding="utf-8") as f:
        json.dump({"sha256": h.hexdigest(), "bytes": os.path.getsize(out), "files": len(names), "uncompressedBytes": total}, f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
