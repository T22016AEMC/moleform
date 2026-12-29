// protocol.cjs 的型別宣告（只供 tests 的型別檢查使用）
export const SCHEME: string;
export const HOST: string;
export const BASE: string;
export const START_URL: string;
export function isAppUrl(url: string): boolean;
