// engine-prepare.cjs 的型別宣告（只供 tests 的型別檢查使用）
export const MANIFEST_NAME: string;
export const READY_NAME: string;
export interface RuntimeManifest {
  version: string;
  archive: string;
  sha256: string;
  bytes: number;
  files: number;
  uncompressedBytes: number;
}
export interface PrepareProgress {
  phase: "verify" | "extract" | "finish";
  doneBytes: number;
  totalBytes: number;
  doneFiles: number;
  totalFiles: number;
}
export interface PrepareResult {
  pythonDir: string;
  id: string;
  reused: boolean;
  ms: number;
  verifyMs: number;
  extractMs: number;
}
export function readManifest(engineDir: string): RuntimeManifest | null;
export function runtimeRoot(env: Record<string, string | undefined>, userDataDir: string): string;
export function runtimeId(m: RuntimeManifest): string;
export function describeError(err: unknown): string;
export function safeJoin(root: string, name: string): string;
export function prepareRuntime(args: { engineDir: string; root: string; manifest: RuntimeManifest; onProgress?: (p: PrepareProgress) => void }): Promise<PrepareResult>;
