// 反應區的「固化」段（任務 P7-3，PLAN 7.4、7.5、7.7；任務 P8-6 取消「固化預測」區塊，併入反應區、名稱依詞表）。
// 計算由 Python 引擎完成（`/crosslink/cure`，經桌面橋接，沿用 I05 的做法）；這裡只送請求、顯示結果，不計算任何化學量。
// 第 1 層不支援的體系：顯示同一個「尚未支援」原因；缺值（Tg,0、式 6.14 的 x_crl 等）顯示原因，不填數字。
import { useMemo } from 'react';
import type { CrosslinkResult } from '../../core/crosslink/types';
import { computeFormulation } from '../../core/formulation/compute';
import type { Formulation } from '../../core/formulation/types';
import { ResultList, type ResultItem } from '../results/ResultList';
import { useReportProgress } from '../results/progress';
import { usePublishSummary } from '../results/summary';
import { roundToUncertainty } from '../results/vocabulary';
import { computeCureViaEngine, cureBody, type CureData, type CureOutcome, type CureShrinkage, type CureTemperatureRanges } from '../engine/crosslinkEngine';
import { plainText, unsupportedKind } from '../results/vocabulary';
import {
  CURE_TEMP_HINT,
  CURE_TEMP_REQUIRED_TEXT,
  SHRINKAGE_EXCLUDED_TEXT,
  SHRINKAGE_KIND_DIRECT,
  SHRINKAGE_SECTION_TITLE,
  SHRINKAGE_SIGN_TEXT,
  TEMP_NO_RANGE_TEXT,
  TEMP_SECTION_TITLE,
} from './cureText';
import { parseNumber, round, useEngineCall } from './Layer1Cards';

const tgText = (p: { tgK: number; tgC: number }) => `${round(p.tgC, 4)} °C（${round(p.tgK, 4)} K）`;
const rangeText = (a: { tgK: number; tgC: number }, b: { tgK: number; tgC: number }) => `${tgText(a)} 至 ${tgText(b)}`;

function MissingLine({ label, reason }: { label: string; reason: string }) {
  return (
    <p className="structure-notice" role="status">
      {label}：缺值（{plainText(reason)}）
    </p>
  );
}

interface Props {
  result: CrosslinkResult;
  formulation: Formulation | null;
  /** 硬化溫度（配方頁的分析設定；任務 P8-5） */
  tempText: string;
}

export function CureSegmentBody({ result, formulation, tempText }: Props) {
  const temp = parseNumber(tempText);
  const tempBlank = tempText.trim() === '';
  const tempValid = tempBlank || (Number.isFinite(temp) && temp > -273.15 && temp <= 2000);

  const body = useMemo(() => {
    if (!formulation || !tempValid) return null;
    const mw: Record<string, number | undefined> = {};
    const unitWeights: Record<string, number | undefined> = {};
    for (const c of result.components) {
      mw[c.id] = c.molarMass ?? undefined;
      if (c.distribution) unitWeights[c.id] = c.distribution.mUnit;
    }
    return cureBody(result, formulation, computeFormulation(formulation, mw, { unitWeights }), mw, tempBlank ? null : temp);
  }, [result, formulation, tempValid, tempBlank, temp]);
  const key = useMemo(() => (body === null ? null : JSON.stringify(body)), [body]);
  const state = useEngineCall<CureOutcome>(key, () => computeCureViaEngine(body as Record<string, unknown>));
  useReportProgress('cure', state !== null && state.kind === 'working');

  return (
    <>
      <p className="crosslink-notes">硬化溫度：{tempBlank ? '未指定' : `${tempText.trim()} °C`}（在配方頁的分析設定修改；{CURE_TEMP_HINT}）</p>
      {!tempValid && (
        <div className="error" role="alert">
          <p>硬化溫度必須是高於 −273.15 °C 的數字（請在配方頁的分析設定修改後重新分析）。</p>
        </div>
      )}
      {formulation === null ? (
        <p className="structure-placeholder">配方裡還沒有成分。</p>
      ) : state === null || state.kind === 'working' ? (
        <p role="status">計算中…</p>
      ) : state.kind === 'error' ? (
        <p className="structure-notice" role="status">
          無法計算：{state.message}
        </p>
      ) : !state.value.supported ? (
        <>
          <ResultList
            label="固化後 Tg"
            items={[
              {
                key: 'cure-unsupported',
                label: '固化後 Tg',
                value: null,
                status: unsupportedKind(state.value.reason) === 'data' ? 'missing' : '不適用',
                reason: unsupportedKind(state.value.reason) === 'system' ? `不適用：此反應體系不計算固化前後的 Tg（${state.value.reason}）` : unsupportedKind(state.value.reason) === 'none' ? '不適用：配方中沒有會發生的反應' : state.value.reason,
                details: [`原因：${state.value.reason}`],
              },
            ]}
          />
          {/* 反應溫度範圍只是顯示規則表的文獻值（不是計算），第 1 層不支援的體系也列出；固化收縮需要第 1 層的鍵莫耳數，不硬算 */}
          {state.value.temperatureRanges !== null && <TemperatureSection data={state.value.temperatureRanges} />}
        </>
      ) : (
        <>
          <CureOutput data={state.value} />
          <TemperatureSection data={state.value.temperatureRanges} />
          <ShrinkageSection data={state.value.shrinkage} />
        </>
      )}
    </>
  );
}

function TemperatureSection({ data }: { data: CureTemperatureRanges }) {
  return (
    <>
      <h4>{TEMP_SECTION_TITLE}</h4>
      <p className="crosslink-notes">{plainText(data.note)}</p>
      {data.rows.length === 0 ? (
        <p className="structure-notice" role="status">配方中沒有命中的反應規則。</p>
      ) : (
        <ResultList
          label={TEMP_SECTION_TITLE}
          items={data.rows.map((r) => ({
            key: r.ruleId,
            label: `文獻反應溫度— ${r.label}`,
            value: r.text,
            status: '文獻值',
            reason: r.conditions !== '' ? r.conditions : r.status === 'photo' ? `光觸發（${r.catalyst}），溫度不是觸發條件` : `${TEMP_NO_RANGE_TEXT}（反應規則表沒有這一項）`,
            details: [`出處：${r.source}`, `審核狀態：${r.reviewStatus}`, `完整說明：${r.notes}`],
          }))}
        />
      )}
    </>
  );
}

function ShrinkageSection({ data }: { data: CureShrinkage }) {
  const direct = data.reactions.filter((r) => r.kind === 'direct');
  const interpreted = data.reactions.filter((r) => r.kind === 'interpreted');
  return (
    <>
      <h4>{SHRINKAGE_SECTION_TITLE}</h4>
      <details className="result-more">
      <summary>各反應的體積變化與出處</summary>
      <ul className="crosslink-notes">
        {direct.map((r) => (
          <li key={r.ruleId}>
            {r.name}：{SHRINKAGE_KIND_DIRECT} ΔV = {round(r.deltaV ?? 0, 4)} cm³/mol。出處：{r.source}
          </li>
        ))}
        {interpreted.map((r) => (
          <li key={r.ruleId}>
            {r.name}：<strong>{r.interpretation}</strong> ΔV = {round(r.deltaV ?? 0, 4)} cm³/mol。{r.note}出處（{r.borrowedFrom}）：{r.source}
          </li>
        ))}
        {data.excluded.map((r) => (
          <li key={`x-${r.ruleId}`}>
            {r.name}：{SHRINKAGE_EXCLUDED_TEXT}（{r.reason}）
          </li>
        ))}
      </ul>
      </details>
      {data.status === 'missing' ? (
        <MissingLine label="固化收縮" reason={data.reason} />
      ) : (
        <>
          <ResultList
            label={SHRINKAGE_SECTION_TITLE}
            items={data.table.map((r) => ({
              key: String(r.conversion),
              label: `固化體積收縮（轉化率 ${round(r.conversion * 100, 4)}%）`,
              value: round(r.totalPct, 4),
              unit: '%',
              status: '估算值',
              details: [
                SHRINKAGE_SIGN_TEXT,
                `其中：直接文獻值 ${r.directPct === 0 && direct.length === 0 ? '—' : `${round(r.directPct, 4)} %`}`,
                `其中：詮釋（沿用環氧開環值）${interpreted.length === 0 ? '—' : `${round(r.interpretedPct, 4)} %`}`,
              ],
            }))}
          />
          <p className="crosslink-notes">收縮換算用的配方密度 = {round(data.density.gPerCm3, 4)} g/cm³。</p>
          {(data.density.components ?? []).filter((c) => c.densitySource === 'user').map((c) => (
            <p className="crosslink-notes" key={c.name}>
              {c.name} 的密度 {c.density} g/cm³：{c.densitySourceLabel ?? '使用者輸入'}
              {c.userDensitySource ? `；來源：${c.userDensitySource}` : '；未填來源'}
            </p>
          ))}
          {(data.density.components ?? []).filter((c) => c.densitySource === 'userK' || c.densitySource === 'tableK' || c.densitySource === 'class').map((c) => (
            <p className="crosslink-notes" key={`k-${c.name}`}>
              {c.name} 的密度 {c.density === null ? '—' : round(c.density, 4)} g/cm³：{c.densitySourceLabel ?? c.densitySource}
              {c.detail ? `；${c.detail}` : ''}
            </p>
          ))}
        </>
      )}
      <p className="crosslink-notes">{plainText(data.note)}</p>
    </>
  );
}

/** 任務 P8-10：Tg,0 與 Tg∞ 的預估誤差（由成分 Tg 傳遞）；沒有時寫原因 */
/** 範圍「低～高」，有 ± 時兩端都只到 ± 所能支撐的位數；withPm＝把「 ± X」接在後面（摘要卡用） */
function rangeWithPm(lo: number, hi: number, pm: number | undefined, withPm = true): string {
  const a = pm ? roundToUncertainty(lo, pm) : null;
  const b = pm ? roundToUncertainty(hi, pm) : null;
  if (!a || !b) return `${round(lo, 4)}～${round(hi, 4)}`;
  return `${a.value}～${b.value}${withPm ? ` ± ${a.pm}` : ''}`;
}

const pmOf = (x: { uncertainty?: { value: number } }) => (x.uncertainty ? { pm: String(Number(x.uncertainty.value.toPrecision(3))) } : {});
const uncText = (x: { uncertainty?: { value: number; basis?: string }; uncertaintyReason?: string }) =>
  x.uncertainty ? `預估誤差 ±${Number(x.uncertainty.value.toPrecision(3))} K（${x.uncertainty.basis ?? '由成分誤差傳遞'}）` : x.uncertaintyReason ?? null;

function CureOutput({ data }: { data: CureData }) {
  const { tg0, mCrl, tgInf, postCure, td, notes } = data;
  // 任務 P8-10：位數不超過 ± 所能支撐（± 由成分 Tg 傳遞）
  const infText = tgInf.status === 'predicted' ? rangeWithPm(tgInf.low.tgC, tgInf.high.tgC, tgInf.uncertainty?.value) : null;
  usePublishSummary('tgInf', infText ? { value: `${infText} °C`, sub: '完全固化後（書式 6.13）' } : null);
  const est = '估算值';
  const sources = data.tg0.componentSources ?? [];
  const sourceNote = sources.length ? `各成分採用的 Tg：${sources.map((x) => `${x.name}＝${x.label}${x.status === 'ok' ? '' : '（缺值）'}`).join('、')}` : null;
  const items: ResultItem[] = [
    tg0.status === 'predicted'
      ? { key: 'tg0', label: '固化前 Tg', value: round(tg0.tgC, 4), unit: '°C', status: est, ...pmOf(tg0), details: [`${round(tg0.tgK, 4)} K`, '方法：未交聯的配方以 Fox 混合各成分 Tg（與熱性質的配方 Tg 同一模型）', uncText(tg0), sourceNote, ...tg0.messages] }
      : { key: 'tg0', label: '固化前 Tg', value: null, status: '缺值', reason: tg0.reason, details: [sourceNote] },
  ];
  if (tgInf.status === 'predicted') {
    items.push({
      key: 'tginf',
      label: '完全固化後 Tg',
      value: rangeWithPm(tgInf.low.tgC, tgInf.high.tgC, tgInf.uncertainty?.value, false),
      unit: '°C',
      status: est,
      ...pmOf(tgInf),
      details: [
        uncText(tgInf),
        `下限 ${round(tgInf.low.tgC, 4)} °C（${round(tgInf.low.tgK, 4)} K）；${tgInf.low.source}`,
        `上限 ${round(tgInf.high.tgC, 4)} °C（${round(tgInf.high.tgK, 4)} K）；${tgInf.high.source}`,
        `書式 (6.13)；ΔTg = Tg∞ − Tg,0 = ${round(tgInf.deltaLowK, 3)} 至 ${round(tgInf.deltaHighK, 3)} K`,
        notes.tgInf,
        notes.kUnit,
        mCrl.status === 'predicted' ? `完全反應時的交聯點間分子量 M_crl = ${round(mCrl.value, 4)} g/mol（${notes.mCrl}）` : null,
        `DiBenedetto 對照值（書式 6.14）：缺值（${data.eq614.reason}）`,
      ],
    });
  } else {
    items.push({ key: 'tginf', label: '完全固化後 Tg', value: null, status: '缺值', reason: tgInf.reason, details: [`DiBenedetto 對照值（書式 6.14）：缺值（${data.eq614.reason}）`] });
  }
  if (postCure.status === 'predicted') {
    for (const r of postCure.table) {
      items.push({
        key: `post-${r.conversion}`,
        label: `固化後 Tg（轉化率 ${round(r.conversion * 100, 4)}%）`,
        value: `${round(r.low.tgC, 4)}～${round(r.high.tgC, 4)}`,
        unit: '°C',
        status: est,
        details: [rangeText(r.low, r.high), '範圍為完全固化後 Tg 的下限至上限', data.models.postCure, `${notes.lambda}（λ = ${round(postCure.lambda.low, 3)}／${round(postCure.lambda.high, 3)}）`],
      });
    }
    items.push({
      key: 'full-cure',
      label: '完全固化所需最低溫度',
      value: `${round(postCure.minFullCureTemp.low.tgC, 4)}～${round(postCure.minFullCureTemp.high.tgC, 4)}`,
      unit: '°C',
      status: est,
      details: [`T ≥ 完全固化後 Tg（下限至上限）；${notes.fullCure}`],
    });
    items.push(
      postCure.maxConversion === null
        ? { key: 'max-conv', label: '在硬化溫度可達到的最大轉化率', value: null, status: '缺值', reason: `${CURE_TEMP_REQUIRED_TEXT}（在配方頁的分析設定填寫硬化溫度）` }
        : {
            key: 'max-conv',
            label: `在 ${round(postCure.maxConversion.cureTempC, 4)} °C 可達到的最大轉化率`,
            value: `${round(postCure.maxConversion.high * 100, 4)}～${round(postCure.maxConversion.low * 100, 4)}`,
            unit: '%',
            status: est,
            details: ['範圍對應完全固化後 Tg 的上限至下限', notes.maxConversion],
          },
    );
  } else {
    items.push({ key: 'post', label: '固化後 Tg', value: null, status: '缺值', reason: postCure.reason });
  }
  const tdRows = [
    ...td.components.map((c) => `${c.name}：${c.status === 'ok' && c.tdC !== null && c.tdK !== null ? `${round(c.tdC, 4)} °C（${round(c.tdK, 4)} K${c.uncertainty ? `，±${round(c.uncertainty.value, 3)} K` : ''}；${c.method === 'newMethod' ? '新方法' : '書的基團加成'}）` : `未比較（${c.reason ?? '—'}）`}`),
    ...td.excluded.map((c) => `${c.name}：未比較（${c.reason}）`),
  ];
  items.push({
    key: 'tginf-td',
    label: '完全固化 Tg 與分解溫度比較',
    value: td.warning.status === 'triggered' ? '完全固化 Tg 高於分解溫度' : td.warning.status === 'near' ? '接近分解溫度' : td.warning.status === 'clear' ? '低於分解溫度' : null,
    status: td.warning.status === 'cannot-judge' ? '缺值' : est,
    ...(td.warning.status === 'cannot-judge' ? { reason: td.warning.text } : {}),
    details: [td.warning.text, ...tdRows, td.model, notes.td],
  });
  return (
    <>
      {td.warning.status === 'triggered' && (
        <div className="error" role="alert">
          <p>
            ⚠ 風險：完全固化後 Tg 的上限高於「{td.lowest?.name}」的分解溫度 {td.lowest ? `${round(td.lowest.tdC, 4)} °C` : ''}，要完全固化可能先分解。
          </p>
        </div>
      )}
      <ResultList label="固化" items={items} />
    </>
  );
}
