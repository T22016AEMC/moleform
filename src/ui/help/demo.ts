// 示範配方（任務 P9-1）：配方①（公開代表結構）——DGEBA 60 g、苯酚酚醛（Mn 700）40 g、MEK 50 g，硬化溫度 150 °C、硬化時間 3600 秒。
// 「載入示範配方」走配方頁既有的 loadFormulation，id 為 null（不寫進「我的配方」）。純資料，Node 即可測試。
import type { Formulation } from '../../core/formulation/types';
import { defaultAnalysisSettings, settingsForSave } from '../results/analysis';

export const DEMO_NAME = '示範：環氧酚醛';
export const DEMO_CURE_TEMP_TEXT = '150';
export const DEMO_CURE_TIME_SEC_TEXT = '3600';

export function demoFormulation(): Formulation {
  return {
    schemaVersion: 1,
    name: DEMO_NAME,
    solid: {
      unit: 'g',
      components: [
        { id: 'demo-dgeba', name: 'DGEBA', canonicalSmiles: 'CC(C)(c1ccc(OCC2CO2)cc1)c1ccc(OCC2CO2)cc1', category: 'Resin', amount: 60 },
        { id: 'demo-novolac', name: '苯酚酚醛（Mn 700）', canonicalSmiles: '[*:1]c1cc(C[*:2])ccc1O', category: 'Crosslinker', amount: 40, polymer: { mnInput: 700 } },
      ],
    },
    liquid: { unit: 'g', components: [{ id: 'demo-mek', name: 'MEK', canonicalSmiles: 'CCC(C)=O', category: 'Solvent', amount: 50 }] },
  };
}

/** 配方頁最上方「第一次使用？」那一行：只有固體區與溶劑區都沒有成分時才出現（有任何成分就不顯示，不會蓋掉使用者的內容） */
export const showFirstRunHint = (solidCount: number, liquidCount: number): boolean => solidCount === 0 && liquidCount === 0;

/** 示範配方附的分析設定（硬化溫度、硬化時間；其他用預設值） */
export function demoSettings(): Record<string, unknown> {
  return settingsForSave({ ...defaultAnalysisSettings(), cureTempText: DEMO_CURE_TEMP_TEXT, cureTimeSecText: DEMO_CURE_TIME_SEC_TEXT });
}
