// 配方工作台右欄的「固化預測」卡片（任務 P7-3，PLAN 7.4、7.5、7.7；D11 第 2 層）。
// 計算由 Python 引擎完成（`/crosslink/cure`，經桌面橋接，沿用 I05 的做法）；這裡只送請求、顯示結果，不計算任何化學量。
// 第 1 層不支援的體系：顯示同一個「尚未支援」原因；缺值（Tg,0、式 6.14 的 x_crl 等）顯示原因，不填數字。
import { useMemo } from 'react';
import type { CrosslinkResult } from '../../core/crosslink/types';
import { computeFormulation } from '../../core/formulation/compute';
import type { Formulation } from '../../core/formulation/types';
import { confidenceLabel } from '../../core/result';
import { ResultList, type ResultItem } from '../results/ResultList';
import { useReportProgress } from '../results/progress';
import { UnifiedNote } from '../components/UnifiedNote';
import { computeCureViaEngine, cureBody, type CureData, type CureOutcome, type CureShrinkage, type CureTemperatureRanges } from '../engine/crosslinkEngine';
import { ResultBlock } from '../workbench/ResultBlock';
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
      {label}：缺值（{reason}）
    </p>
  );
}

interface Props {
  result: CrosslinkResult;
  formulation: Formulation | null;
  /** 硬化溫度（配方頁的分析設定；任務 P8-5） */
  tempText: string;
}

export function CureSection({ result, formulation, tempText }: Props) {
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
    <ResultBlock id="cure" title="固化預測">
      <p>
        依目前配方，估算未交聯 Tg、完全固化時的 Tg∞（範圍）、不同轉化率下的 Tg、完全固化最低溫度與指定硬化溫度下的最大轉化率，並檢查 Tg∞ 是否高於成分的 Td,1/2；另列各反應的文獻溫度範圍與估算固化收縮。
        <span className="confidence-tag confidence-trend">{confidenceLabel('trend')}</span>
      </p>
      <p className="crosslink-notes">硬化溫度：{tempBlank ? '未指定' : `${tempText.trim()} °C`}（在配方頁的分析設定修改；{CURE_TEMP_HINT}）</p>
      {!tempValid && (
        <div className="error" role="alert">
          <p>硬化溫度必須是高於 −273.15 °C 的數字（請在配方頁的分析設定修改後重新分析）。</p>
        </div>
      )}
      {formulation === null ? (
        <p className="structure-placeholder">配方裡還沒有成分。</p>
      ) : state === null || state.kind === 'working' ? (
        <p role="status">引擎計算中…</p>
      ) : state.kind === 'error' ? (
        <p className="structure-notice" role="status">
          固化預測無法計算：{state.message}
        </p>
      ) : !state.value.supported ? (
        <>
          <p className="structure-notice" role="status">
            固化預測無法計算：{state.value.reason}
          </p>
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
      <UnifiedNote />
    </ResultBlock>
  );
}

function TemperatureSection({ data }: { data: CureTemperatureRanges }) {
  return (
    <>
      <h3>{TEMP_SECTION_TITLE}</h3>
      <p className="crosslink-notes">{data.note}</p>
      {data.rows.length === 0 ? (
        <p className="structure-notice" role="status">配方中沒有命中的反應規則。</p>
      ) : (
        <ResultList
          label={TEMP_SECTION_TITLE}
          items={data.rows.map((r) => ({
            key: r.ruleId,
            label: r.label,
            value: r.text,
            status: `審核狀態：${r.reviewStatus}`,
            reason: r.conditions !== '' ? r.conditions : r.status === 'photo' ? `光觸發（${r.catalyst}），溫度不是觸發條件` : `${TEMP_NO_RANGE_TEXT}（規則表欄位空白）`,
            details: [`出處：${r.source}`, `完整 notes：${r.notes}`],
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
      <h3>
        {SHRINKAGE_SECTION_TITLE}
        <span className="confidence-tag confidence-trend">{confidenceLabel('trend')}</span>
      </h3>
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
      {data.status === 'missing' ? (
        <MissingLine label="固化收縮" reason={data.reason} />
      ) : (
        <>
          <ResultList
            label={SHRINKAGE_SECTION_TITLE}
            items={data.table.map((r) => ({
              key: String(r.conversion),
              label: `固化收縮（轉化率 ${round(r.conversion * 100, 4)}%）`,
              value: round(r.totalPct, 4),
              unit: '%',
              status: confidenceLabel('trend'),
              details: [
                SHRINKAGE_SIGN_TEXT,
                `其中：直接文獻值 ${r.directPct === 0 && direct.length === 0 ? '—' : `${round(r.directPct, 4)} %`}`,
                `其中：詮釋（沿用環氧開環值）${interpreted.length === 0 ? '—' : `${round(r.interpretedPct, 4)} %`}`,
              ],
            }))}
          />
          <p className="crosslink-notes">混合密度 ρ = {round(data.density.gPerCm3, 4)} g/cm³（{data.density.model}）。</p>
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
      <p className="crosslink-notes">{data.model}。{data.note}</p>
    </>
  );
}

function CureOutput({ data }: { data: CureData }) {
  const { tg0, mCrl, tgInf, postCure, td, notes } = data;
  const trend = confidenceLabel('trend');
  const sources = data.tg0.componentSources ?? [];
  const sourceNote = sources.length ? `各成分採用的 Tg：${sources.map((x) => `${x.name}＝${x.label}${x.status === 'ok' ? '' : '（缺值）'}`).join('、')}` : null;
  const items: ResultItem[] = [
    tg0.status === 'predicted'
      ? { key: 'tg0', label: '未交聯 Tg,0', value: round(tg0.tgC, 4), unit: '°C', status: trend, details: [`${round(tg0.tgK, 4)} K`, '模型：未交聯 Tg 估計：Fox 混合（既有的配方混合 Tg，不新增模型）', sourceNote, ...tg0.messages] }
      : { key: 'tg0', label: '未交聯 Tg,0', value: null, status: '缺值', reason: tg0.reason, details: [sourceNote] },
  ];
  if (tgInf.status === 'predicted') {
    items.push(
      { key: 'tginf-low', label: 'Tg∞（完全固化）下限', value: round(tgInf.low.tgC, 4), unit: '°C', status: trend, details: [`${round(tgInf.low.tgK, 4)} K`, `式 (6.13)，${tgInf.low.source}`] },
      { key: 'tginf-high', label: 'Tg∞（完全固化）上限', value: round(tgInf.high.tgC, 4), unit: '°C', status: trend, details: [`${round(tgInf.high.tgK, 4)} K`, `式 (6.13)，${tgInf.high.source}`] },
      { key: 'dtg', label: 'ΔTg = Tg∞ − Tg,0', value: `${round(tgInf.deltaLowK, 3)} 至 ${round(tgInf.deltaHighK, 3)}`, unit: 'K', status: trend, details: [notes.tgInf, notes.kUnit] },
    );
    if (mCrl.status === 'predicted') items.push({ key: 'mcrl', label: 'M_crl（網目分子量 Mc，限量官能基 100% 反應）', value: round(mCrl.value, 4), unit: 'g/mol', status: trend, details: [notes.mCrl] });
  } else {
    items.push({ key: 'tginf', label: 'Tg∞（完全固化）', value: null, status: '缺值', reason: tgInf.reason });
  }
  items.push({ key: 'eq614', label: '式 (6.14) 對照值（DiBenedetto）', value: null, status: '缺值', reason: data.eq614.reason });
  if (postCure.status === 'predicted') {
    for (const r of postCure.table) {
      items.push({
        key: `post-${r.conversion}`,
        label: `固化後 Tg（轉化率 ${round(r.conversion * 100, 4)}%）`,
        value: `${round(r.low.tgC, 4)} 至 ${round(r.high.tgC, 4)}`,
        unit: '°C',
        status: trend,
        details: [rangeText(r.low, r.high), '範圍為 Tg∞ 下限至上限', data.models.postCure, `${notes.lambda}（λ = ${round(postCure.lambda.low, 3)}／${round(postCure.lambda.high, 3)}）`],
      });
    }
    items.push({
      key: 'full-cure',
      label: '完全固化最低溫度',
      value: `${round(postCure.minFullCureTemp.low.tgC, 4)} 至 ${round(postCure.minFullCureTemp.high.tgC, 4)}`,
      unit: '°C',
      status: trend,
      details: [`T ≥ Tg∞（Tg∞ 下限至上限）；${notes.fullCure}`],
    });
    items.push(
      postCure.maxConversion === null
        ? { key: 'max-conv', label: '指定硬化溫度下的最大轉化率', value: null, status: '缺值', reason: CURE_TEMP_REQUIRED_TEXT }
        : {
            key: 'max-conv',
            label: `指定硬化溫度下的最大轉化率（${round(postCure.maxConversion.cureTempC, 4)} °C）`,
            value: `${round(postCure.maxConversion.high * 100, 4)} 至 ${round(postCure.maxConversion.low * 100, 4)}`,
            unit: '%',
            status: trend,
            details: ['範圍為 Tg∞ 上限至下限', notes.maxConversion],
          },
    );
  } else {
    items.push({ key: 'post', label: '固化後 Tg、完全固化最低溫度、最大轉化率', value: null, status: '缺值', reason: postCure.reason });
  }
  for (const c of td.components) {
    items.push(
      c.status === 'ok' && c.tdC !== null && c.tdK !== null
        ? { key: `td-${c.name}`, label: `Td,1/2：${c.name}`, value: round(c.tdC, 4), unit: '°C', status: trend, details: [`${round(c.tdK, 4)} K`, td.model] }
        : { key: `td-${c.name}`, label: `Td,1/2：${c.name}`, value: null, status: '未比較', reason: c.reason ?? undefined },
    );
  }
  for (const c of td.excluded) items.push({ key: `tdx-${c.name}`, label: `Td,1/2：${c.name}`, value: null, status: '未比較', reason: c.reason });
  return (
    <>
      {td.warning.status === 'triggered' && (
        <div className="error" role="alert">
          <p>
            ⚠ {td.warning.text}（Tg∞ 上限高於「{td.lowest?.name}」的 Td,1/2 {td.lowest ? `${round(td.lowest.tdC, 4)} °C` : ''}）。
          </p>
        </div>
      )}
      <ResultList label="固化預測" items={items} />
      {td.warning.status === 'clear' && <p className="crosslink-notes">{td.warning.text}。</p>}
      {td.warning.status === 'cannot-judge' && <p className="structure-notice" role="status">{td.warning.text}</p>}
      <p className="crosslink-notes">{td.model}。{notes.td}</p>
    </>
  );
}
