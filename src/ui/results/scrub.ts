// 結果頁的說明不放程式內部字眼（任務 P8-51 第五節）：任務編號、決定編號、檔名、「參考趨勢」「待審」。
// 這些字眼出現在說明裡的句子（以「；」分句，括號內的子句另外處理）整句刪掉；括號裡只有這些字眼時整組括號一起刪。
// 方法的限制與出處只寫在計算方法頁（method_catalog.json）。純函式，Node 可測。
const BANNED = /(任務\s*P\d|\bD\d{2}\b|參考趨勢|待審|待使用者審|[\w-]+\.csv)/;

/** 以「；」分句；括號（全形、半形）內的「；」不分 */
function splitTop(text: string): string[] {
  const out: string[] = [];
  let depth = 0;
  let cur = '';
  for (const ch of text) {
    if (ch === '（' || ch === '(') depth++;
    if (ch === '）' || ch === ')') depth = Math.max(0, depth - 1);
    if (ch === '；' && depth === 0) {
      out.push(cur);
      cur = '';
    } else cur += ch;
  }
  out.push(cur);
  return out;
}

/** 括號內含禁字的子句（以「；」「、」「，」分）刪掉，括號內沒有東西了就整組刪 */
function cleanParens(seg: string): string {
  return seg.replace(/[（(]([^（）()]*)[）)]/g, (m, inner: string) => {
    if (!BANNED.test(inner)) return m;
    const keep = inner.split(/[；，、]/).filter((p) => p.trim() !== '' && !BANNED.test(p));
    return keep.length === 0 ? '' : `（${keep.join('；')}）`;
  });
}

/** 任務 P11-4：出處文字裡的任務編號（例如「P7-2（D67）單位鍵體積變化」）與反應規則代號，只拿掉代號，句子保留 */
function stripIds(text: string): string {
  return text
    .replace(/(?<![A-Za-z0-9])P(?:[6-9]|1\d)-\d{1,2}(?![A-Za-z0-9-])\s*/g, '')
    .replace(/\s*[a-z]+(?:\.[a-z]+)*\+[a-z]+(?:\.[a-z]+)*\s*/g, '同類反應');
}

/** 一行說明；整行都是禁字內容時回傳 null */
export function scrubText(text: string): string | null {
  const parts = splitTop(text)
    .map((seg) => (BANNED.test(seg) ? cleanParens(seg) : seg))
    .filter((seg) => seg.trim() !== '' && !BANNED.test(seg));
  const out = stripIds(parts.join('；')).trim();
  return out === '' ? null : out;
}

export const hasBanned = (text: string): boolean => BANNED.test(text);
