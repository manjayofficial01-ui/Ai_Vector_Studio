export interface DesktopImagePayload {
  name: string;
  size: number;
  mime: string;
  /** Raw file bytes transferred over IPC. */
  bytes: Uint8Array;
  /** Legacy base64 payload; only used when `bytes` is missing. */
  dataUrl?: string;
}

export interface DesktopInfo {
  version: string;
  platform: string;
  packaged: boolean;
  backendUrl: string;
  backendRunning: boolean;
}

export interface DesktopSaveOptions {
  defaultName: string;
  filters?: Array<{ name: string; extensions: string[] }>;
}

export interface DesktopSaveChoice {
  canceled: boolean;
  filePath?: string;
}

export interface DesktopApi {
  /** Per-launch backend credential, supplied only to the isolated renderer. */
  token?: string;
  info: () => Promise<DesktopInfo>;
  openImage: () => Promise<DesktopImagePayload | null>;
  setTheme: (theme: 'dark' | 'light') => Promise<void>;
  saveText: (options: DesktopSaveOptions & { content: string }) => Promise<string | null>;
  saveBinary: (options: DesktopSaveOptions, data: Uint8Array) => Promise<string | null>;
  /** Dialog-first save: pick a path and format, then write with writeBinary. */
  chooseSavePath: (options: DesktopSaveOptions) => Promise<DesktopSaveChoice>;
  writeBinary: (filePath: string, data: Uint8Array) => Promise<string>;
  on: (channel: 'menu:vectorize' | 'menu:stop' | 'menu:new-project' | 'menu:open-image', callback: () => void) => () => void;
}

declare global {
  interface Window {
    desktopApi?: DesktopApi;
  }
}
