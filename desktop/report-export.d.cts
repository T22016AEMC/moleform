// report-export.cjs 的型別宣告（只供 tests 的型別檢查使用）
export const BUSY_MESSAGE: string;
export const UNTRUSTED_MESSAGE: string;
export const BAD_NAME_MESSAGE: string;
export const IN_PROGRESS_MESSAGE: string;
export const BAD_CONTENT_MESSAGE: string;
export const TOO_LARGE_MESSAGE: string;
export const CSV_MAX_BYTES: number;
export const PDF_OPTIONS: {
  readonly pageSize: string;
  readonly landscape: boolean;
  readonly printBackground: boolean;
  readonly displayHeaderFooter: boolean;
  readonly headerTemplate: string;
  readonly footerTemplate: string;
  readonly margins: { readonly top: number; readonly bottom: number; readonly left: number; readonly right: number };
};
export function cleanFileName(raw: unknown, ext?: string): string | null;
export function failureMessage(err: unknown): string;
export interface SaveEvent {
  sender: { printToPDF(options: unknown): Promise<Uint8Array> };
}
export type SaveResult = { status: 'saved' | 'canceled' | 'failed'; fileName?: string; message?: string };
export function createSavePdfHandler(deps: {
  isTrustedSender: (event: SaveEvent) => boolean;
  dialog: { showSaveDialog: (...args: unknown[]) => Promise<{ canceled: boolean; filePath?: string }> };
  fs: { writeFile: (path: string, data: Uint8Array) => Promise<void> };
  windowOf?: (sender: SaveEvent['sender']) => unknown;
  lock?: { busy: boolean };
}): (event: SaveEvent, fileName: unknown) => Promise<SaveResult>;
export function createSaveCsvHandler(deps: {
  isTrustedSender: (event: SaveEvent) => boolean;
  dialog: { showSaveDialog: (...args: unknown[]) => Promise<{ canceled: boolean; filePath?: string }> };
  fs: { writeFile: (path: string, data: Uint8Array) => Promise<void> };
  windowOf?: (sender: SaveEvent['sender']) => unknown;
  lock?: { busy: boolean };
}): (event: SaveEvent, fileName: unknown, text: unknown) => Promise<SaveResult>;
