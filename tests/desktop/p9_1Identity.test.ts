// 任務 P9-1 第一節：不可改的識別（改了會讓使用者看不到舊資料），以及兩個 package.json 的版號相同。
import { describe, expect, it } from "vitest";
import desktopPkg from "../../desktop/package.json";
import rootPkg from "../../package.json";
import rootLock from "../../package-lock.json";
import desktopLock from "../../desktop/package-lock.json";
import formulationStorage from "../../src/ui/formulation/storage.ts?raw";
import libraryStorage from "../../src/ui/library/storage.ts?raw";
import { ZOOM_STORAGE_KEY } from "../../src/ui/zoom";
import { BASE, HOST, SCHEME, START_URL } from "../../desktop/protocol.cjs";

describe("不可改的識別（舊資料保留）", () => {
  it("桌面版 package.json 的 name、appId、productName", () => {
    expect(desktopPkg.name).toBe("moleform-desktop");
    expect(desktopPkg.build.appId).toBe("local.moleform.desktop");
    expect(desktopPkg.build.productName).toBe("MoleForm");
  });

  it("自訂協定的 SCHEME、HOST、BASE（IndexedDB 與 localStorage 依來源 app://moleform 分開存）", () => {
    expect(SCHEME).toBe("app");
    expect(HOST).toBe("moleform");
    expect(BASE).toBe("/moleform/");
    expect(START_URL).toBe("app://moleform/moleform/");
  });

  it("三個儲存名稱", () => {
    expect(formulationStorage).toMatch(/const DB_NAME = "moleform-formulations"|const DB_NAME = 'moleform-formulations'/);
    expect(libraryStorage).toMatch(/const DB_NAME = "moleform-library"|const DB_NAME = 'moleform-library'/);
    expect(ZOOM_STORAGE_KEY).toBe("moleform.ui.zoom");
  });
});

describe("版號", () => {
  it("根目錄與 desktop 的 package.json 版號相同，且是 x.y.z", () => {
    expect(desktopPkg.version).toBe(rootPkg.version);
    expect(rootPkg.version).toMatch(/^\d+\.\d+\.\d+$/);
  });

  it("兩個 package-lock.json 記的本專案版號與 package.json 相同", () => {
    expect(rootLock.version).toBe(rootPkg.version);
    expect(rootLock.packages[""].version).toBe(rootPkg.version);
    expect(desktopLock.version).toBe(desktopPkg.version);
    expect(desktopLock.packages[""].version).toBe(desktopPkg.version);
  });

  it("1.0.0 起：版號不再是 0.0.0", () => {
    expect(rootPkg.version).not.toBe("0.0.0");
  });
});
