import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import { getAppVersion, getBuildInfo } from './scripts/build-info.mjs';
import { serveBuiltKetcher } from './scripts/serve-built-ketcher.mjs';

const buildInfo = getBuildInfo();
// 任務 P9-1：程式版本讀根目錄 package.json（頁首與「關於 MoleForm」顯示）
const appVersion = getAppVersion();

// GitHub Pages 子路徑：https://t22016aemc.github.io/moleform/
export default defineConfig({
  base: '/moleform/',
  plugins: [react(), serveBuiltKetcher()],
  define: {
    __APP_VERSION__: JSON.stringify(appVersion),
    __BUILD_TIME__: JSON.stringify(buildInfo.buildTime),
    __GIT_COMMIT__: JSON.stringify(buildInfo.commit),
  },
  test: {
    environment: 'node',
    include: ['tests/**/*.test.ts'],
    exclude: ['node_modules/**', 'dist/**'],
    testTimeout: 30000,
    reporters: ['dot'],
  },
});