"""由公開資料集產生 tg_public_model.npz（任務 P8-51）。用法：python build_tg_public.py <tg_public_lamalab.csv> <輸出.npz>
輸入欄位：psmiles、tg_k。需要約 1.5 GB 記憶體、1–2 分鐘。只在更新資料時執行，不在程式啟動時執行。"""

import csv
import math
import sys

import numpy as np
import scipy.linalg as sl
import scipy.sparse as sp
from scipy.spatial.distance import cdist

from moleform_core.tg_public import LAMBDA, WEIGHT, features


def main(src: str, out: str) -> None:
    rows = [(r["psmiles"], float(r["tg_k"])) for r in csv.DictReader(open(src, encoding="utf-8-sig"))]
    data = [(y, *f) for s, y in rows if (f := features(s)) is not None]
    vocab: dict[int, int] = {}
    for _, fp, _q in data:
        for k in fp:
            vocab.setdefault(k, len(vocab))
    ri, ci, vv = [], [], []
    for i, (_, fp, _q) in enumerate(data):
        n = math.sqrt(sum(fp.values()))
        for k, x in fp.items():
            ri.append(i)
            ci.append(vocab[k])
            vv.append(math.sqrt(x) / n)
    x = sp.csr_matrix((np.array(vv, "f4"), (ri, ci)), shape=(len(data), len(vocab)))
    q = np.array([d[2] for d in data])
    y = np.array([d[0] for d in data])
    sd = q.std(0)
    k = np.asarray((x @ x.T).toarray(), "f4") ** 2 * np.float32(WEIGHT)
    k += (1 - WEIGHT) * np.exp(-cdist(q / sd, q / sd, "sqeuclidean").astype("f4") / 7)
    b0 = y.mean()
    k[np.diag_indices(len(y))] += LAMBDA
    alpha = sl.solve(k, (y - b0).astype("f4"), assume_a="pos", overwrite_a=True)
    np.savez_compressed(out, data=x.data, indices=x.indices, indptr=x.indptr, Q=q.astype("f4"), sd=sd, alpha=alpha.astype("f4"), b0=b0,
                        vocab=np.array(list(vocab), dtype="u4"))
    print(len(y), "筆；特徵", len(vocab))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
