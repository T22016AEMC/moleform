// 配方頁分析設定的「塗佈底材」（任務 P11-1）：勾選要比較的底材、膜的條件、選填的實測值（預設收合）。只收輸入，不計算。
import { emptySubstrateInputs, setSubstrateInput, substrateOf, SUBSTRATE_GROUPS, toggleSubstrate, type CoatingSettings, type SubstrateInputs } from './coatingSettings';
import { FIELD_RULES, type FieldKey } from './fieldRules';
import { FieldNote } from './FieldNote';

interface Props {
  coating: CoatingSettings;
  onChange: (next: CoatingSettings) => void;
  /** 某個欄位的錯誤（where 是底材名稱；共用欄位為「分析設定」） */
  error: (k: FieldKey, where?: string) => string | null;
}

export function CoatingSection({ coating: c, onChange, error }: Props) {
  const selected = c.substrates.map((id) => substrateOf(id)).filter((s) => s !== undefined);
  const filled = [c.filmNText, c.solutionGammaText, ...c.substrates.flatMap((id) => Object.values(c.inputs[id] ?? emptySubstrateInputs))].some((x) => x.trim() !== '');
  const field = (id: string, k: FieldKey, value: string, onValue: (v: string) => void, opt: { label?: string; placeholder?: string; where?: string; brief?: boolean } = {}) => {
    const err = error(k, opt.where);
    return (
      <div className="process-field" key={id}>
        <label htmlFor={id}>{opt.label ?? FIELD_RULES[k].label}</label>
        <div className="amount-input">
          <input id={id} type="text" inputMode="decimal" value={value} placeholder={opt.placeholder} aria-invalid={err !== null} onChange={(e) => onValue(e.target.value)} />
          <span className="amount-unit">{FIELD_RULES[k].unit}</span>
        </div>
        {opt.brief ? (
          err && (
            <p className="form-error field-error" role="alert">
              {err}
            </p>
          )
        ) : (
          <FieldNote k={k} error={err} />
        )}
      </div>
    );
  };
  const box = (id: string, label: string) => (
    <label className="check">
      <input type="checkbox" checked={c.substrates.includes(id)} onChange={(e) => onChange(toggleSubstrate(c, id, e.target.checked))} />
      {label}
    </label>
  );
  return (
    <div className="settings-group process-card coating-settings" role="group" aria-label="塗佈底材">
      <h3>塗佈底材</h3>
      <p className="field-range">勾選要並排比較的底材。標「需填接觸角」的沒有公開數據，在下方填水與二碘甲烷接觸角就能算。</p>
      <div className="coating-groups">
        {SUBSTRATE_GROUPS.map((g) => (
          <fieldset key={g.group}>
            <legend>{g.group}</legend>
            <ul>
              {g.items.map((s) => (
                <li key={s.id}>
                  {box(s.id, `${s.name}${s.noData ? '（需填接觸角）' : ''}`)}
                  {s.withHmds && box(s.withHmds.id, `＋HMDS${s.withHmds.noData ? '（需填接觸角）' : ''}`)}
                </li>
              ))}
            </ul>
          </fieldset>
        ))}
      </div>
      <div className="process-grid">
        {field('coating-film-nm', 'coatFilmNm', c.filmNmText, (v) => onChange({ ...c, filmNmText: v }), { placeholder: '100' })}
        {field('coating-bake', 'coatBake', c.bakeText, (v) => onChange({ ...c, bakeText: v }))}
      </div>
      <details className="dsc-calibration">
        <summary>用實測值校正塗佈預測（選填）{filled ? '：已填' : ''}</summary>
        <div className="process-grid">
          {field('coating-film-n', 'coatFilmN', c.filmNText, (v) => onChange({ ...c, filmNText: v }))}
          {field('coating-gamma', 'coatGamma', c.solutionGammaText, (v) => onChange({ ...c, solutionGammaText: v }))}
        </div>
        {selected.map((s) => {
          const f = c.inputs[s.id] ?? emptySubstrateInputs;
          const set = (patch: Partial<SubstrateInputs>) => onChange(setSubstrateInput(c, s.id, patch));
          const opt = { where: s.name, brief: true };
          return (
            <fieldset key={s.id} className="coating-substrate">
              <legend>{s.name}</legend>
              <div className="process-grid">
                {field(`coating-${s.id}-water`, 'coatWater', f.water, (v) => set({ water: v }), opt)}
                {field(`coating-${s.id}-diiodo`, 'coatDiiodo', f.diiodo, (v) => set({ diiodo: v }), opt)}
                {field(`coating-${s.id}-solution`, 'coatSolution', f.solution, (v) => set({ solution: v }), opt)}
                {!s.metal && field(`coating-${s.id}-n`, 'coatSubN', f.n, (v) => set({ n: v }), opt)}
                {s.layerLabel && field(`coating-${s.id}-layer`, 'coatLayer', f.layer, (v) => set({ layer: v }), { ...opt, label: s.layerLabel, placeholder: s.layerNm })}
              </div>
            </fieldset>
          );
        })}
        <small className="field-range">底材接觸角：填了就用實測值算這種底材的表面能，水與二碘甲烷要一起填。配方接觸角：填了就直接顯示實測值；換配方或換表面處理後要重新量。</small>
      </details>
    </div>
  );
}
