// 使用說明（任務 P9-1）：文字照任務卡附錄 A 原文，不增刪改寫（「目前算不出來的」第一條依任務 P10-1 改寫）；小標題用 h2、h3，步驟用編號清單，全部展開、不收合。
// 最下方「關於 MoleForm」：版本、建置時間、提交編號、RDKit 版本；「第三方授權」按了才載入 THIRD-PARTY-NOTICES.txt。
import { useEffect, useState } from 'react';
import { getChemStatus, type ChemStatus } from '../../worker/client';
import './help.css';

/** 第三方授權檔的網址（建置時放在網站根目錄；桌面版在 app-dist） */
export const NOTICES_URL = `${import.meta.env.BASE_URL}THIRD-PARTY-NOTICES.txt`;
export const NOTICES_MISSING_TEXT = '找不到授權檔';
export const ENGINE_LICENSE_LINE = '計算引擎的授權全文在安裝資料夾的 resources\\engine\\THIRD-PARTY-LICENSES-ENGINE.txt';

/** 載入授權檔文字；失敗（找不到、網路層錯誤、空檔）回傳 null */
export async function loadNotices(fetcher: (url: string) => Promise<{ ok: boolean; text: () => Promise<string> }> = (u) => fetch(u)): Promise<string | null> {
  try {
    const res = await fetcher(NOTICES_URL);
    if (!res.ok) return null;
    const text = await res.text();
    return text.trim() === '' || /^\s*<!doctype html/i.test(text) ? null : text;
  } catch {
    return null;
  }
}

function About() {
  const [chem, setChem] = useState<ChemStatus | null>(null);
  const [notices, setNotices] = useState<{ state: 'idle' | 'loading' | 'done'; text: string | null }>({ state: 'idle', text: null });
  useEffect(() => {
    let cancelled = false;
    getChemStatus().then((s) => {
      if (!cancelled) setChem(s);
    });
    return () => {
      cancelled = true;
    };
  }, []);
  const showNotices = async () => {
    setNotices({ state: 'loading', text: null });
    setNotices({ state: 'done', text: await loadNotices() });
  };
  return (
    <section className="card help-about" aria-labelledby="help-about-title">
      <h2 id="help-about-title">關於 MoleForm</h2>
      <dl>
        <dt>版本</dt>
        <dd>{__APP_VERSION__}</dd>
        <dt>建置時間</dt>
        <dd>{__BUILD_TIME__}</dd>
        <dt>提交編號</dt>
        <dd>{__GIT_COMMIT__}</dd>
        <dt>RDKit 版本</dt>
        <dd>{chem?.ready === true ? chem.version : chem === null ? '載入中…' : '—'}</dd>
      </dl>
      <p>{ENGINE_LICENSE_LINE}</p>
      <p>
        <button type="button" onClick={() => void showNotices()} disabled={notices.state === 'loading'}>
          第三方授權
        </button>
      </p>
      {notices.state === 'done' && (notices.text === null ? <p role="status">{NOTICES_MISSING_TEXT}</p> : <pre className="help-notices" tabIndex={0} aria-label="第三方授權全文">{notices.text}</pre>)}
    </section>
  );
}

export function HelpPage() {
  return (
    <>
      <section className="card help-page" aria-labelledby="help-title">
        <h2 id="help-title">使用說明</h2>

        <h3>這個程式做什麼</h3>
        <p>輸入化學結構和配方用量，MoleForm 會估算配方的物性和交聯結果，例如 Tg、黏度、溶解性、起始溫度、固化後密度。它是做實驗之前的參考工具，主要用來比較「哪一個比較高、哪一個比較低」，不能取代實測。</p>
        <p>所有計算都在這台電腦上完成，不會連上網路，也不會把資料傳出去。</p>

        <h3>五分鐘上手</h3>
        <ol>
          <li>到「配方」頁。兩區都沒有成分時，按「載入示範配方」。</li>
          <li>看一下內容：Solid（固體區）是環氧樹脂 DGEBA 60 g 和苯酚酚醛 40 g，Liquid（溶劑區）是 MEK 50 g，硬化條件是 150 °C、3600 秒。</li>
          <li>按左下角的「分析」，等「結果」頁顯示「分析完成」。</li>
          <li>看「配方物性」。溶液黏度約 13 mPa·s；交聯起始溫度約 175 ± 30 °C，所以 150 °C 會顯示「接近起始溫度，請確認」。</li>
          <li>點任何一個數字，可以看它怎麼算出來、誤差多大。</li>
          <li>回「配方」頁，把硬化溫度改成 220 °C 再分析一次，判定會變成會反應。</li>
        </ol>

        <h3>怎麼輸入自己的配方</h3>
        <ul>
          <li>
            <strong>結構</strong>：按「＋加入成分」，可以貼 SMILES、從資料庫選、用畫圖工具畫，或匯入 MOL、SDF 檔。
          </li>
          <li>
            <strong>聚合物</strong>：輸入重複單元，兩端各放一個 <code>*</code>。例如聚苯乙烯是 <code>*CC(*)c1ccccc1</code>。
          </li>
          <li>
            <strong>共聚物</strong>：在成分設定加入各個單元和比例。
          </li>
          <li>
            <strong>分子量</strong>：聚合物請填 Mw 或 Mn。沒填時，溶液黏度算不出來。
          </li>
          <li>
            <strong>固體區和溶劑區</strong>：會揮發的溶劑放 Liquid（溶劑區），其他放 Solid（固體區）。
          </li>
          <li>
            <strong>硬化溫度</strong>：沒填時，硬化後反應程度、凝膠時間和烤完 Tg 不會計算。
          </li>
        </ul>

        <h3>怎麼看結果</h3>
        <ul>
          <li>比較兩個配方時，差距比 ± 大才算有差別；差距比 ± 小，就當作差不多。</li>
          <li>結構相近的材料互相比較最可靠；結構差很多時，請把 ± 看得更寬。</li>
          <li>「缺值」是算不出來，點開可以看原因。「—」是這一項不適用。</li>
          <li>數字前面的色點表示來源：綠色是文獻值，藍綠色是估算值，灰色是換算值，橘色是預設值，紫色是你輸入的值。</li>
        </ul>
        <p>誤差比較大的幾項：</p>
        <ul>
          <li>交聯起始溫度：約 ± 30 °C</li>
          <li>固化後的分解溫度：約 ± 50 °C</li>
          <li>小分子環氧體系的完全固化 Tg：約 ± 15 °C，少數體系會差到 37 °C</li>
          <li>溶液黏度：大約在算出值的 1／2.5 到 2.5 倍之間</li>
          <li>溶解性：只能當參考，請先做小量試溶</li>
        </ul>

        <h3>塗佈預測怎麼看</h3>
        <ul>
          <li>在「配方」頁的「塗佈底材」勾選要比較的底材。結果頁的「塗佈預測」會把每種底材並排列出。</li>
          <li>
            <strong>溶液鋪展</strong>：「完全鋪展」代表溶液會自己攤開；「部分潤濕」代表會停在一個角度；「不潤濕」代表會縮成一滴。
          </li>
          <li>
            <strong>溶液接觸角</strong>：數字越小越容易鋪開，0° 就是完全鋪展。
          </li>
          <li>
            <strong>回縮與針孔</strong>：「穩定」代表孔不會自己變大；「介穩」代表有顆粒或針孔時，孔會變大；「不穩定」代表沒有缺陷也可能自己破。
          </li>
          <li>
            <strong>附著功</strong>：拿來比較不同底材，數字越大越不容易分離。水中附著功是泡水或顯影時的情況。兩個都不含化學鍵。
          </li>
          <li>底材勾很多時，表格可以左右捲動，項目名稱會固定在左邊。有填軟烤溫度時，表格上方會寫膜會不會流動。</li>
          <li>這些都是理論計算，不含流平劑、顆粒、氣泡、轉速、排風和濕度的影響。有實測的接觸角、折射率或表面張力時，可以填進去校正。</li>
        </ul>

        <h3>比較與優化</h3>
        <ul>
          <li>要比較不同硬化劑或不同比例，改完配方再按一次「分析」即可。想留下舊結果，可以先匯出。</li>
          <li>「優化」頁會列出可能的問題、建議溶劑，也可以找出最佳配比。</li>
        </ul>

        <h3>匯出和備份</h3>
        <ul>
          <li>在「結果」頁按「匯出 PDF」可以得到完整報告；按「匯出 CSV」可以用 Excel 開啟。</li>
          <li>「我的配方」和「資料庫」只存在這台電腦。請定期備份：配方在「我的配方」按「匯出全部 JSON（備份）」，成分在「資料庫」按「匯出 JSON（備份）」。換電腦時，再各自匯入。</li>
          <li>安裝新版之前請先備份。安裝新版不會刪除這些資料。</li>
        </ul>

        <h3>目前算不出來的</h3>
        <ul>
          <li>環氧加酸酐：凝膠點和完全固化 Tg 算不出來。</li>
          <li>環氧同時加兩類硬化劑，例如脂肪胺加芳香胺、胺加酚：凝膠點和完全固化 Tg 算不出來。</li>
          <li>聚氨酯、雙馬來醯亞胺、硫醇–烯：不提供完全固化 Tg。</li>
        </ul>

        <h3>遇到問題</h3>
        <p>回報時請附上版本號（在本頁最下方）和畫面截圖。如果內容涉及機密，請改用示範配方重現一次再截圖。</p>
      </section>
      <About />
    </>
  );
}
