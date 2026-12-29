// 圖的整齊刻度（任務 P8-53 起；P9-1 移到這裡，掃描曲線與固化曲線共用）。純函式。
/** 任務 P8-53：整齊刻度。間距取 1、2、2.5、5 × 10ⁿ 中不小於 (上限−下限)/(count−1) 且最接近的；刻度是間距的整數倍並落在範圍內 */
export function niceTicks(lo: number, hi: number, count = 5): number[] {
  if (!(hi > lo)) return [lo];
  const raw = (hi - lo) / (count - 1);
  const base = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * base).find((s) => s >= raw * (1 - 1e-9)) as number;
  const first = Math.ceil(lo / step - 1e-9);
  const last = Math.floor(hi / step + 1e-9);
  const out: number[] = [];
  for (let i = first; i <= last; i += 1) out.push(Number((i * step).toPrecision(12)));
  return out.length > 0 ? out : [lo];
}
