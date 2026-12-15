// 引擎狀態的輪詢（任務 P8-15）：桌面版第一次啟動要先把計算環境解壓到本機（數十秒到幾分鐘），畫面要看得到進度，
// 所以橋接的 status() 立刻回傳目前狀態，畫面自己輪詢到 ready 或 unavailable 為止；unavailable 時可 retry() 重新開始。
import { useCallback, useEffect, useState } from 'react';
import { getBridge, type EngineStatus } from './engineClient';

const POLL_PREPARING_MS = 400;
const POLL_STARTING_MS = 800;
const POLL_UNAVAILABLE_MS = 1500; // 失敗後也慢慢輪詢：別的元件按了「重試」，這裡要跟著更新

export function sameStatus(a: EngineStatus | null, b: EngineStatus): boolean {
  return a !== null && JSON.stringify(a) === JSON.stringify(b);
}

export function useBridgeStatus(): { bridge: ReturnType<typeof getBridge>; status: EngineStatus | null; retry: () => void } {
  const bridge = getBridge();
  const [status, setStatus] = useState<EngineStatus | null>(null);
  const [epoch, setEpoch] = useState(0);
  useEffect(() => {
    if (!bridge) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      let s: EngineStatus;
      try {
        s = await bridge.status();
      } catch (e) {
        s = { state: 'unavailable', error: e instanceof Error ? e.message : '讀不到計算程式的狀態' };
      }
      if (cancelled) return;
      setStatus((prev) => (sameStatus(prev, s) ? prev : s));
      if (s.state === 'ready') return;
      timer = setTimeout(() => void tick(), s.state === 'preparing' ? POLL_PREPARING_MS : s.state === 'unavailable' ? POLL_UNAVAILABLE_MS : POLL_STARTING_MS);
    };
    void tick();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [bridge, epoch]);
  const retry = useCallback(() => {
    if (!bridge?.retry) return;
    void bridge.retry().then((s) => {
      setStatus(s);
      setEpoch((e) => e + 1);
    });
  }, [bridge]);
  return { bridge, status, retry };
}
