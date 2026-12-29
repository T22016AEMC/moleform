// 「分析」按鈕旁的狀態文字與紅字判斷（任務 P9-2）：純函式，不碰畫面。
// 兩區都沒有成分時不當成錯誤（空白的配方頁不顯示紅字），只寫「請先加入成分」；其餘情況照舊。
import type { AnalysisStatus } from '../results/analysis';

export interface AnalyzeBarInput {
  /** 引擎還沒準備好的原因（null＝可以分析）；優先顯示 */
  engineBlock: string | null;
  /** 欄位檢查的第一個問題與總數（labelOf 把欄位代號換成畫面上的欄位名稱） */
  fieldErrors: readonly { where: string; label: string; message: string }[];
  componentCount: number;
  /** 配方計算結果是否已出來（false＝還在讀取成分的結構資料） */
  outcomeReady: boolean;
  status: AnalysisStatus;
}

export interface AnalyzeBarState {
  text: string;
  /** 用紅字顯示 */
  isError: boolean;
  disabled: boolean;
}

export function analyzeBarState(i: AnalyzeBarInput): AnalyzeBarState {
  const disabled = i.componentCount === 0 || !i.outcomeReady || i.fieldErrors.length > 0 || i.engineBlock !== null;
  if (i.engineBlock !== null) return { text: `「分析」已停用：${i.engineBlock}`, isError: true, disabled };
  if (i.fieldErrors.length > 0) {
    const first = i.fieldErrors[0];
    const more = i.fieldErrors.length > 1 ? `（另有 ${i.fieldErrors.length - 1} 欄有問題）` : '';
    return { text: `「分析」已停用：${first.where}的「${first.label}」——${first.message}${more}`, isError: true, disabled };
  }
  if (i.componentCount === 0) return { text: '請先加入成分', isError: false, disabled };
  if (!i.outcomeReady) return { text: '正在讀取成分的結構資料…', isError: false, disabled };
  if (i.status === 'never') return { text: '按「分析」一次計算全部結果，結果顯示在結果頁', isError: false, disabled };
  if (i.status === 'stale') return { text: '設定在上次分析之後改過：結果頁已標「已過期」，請重新分析', isError: false, disabled };
  return { text: '結果頁的內容就是目前的設定', isError: false, disabled };
}
