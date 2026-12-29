// 結果的一格（任務 P8-5 起；任務 P8-16 起只是資料：排版由 ResultsLayout 負責，不再有逐列的「來源與說明」）。
import type { ReactNode } from 'react';

export interface ResultItem {
  key: string;
  label: string;
  /** 數字依 digits 格式化；文字原樣顯示；null＝缺值（顯示「—」） */
  value: number | string | null;
  unit?: string;
  /** 狀態：詞表的詞，或引擎／舊卡片的字樣（顯示時一律換成詞表的七個詞，見 vocabulary.ts） */
  status?: string;
  /** 範圍（例如「2.99～3.01」）；數值後面括號顯示 */
  range?: string;
  /** 任務 P8-36：誤差是倍數的結果（溶液黏度）：「約 a – b」的範圍文字（已取兩位有效數字，不含單位）；格子與說明在主值後面顯示「約 a – b 單位」 */
  approx?: string;
  /** 任務 P8-41：誤差倍數 F（顯示用的文字，例如「2.52」）；省略＝2.5（固體部分的檢驗值） */
  approxFactor?: string;
  /** 任務 P8-36：這一類最顯眼的物性（配方物性表的列加粗） */
  headline?: boolean;
  /** 缺值或需要提醒時的原因（只在缺值時顯示在名稱下一行） */
  reason?: string;
  /** 來源、模型、說明（可展開）；空字串與 null 略過 */
  details?: (string | null | undefined | false)[];
  /** 方法目錄的 id（src/data/method_catalog.json）；方法名稱、± 來源、算式、限制都從目錄取，不在結果列重寫 */
  methodId?: string;
  /** 「±預估誤差」的數字（不含單位）；省略時由說明的「預估誤差 ±X」推得 */
  pm?: string;
  /** 需要使用者另外填數字才算的選用項目（沒填時不顯示） */
  optional?: boolean;
  /** 任務 P8-16：成分明細表格的列名（物性名稱，不含成分名）與欄（成分 id） */
  row?: string;
  colId?: string;
  /** 任務 P8-42 D：這個值只是上限（格子寫「約 X 單位以下」，不顯示 ±） */
  belowOnly?: boolean;
  /** 任務 P8-40：配方物性的列在數字下方加一行小字（例如溶解性下方的「樹脂 δD／δP／δH …；溶劑 …」） */
  subText?: string;
  /** 任務 P9-1：點開說明時直接顯示的重點（有的話，其餘說明收進「計算過程」） */
  brief?: string[];
  /** 任務 P9-1：這個數值的 ± 依據（例如「依 10 個公開環氧網路檢驗」）；有 pm 又有它時，預估誤差寫成「± 15 °C（依據）」 */
  pmBasis?: string;
  /** 任務 P8-16：點開說明時一併顯示的圖（例如固化曲線） */
  chart?: ReactNode;
  /** 任務 P8-31：給優化頁建議規則讀的結構化數值（不顯示；規則不從顯示用的文字猜數字） */
  meta?: Record<string, number | string | boolean | null>;
}

export const present = <T,>(items: (T | null | undefined)[]): T[] => items.filter((x): x is T => x !== null && x !== undefined);
