// 優化頁 C「目標反推」的一個掃描點（任務 P8-31）：用「改過的配方」的快照，重跑結果頁同一批計算（AnalysisResults，同一個函式、同一組引擎請求），
// 等它們都算完，把發布出來的列交給呼叫端。不畫任何東西；不另寫任何物性公式。
import { useEffect, useMemo, useRef, useState } from 'react';
import type { AnalysisSnapshot } from './analysis';
import { AnalysisResults, type ProbeParts } from './ResultsPage';
import { ProgressProvider, useProgressStore } from './progress';
import { ResultsRegistry, ResultsTap, type PublishedResults } from './ResultsLayout';

/** 全部項目都算完之後，再等這麼久沒有新的列才算完成（最後一批列發布到登記處要一個畫面） */
const SETTLE_MS = 500;
/** 預期的列還沒出現時，最多再等這麼久（超過就照現有的列判定，沒有的列記缺值） */
const WAIT_EXPECTED_MS = 15000;

interface Props {
  snapshot: AnalysisSnapshot;
  parts: ProbeParts;
  /** 掃描點一定要有的列（例如完全固化 Tg）；還沒有就多等一會兒 */
  expected?: (pub: PublishedResults) => boolean;
  onDone: (pub: PublishedResults) => void;
}

export function PointProbe({ snapshot, parts, expected, onDone }: Props) {
  const { progress, total, done } = useProgressStore();
  const [pub, setPub] = useState<PublishedResults | null>(null);
  const finished = useRef(false);
  const doneRef = useRef(onDone);
  doneRef.current = onDone;
  const scanSettings = useMemo(
    () => ({ scanOptionIndex: snapshot.settings.scanOptionIndex, scanMinText: snapshot.settings.scanMinText, scanMaxText: snapshot.settings.scanMaxText, scanPointsText: snapshot.settings.scanPointsText }),
    [snapshot],
  );
  const complete = total > 0 && done >= total;
  useEffect(() => {
    if (!complete || pub === null || finished.current) return;
    const have = expected ? expected(pub) : true;
    const timer = setTimeout(() => {
      if (finished.current) return;
      finished.current = true;
      doneRef.current(pub);
    }, have ? SETTLE_MS : WAIT_EXPECTED_MS);
    return () => clearTimeout(timer);
  }, [complete, pub, expected]);
  return (
    <ProgressProvider value={progress}>
      <ResultsRegistry key={snapshot.runId}>
        <ResultsTap onChange={setPub} />
        <AnalysisResults snapshot={snapshot} scanSlot={null} scanSettings={scanSettings} probe={parts} />
      </ResultsRegistry>
    </ProgressProvider>
  );
}
