// 成分詳細彈窗「位點活性」表的固定文字（任務 P7-5，PLAN 7.3、7.3a；D38、D66）。獨立成檔，讓測試不必載入 React 元件。
// 這裡只放文字；所有數值與排序由 Python 引擎（`/crosslink/site-activity`）算出，介面不計算任何化學量。

export const SITE_SECTION_TITLE = '反應位點活性（Fukui 指數、pKa 與位阻）';

/** 兩個排序分開顯示，不合成單一分數 */
export const SITE_TWO_RANKINGS_NOTE = '電子效應與空間位阻是兩個分開的排序，不合成單一分數；各自只在同一成分、同一官能基類別的位點之間比較（參考趨勢）。';

export const SITE_ELECTRONIC_NOTE =
  '電子效應：Fukui 指數（xtb GFN2-xTB 的凝聚指數）。位點是親電（例如環氧碳、酸酐羰基碳、丙烯酸酯的 β 碳）就用 f(+)，是親核（例如酚氧、胺氮）就用 f(−)；角色由反應規則表的反應式導出。指數愈大排名愈前，排名 1 ＝ 最容易反應。對稱等價的位點同名次；同類位點有缺值時不排序。這是電子結構的趨勢，不是定量的反應速率。';

export const SITE_PKA_NOTE =
  'pKa 是另一列參考值，不參與電子效應排序：Hammett／Taft（Perrin 1981，± 0.18）優先，算不出的位點用 pkasolver（圖神經網路，± 0.45）；± 是該方法在 Perrin 書中實驗 pKa 上的平均絕對誤差；對稱等價的位點共用同一個值。水溶液 25 °C 值。';

export const SITE_STERIC_NOTE =
  '空間位阻：3D 構型的反應原子相對可及表面積（0 ＝ 完全被遮蔽、1 ＝ 完全暴露），排名 1 ＝ 最暴露。這是幾何描述量，不是文獻公式；參數固定、可重現（MMFF94、固定種子與構型數）。';

export const SITE_POLYMER_NOTE = '聚合物以重複單元片段計算（連接點換成甲基，端基不計）。';

export const SITE_NEEDS_RESULT_TEXT = '反應判定完成後顯示（需要桌面版的計算程式）。';
export const SITE_NO_SITES_TEXT = '這個成分沒有參與反應的位點。';
export const SITE_NOT_RANKED_TEXT = '不排序';
export const SITE_NO_PKA_TEXT = '不是可解離基團，沒有 pKa';

/** 位點的 pKa 估算旁的「式子與 σ 明細」收合標題 */
export const SITE_DETAIL_SUMMARY = '方法與明細';
