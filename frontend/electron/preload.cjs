/* Isolated bridge. No Node APIs are exposed to the renderer. */

const { contextBridge, ipcRenderer } = require('electron');

const tokenArg = process.argv.find((arg) => arg.startsWith('--vector-token='));
const token = tokenArg ? tokenArg.slice('--vector-token='.length) : undefined;

contextBridge.exposeInMainWorld('desktopApi', {
  token,
  info: () => ipcRenderer.invoke('desktop:info'),
  openImage: () => ipcRenderer.invoke('desktop:openImage'),
  setTheme: (theme) => ipcRenderer.invoke('desktop:setTheme', theme),
  saveText: (options) => ipcRenderer.invoke('desktop:saveText', options),
  saveBinary: (options, data) => ipcRenderer.invoke('desktop:saveBinary', options, data),
  chooseSavePath: (options) => ipcRenderer.invoke('desktop:chooseSavePath', options),
  writeBinary: (filePath, data) => ipcRenderer.invoke('desktop:writeBinary', filePath, data),
  on: (channel, callback) => {
    if (!['menu:vectorize', 'menu:stop', 'menu:new-project', 'menu:open-image'].includes(channel)) {
      return () => undefined;
    }
    const listener = () => callback();
    ipcRenderer.on(channel, listener);
    return () => ipcRenderer.removeListener(channel, listener);
  },
});
