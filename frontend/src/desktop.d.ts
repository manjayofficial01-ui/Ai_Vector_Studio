export interface DesktopImagePayload {
  name: string;
  size: number;
  dataUrl: string;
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

export interface DesktopApi {
  info: () => Promise<DesktopInfo>;
  openImage: () => Promise<DesktopImagePayload | null>;
  saveText: (options: DesktopSaveOptions & { content: string }) => Promise<string | null>;
  saveBinary: (options: DesktopSaveOptions, data: Uint8Array) => Promise<string | null>;
  on: (channel: 'menu:vectorize' | 'menu:stop' | 'menu:new-project' | 'menu:open-image', callback: () => void) => () => void;
}

declare global {
  interface Window {
    desktopApi?: DesktopApi;
  }
}
