// 「看算法」連結（任務 P8-20）：結果頁的說明按下去 → App 切到「計算方法」頁並展開、捲到那一項。
import { createContext, useContext } from 'react';

export const MethodNavContext = createContext<(methodId: string) => void>(() => undefined);

/** 回傳「開啟某個方法」的函式；沒有外層提供者時什麼都不做 */
export const useOpenMethod = (): ((methodId: string) => void) => useContext(MethodNavContext);

/** 計算方法頁收到的要求：id 只用來定位，n 每次加一，讓同一項重複點也會重新展開與捲動 */
export interface MethodFocus {
  id: string;
  n: number;
}
