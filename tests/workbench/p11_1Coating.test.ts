// 注意：本檔一律使用雙引號（與其他測試相同）。
// 任務 P11-1：塗佈預測的設定、請求、結果整理。只檢查程式邏輯（D17）；只用公開代表結構 PMMA＋PGMEA（D75）。
import { describe, expect, it } from "vitest";
import type { Formulation } from "../../src/core/formulation/types";
import { substrateItems, coatingBundle, coatingTitle, COATING_ROWS, type CoatingReply } from "../../src/ui/engine/CoatingBlock";
import { coatingRequest } from "../../src/ui/engine/viscositySurfaceRequests";
import { cellText, explainItem } from "../../src/ui/results/explain";
import { analysisInputKey, defaultAnalysisSettings, settingsForSave, settingsFromSaved } from "../../src/ui/results/analysis";
import { DETAIL_GROUPS, detailTables } from "../../src/ui/results/layout";
import { hasBanned } from "../../src/ui/results/scrub";
import { settingsFieldErrors } from "../../src/ui/workbench/AnalysisSettingsPanel";
import { coatingFromSaved, defaultCoating, setSubstrateInput, SUBSTRATES, SUBSTRATE_GROUPS, toggleSubstrate } from "../../src/ui/workbench/coatingSettings";
import { catalogItems } from "../../src/ui/results/propertyCatalog";
import type { PropertyRow } from "../../src/ui/engine/propertyRows";

const PMMA = "*CC(*)(C)C(=O)OC";
const formulation: Formulation = {
  schemaVersion: 1,
  name: "測試",
  solid: { unit: "g", components: [{ id: "r", name: "PMMA", canonicalSmiles: PMMA, category: "Resin", amount: 10 }] },
  liquid: { unit: "g", components: [{ id: "s", name: "PGMEA", canonicalSmiles: "COCC(C)OC(C)=O", category: "Solvent", amount: 90 }] },
};

// 引擎對 PMMA 10 g＋PGMEA 90 g 的實際回覆（數字取 5 位有效數字）
const REPLY = {
  "ok": true,
  "status": "ok",
  "filmNm": 100.0,
  "film": {
    "gamma": 41.1,
    "gammaD": 29.6,
    "gammaP": 11.5,
    "n": 1.4859,
    "eps": 3.1383,
    "density": 1.18
  },
  "filmReason": null,
  "solution": {
    "gamma": 28.606,
    "gammaD": 26.629,
    "gammaP": 1.9769
  },
  "solutionGammaUser": false,
  "skipped": [],
  "bake": {
    "bakeC": 90.0,
    "filmTgC": 105.0,
    "flows": false
  },
  "components": [
    {
      "name": "PMMA",
      "solvent": false,
      "inFilm": true,
      "gamma": 41.1,
      "polarFraction": 0.27981,
      "splitBasis": "書的分量"
    },
    {
      "name": "PGMEA",
      "solvent": true,
      "inFilm": false,
      "gamma": 27.631,
      "polarFraction": 0.040572,
      "splitBasis": "由 HSP 換算（δD 15.6、δP 5.6、δH 9.8）"
    }
  ],
  "substrates": [
    {
      "id": "si",
      "name": "矽晶圓（原生氧化層）",
      "group": "矽與氧化矽",
      "hmds": false,
      "metal": false,
      "note": "表面是原生氧化層，光學常數用 SiO2，下面是矽",
      "surface": {
        "basis": "angles",
        "source": "使用者（清洗後水接觸角小於 10°）；二碘甲烷 41.8° 借用清洗後熱氧化層：Univ. of North Texas 學位論文 metadc12161（水與二碘甲烷接觸角）",
        "gamma": 75.998,
        "gammaD": 38.693,
        "gammaP": 37.305,
        "waterDeg": 5.0,
        "diiodoDeg": 41.8
      },
      "spreading": {
        "state": "full",
        "theta": 0.0,
        "cosTheta": 1.8446
      },
      "adhesion": {
        "dry": 109.11,
        "inWater": 10.147,
        "gammaInterface": 7.9881
      },
      "stability": {
        "state": "stable",
        "hamakerTop": 3.187e-21,
        "hamakerLayers": [
          3.187e-21,
          -1.6479e-19
        ],
        "curvature": 244850000.0,
        "spreadingCoefficient": 26.91,
        "vdwDecides": false,
        "layerNm": 1.7,
        "n": 1.46,
        "eps": 3.9
      }
    },
    {
      "id": "si+hmds",
      "name": "矽晶圓（原生氧化層）＋HMDS",
      "group": "矽與氧化矽",
      "hmds": true,
      "metal": false,
      "note": "",
      "surface": {
        "basis": "angles",
        "source": "借用熱氧化 SiO2＋HMDS（表面同為 SiO2）：Univ. of North Texas 學位論文 metadc12161（水與二碘甲烷接觸角）",
        "gamma": 29.019,
        "gammaD": 24.065,
        "gammaP": 4.954,
        "waterDeg": 86.22,
        "diiodoDeg": 67.88
      },
      "spreading": {
        "state": "partial",
        "theta": 20.0,
        "cosTheta": 0.93969,
        "measured": true,
        "theoryTheta": 8.6297,
        "ratio": 0.97537
      },
      "adhesion": {
        "dry": 68.475,
        "inWater": 37.235,
        "gammaInterface": 1.6444
      },
      "stability": {
        "state": "metastable",
        "hamakerTop": 3.187e-21,
        "hamakerLayers": [
          3.187e-21,
          -1.6479e-19
        ],
        "curvature": 244850000.0,
        "spreadingCoefficient": -13.725,
        "vdwDecides": false,
        "layerNm": 1.7,
        "n": 1.46,
        "eps": 3.9
      }
    },
    {
      "id": "cu_air",
      "name": "Cu（放在空氣中）",
      "group": "金屬與導電層",
      "hmds": false,
      "metal": true,
      "note": "銅線的實測分量是 25.1／0.6 mN/m（doi:10.1007/s42452-019-1828-y），與估算值差很多",
      "surface": {
        "basis": "water",
        "source": "US 10923342（只有水接觸角）",
        "gamma": 42.803,
        "gammaD": 36.8,
        "gammaP": 6.003,
        "waterDeg": 75.0,
        "diiodoDeg": null
      },
      "spreading": {
        "state": "full",
        "theta": 0.0,
        "cosTheta": 1.4295
      },
      "adhesion": {
        "dry": 82.626,
        "inWater": 37.344,
        "gammaInterface": 1.2771
      },
      "stability": null
    },
    {
      "id": "gaas",
      "name": "GaAs",
      "group": "其他介電層",
      "hmds": false,
      "metal": false,
      "note": "",
      "surface": {
        "basis": "none",
        "source": "",
        "reason": "沒有公開的表面能；填水與二碘甲烷接觸角就能算",
        "waterDeg": null,
        "diiodoDeg": null
      },
      "spreading": {
        "reason": "沒有公開的表面能；填水與二碘甲烷接觸角就能算"
      },
      "stability": {
        "reason": "沒有公開的表面能；填水與二碘甲烷接觸角就能算"
      },
      "adhesion": {
        "reason": "沒有公開的表面能；填水與二碘甲烷接觸角就能算"
      }
    },
    {
      "id": "sio",
      "name": "SiO（蒸鍍一氧化矽）",
      "group": "矽與氧化矽",
      "hmds": false,
      "metal": false,
      "note": "假設未經驗證",
      "surface": {
        "basis": "angles",
        "source": "查不到量測值；假設表面氧化成 SiO2，借用熱氧化 SiO2 出廠值：Univ. of North Texas 學位論文 metadc12161（水與二碘甲烷接觸角）",
        "gamma": 55.912,
        "gammaD": 34.174,
        "gammaP": 21.738,
        "waterDeg": 48.35,
        "diiodoDeg": 50.18
      },
      "spreading": {
        "state": "full",
        "theta": 0.0,
        "cosTheta": 1.5674
      },
      "adhesion": {
        "dry": 95.231,
        "inWater": 20.41,
        "gammaInterface": 1.7803
      },
      "stability": {
        "state": "stable",
        "hamakerTop": -5.6237e-20,
        "hamakerLayers": [
          -5.6237e-20,
          -1.6479e-19
        ],
        "curvature": 100310000.0,
        "spreadingCoefficient": 13.031,
        "vdwDecides": true,
        "layerNm": 100.0,
        "n": 1.965,
        "eps": 3.8612
      }
    }
  ]
} as unknown as CoatingReply;

describe("底材清單", () => {
  it("只有會加 HMDS 的底材有 ＋HMDS；金屬、去氧化層的矽、有機底層沒有（TiN 清洗後例外）", () => {
    const withHmds = SUBSTRATES.filter((s) => s.withHmds).map((s) => s.id);
    expect(withHmds).toEqual(["si", "sio2", "teos", "siox", "sio", "sin", "sin_pecvd", "al2o3", "tin"]);
    expect(SUBSTRATES.filter((s) => s.metal && s.id !== "tin").every((s) => s.withHmds === null)).toBe(true);
  });
  it("四個分組；沒有數據的底材有標示；氧化層與膜層有厚度欄位", () => {
    expect(SUBSTRATE_GROUPS.map((g) => g.group)).toEqual(["矽與氧化矽", "其他介電層", "金屬與導電層", "其他"]);
    const by = Object.fromEntries(SUBSTRATES.map((s) => [s.id, s]));
    expect(by.gaas.noData && by.custom.noData && by.organic.noData).toBe(true);
    expect(by.si).toMatchObject({ layerLabel: "氧化層厚度", layerNm: "1.7", noData: false });
    expect(by.sin.layerLabel).toBe("膜層厚度");
    expect(by.si_bare.layerLabel).toBeNull();
  });
});

describe("設定：存檔、讀檔、檢查", () => {
  it("預設只勾矽晶圓、沒有 HMDS；舊配方沒有這個欄位用預設", () => {
    expect(defaultCoating().substrates).toEqual(["si"]);
    expect(settingsFromSaved({ conversionText: "90" }).coating).toEqual(defaultCoating());
  });
  it("存檔再讀回相同；不認得的底材與空白輸入略過；全部取消勾選會保留", () => {
    let c = toggleSubstrate(toggleSubstrate(defaultCoating(), "cu_air", true), "si+hmds", true);
    c = setSubstrateInput(c, "si+hmds", { water: "70", diiodo: "50" });
    expect(c.substrates).toEqual(["si", "si+hmds", "cu_air"]);
    const s = { ...defaultAnalysisSettings(), coating: c };
    expect(settingsFromSaved(settingsForSave(s)).coating).toEqual(c);
    expect(coatingFromSaved({ substrates: ["si", "no-such"], inputs: { "no-such": { water: "1" }, si: { water: " " } } })).toEqual(defaultCoating());
    expect(coatingFromSaved({ substrates: [] }).substrates).toEqual([]);
  });
  it("改了底材或實測值，結果過期", () => {
    const s = defaultAnalysisSettings();
    expect(analysisInputKey(formulation, { ...s, coating: toggleSubstrate(s.coating, "sio2", true) })).not.toBe(analysisInputKey(formulation, s));
  });
  it("接觸角要一起填；超出範圍寫出是哪種底材；沒勾底材或沒勾塗佈預測就不檢查", () => {
    const s = defaultAnalysisSettings();
    const bad = { ...s, coating: setSubstrateInput({ ...s.coating, filmNmText: "0" }, "si", { water: "20", n: "9" }) };
    expect(settingsFieldErrors(bad).map((e) => [e.key, e.where])).toEqual([["coatFilmNm", "分析設定"], ["coatWater", "矽晶圓（原生氧化層）"], ["coatSubN", "矽晶圓（原生氧化層）"]]);
    expect(settingsFieldErrors({ ...bad, coating: { ...bad.coating, substrates: [] } })).toEqual([]);
    expect(settingsFieldErrors({ ...bad, deselected: ["solvent.coating"] })).toEqual([]);
  });
});

describe("請求", () => {
  it("送全部成分、勾選的底材與有填的欄位；空白欄位不送；金屬不送折射率", () => {
    let c = { ...defaultCoating(), substrates: ["si", "cu_air"], bakeText: "90" };
    c = setSubstrateInput(c, "si", { layer: "2" });
    c = setSubstrateInput(c, "cu_air", { n: "2", solution: "15" });
    const r = coatingRequest(formulation, { r: 10, s: 90 }, { r: 1.18, s: 0.967 }, c, 105);
    expect(r?.path).toBe("/coating");
    expect(r?.body).toEqual({
      components: [
        { name: "PMMA", smiles: PMMA, zone: "solid", massG: 10, density: 1.18 },
        { name: "PGMEA", smiles: "COCC(C)OC(C)=O", zone: "liquid", massG: 90, density: 0.967 },
      ],
      substrates: [{ id: "si", layerNm: 2 }, { id: "cu_air", solutionDeg: 15 }],
      bakeC: 90,
      filmTgC: 105,
    });
    // 任務 P11-5：使用者填的密度一起送（含矽或硫氧雙鍵的成分只用實測密度）
    const withUser = { ...formulation, liquid: { ...formulation.liquid, components: formulation.liquid.components.map((x) => ({ ...x, density: 0.97 })) } };
    expect((coatingRequest(withUser, { r: 10, s: 90 }, { r: 1.18, s: 0.97 }, c, 105)?.body as { components: Record<string, unknown>[] }).components.map((x) => x.userDensity)).toEqual([undefined, 0.97]);
    expect(coatingRequest(formulation, { r: 10, s: 90 }, null, c, 105, true)?.body).toMatchObject({ filmTgC: 105, filmTgUpperOnly: true });
  });
  it("沒勾底材或沒有成分時不送", () => {
    expect(coatingRequest(formulation, null, null, { ...defaultCoating(), substrates: [] }, null)).toBeNull();
    const empty: Formulation = { ...formulation, solid: { unit: "g", components: [] }, liquid: { unit: "g", components: [] } };
    expect(coatingRequest(empty, null, null, defaultCoating(), null)).toBeNull();
  });
});

describe("結果", () => {
  const table = detailTables(coatingBundle(REPLY).detail ?? [], "coating")[0];
  const cell = (row: string, id: string) => cellText(table.rows.find((r) => r.label === row)!.cells[id]!).text;

  it("匯出與結果頁共用同一組：塗佈預測排在成分明細前面；列的順序固定", () => {
    expect(DETAIL_GROUPS[0]).toEqual(["coating", "塗佈預測"]);
    expect(table.rows.map((r) => r.label)).toEqual([...COATING_ROWS]);
    expect(table.cols.map((c) => c.id)).toEqual(["si", "si+hmds", "cu_air", "gaas", "sio"]);
  });
  it("表格上方寫膜與溶液的表面能", () => {
    expect(coatingTitle(REPLY)).toBe("乾膜表面能 41.1 mN/m（分散 29.6、極性 11.5）；溶液表面張力 28.6 mN/m（分散 26.6、極性 1.98）；膜厚 100 nm；軟烤 90 °C 低於配方 Tg 105 °C，膜不流動，來不及回縮");
    // 任務 P11-4：配方 Tg 只是上限時不下結論
    expect(coatingTitle({ ...REPLY, bake: { bakeC: 90, filmTgC: 105, flows: null } })).toContain("配方 Tg 低於 105 °C，有成分未計入，無法判斷膜會不會流動");
  });
  it("各格文字：理論值、實測值、金屬不適用、沒有數據為缺值", () => {
    expect(cell("底材表面能", "si")).toBe("76 mN/m");
    expect(cell("溶液鋪展", "si")).toBe("完全鋪展");
    expect(cell("溶液接觸角", "si")).toBe("0 °");
    expect(cell("溶液鋪展", "si+hmds")).toBe("部分潤濕");
    expect(cell("溶液接觸角", "si+hmds")).toBe("20 °");
    expect(cell("回縮與針孔", "si")).toBe("穩定");
    expect(cell("回縮與針孔", "si+hmds")).toBe("介穩");
    expect(cell("回縮與針孔", "cu_air")).toBe("—");
    expect(cell("底材表面能", "gaas")).toBe("缺值");
    expect(cell("水中附著功", "si")).toBe("10.1 mN/m");
  });
  it("水中附著功小於 0 才寫會自己分離；大於 0 不寫不會剝離", () => {
    const s = { ...REPLY.substrates[0], adhesion: { dry: 110, inWater: -3.21, gammaInterface: 8 } };
    expect(cellText(substrateItems(REPLY, s)["水中附著功"]!).text).toBe("-3.21 mN/m（會自己分離）");
    expect(JSON.stringify(coatingBundle(REPLY))).not.toContain("不會剝離");
  });
  it("狀態：文獻、估算、借用假設、使用者輸入", () => {
    const word = (row: string, id: string) => cellText(table.rows.find((r) => r.label === row)!.cells[id]!).word;
    expect(word("底材表面能", "si")).toBe("文獻值");
    expect(word("底材表面能", "cu_air")).toBe("估算值");
    expect(word("底材表面能", "sio")).toBe("預設值");
    expect(word("溶液鋪展", "si+hmds")).toBe("使用者輸入");
  });
  it("每個有值的格子點開都有方法名稱；說明不出現內部字眼", () => {
    for (const r of table.rows) {
      for (const it of Object.values(r.cells)) {
        if (!it) continue;
        const e = explainItem(it);
        if (it.value !== null) expect(e.method, it.label).not.toBe("");
        for (const l of [...e.lines, ...e.process]) expect(hasBanned(l), l).toBe(false);
      }
    }
  });
});

describe("小分子熔點只顯示文獻值", () => {
  const rows = (status: "literature" | "predicted"): PropertyRow[] => [{ key: "tf", label: "", quantity: { value: 238, unit: "K", source: "test", status } }];
  const labels = (status: "literature" | "predicted") =>
    (catalogItems({ components: [{ id: "a", name: "DETA", polymer: false }], byComponent: { a: rows(status) }, formulation: null, rh: 0.7 }).thermal ?? []).filter((i) => i.value !== null).map((i) => i.row);
  it("文獻值顯示；Joback 估算不顯示", () => {
    expect(labels("literature")).toContain("熔點（Tm）");
    expect(labels("predicted")).not.toContain("熔點（Tm）");
  });
});
