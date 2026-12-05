/* Electron main process — owns the window, native menu and backend lifecycle. */

const { app, BrowserWindow, Menu, dialog, ipcMain, nativeTheme, session, shell } = require('electron');
const path = require('node:path');
const fs = require('node:fs');
const fsp = require('node:fs/promises');
const net = require('node:net');
const crypto = require('node:crypto');
const { spawn } = require('node:child_process');

const APP_ID = 'com.manjayofficial01.ai-vector-studio';
app.setName('Ai_Vector_Studio');
// Windows groups taskbar icons by AppUserModelID; without this the app can
// show the generic Electron icon even when the window icon is set.
if (process.platform === 'win32') app.setAppUserModelId(APP_ID);

const DEV_URL = process.env.VECTOR_STUDIO_DEV_URL || 'http://127.0.0.1:5173';
const REPO_ROOT = path.resolve(__dirname, '..', '..');
const BACKEND_LOG_LIMIT = 200;
// A fresh credential each launch limits the value of a leaked token and gives
// the backend a real boundary even though it only listens on loopback.
// Development reuses a separately started backend, so only packaged launches
// install the token boundary.
const apiToken = app.isPackaged
  ? process.env.VECTOR_STUDIO_API_TOKEN || crypto.randomBytes(32).toString('base64url')
  : undefined;

// The icon lives in frontend/assets. In packaged builds it is copied to
// process.resourcesPath/assets by electron-builder's extraResources entry.
function appIcon() {
  const assets = app.isPackaged
    ? path.join(process.resourcesPath, 'assets')
    : path.join(REPO_ROOT, 'frontend', 'assets');
  return path.join(assets, process.platform === 'win32' ? 'icon.ico' : 'icon.png');
}

// MIME types the backend ingests, keyed by file extension. The backend still
// validates by magic bytes; this only labels the file for the browser.
const IMAGE_MIME = {
  png: 'image/png',
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  webp: 'image/webp',
  bmp: 'image/bmp',
  tif: 'image/tiff',
  tiff: 'image/tiff',
};

let backendProcess = null;
let backendUrl = '';
let mainWindow = null;
const backendLog = [];

const CSP = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  "connect-src 'self' ws: wss: http://127.0.0.1:*",
  "object-src 'none'",
  "base-uri 'none'",
].join('; ');

function pickPort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const address = server.address();
      const port = typeof address === 'object' && address ? address.port : 0;
      server.close(() => resolve(port));
    });
  });
}

function resolveBackend() {
  if (app.isPackaged) {
    const source = path.join(process.resourcesPath, 'backend');
    const executable = process.platform === 'win32'
      ? 'ai-vector-studio-backend.exe'
      : 'ai-vector-studio-backend';
    const bundled = path.join(source, 'runtime', executable);
    if (fs.existsSync(bundled)) {
      return { command: bundled, args: [], cwd: source, source, bundled: true };
    }
    return {
      command: 'python',
      args: ['-m', 'uvicorn', 'app.main:app'],
      cwd: source,
      source,
      bundled: false,
    };
  }
  const venvPython = path.join(
    REPO_ROOT,
    'backend',
    '.venv',
    process.platform === 'win32' ? 'Scripts' : 'bin',
    process.platform === 'win32' ? 'python.exe' : 'python',
  );
  const command = fs.existsSync(venvPython) ? venvPython : 'python';
  return {
    command,
    args: ['-m', 'uvicorn', 'app.main:app'],
    cwd: path.join(REPO_ROOT, 'backend'),
    source: path.join(REPO_ROOT, 'backend'),
    bundled: false,
  };
}

async function healthCheck(url, timeoutMs = 4000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${url}/health`, { signal: controller.signal });
    return response.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

async function waitForBackend(url, timeoutMs = 60000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await healthCheck(url, 1500)) return true;
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
  return false;
}

function appendBackendLog(stream, chunk) {
  const line = String(chunk).trimEnd();
  if (!line) return;
  backendLog.push(line);
  if (backendLog.length > BACKEND_LOG_LIMIT) backendLog.shift();
  process.stdout.write(`[backend:${stream}] ${line}\n`);
}

async function startBackend() {
  const devPort = 8000;
  const port = app.isPackaged ? await pickPort() : devPort;
  backendUrl = `http://127.0.0.1:${port}`;

  // In development a separately started backend is reusable.
  if (!app.isPackaged && (await healthCheck(backendUrl, 1200))) return;

  const backend = resolveBackend();
  const userData = app.getPath('userData');
  const staticDir = app.isPackaged
    ? path.join(process.resourcesPath, 'frontend-dist')
    : path.join(REPO_ROOT, 'frontend', 'dist');

  const env = {
    ...process.env,
    PYTHONUNBUFFERED: '1',
    DATA_DIR: path.join(userData, 'data'),
    DATABASE_PATH: path.join(userData, 'data', 'vector-studio.db'),
    VECTOR_STUDIO_STATIC_DIR: staticDir,
    ALLOWED_ORIGINS: JSON.stringify([app.isPackaged ? backendUrl : DEV_URL]),
    ...(apiToken ? { API_TOKEN: apiToken } : {}),
  };

  const args = [...backend.args, '--host', '127.0.0.1', '--port', String(port)];
  backendProcess = spawn(backend.command, args, {
    cwd: backend.cwd,
    env,
    windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  backendProcess.stdout.on('data', (chunk) => appendBackendLog('stdout', chunk));
  backendProcess.stderr.on('data', (chunk) => appendBackendLog('stderr', chunk));
  backendProcess.on('error', (error) => appendBackendLog('spawn', error.message));

  const ready = await waitForBackend(backendUrl);
  if (!ready) {
    const tail = backendLog.slice(-12).join('\n') || '(no backend output)';
    throw new Error(
      `The reconstruction backend did not become ready at ${backendUrl}.\n\n` +
        (backend.bundled
          ? 'Check the bundled runtime and try reinstalling.'
          : 'Install backend dependencies from backend/ and retry.\n\n') +
        tail,
    );
  }
}

function stopBackend() {
  if (!backendProcess || backendProcess.killed) return;
  try {
    backendProcess.kill('SIGTERM');
  } catch {
    backendProcess.kill();
  }
  backendProcess = null;
}

function statePath() {
  return path.join(app.getPath('userData'), 'window-state.json');
}

function loadWindowState() {
  try {
    const parsed = JSON.parse(fs.readFileSync(statePath(), 'utf8'));
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

function saveWindowState() {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  const bounds = mainWindow.getBounds();
  const state = { ...bounds, maximized: mainWindow.isMaximized() };
  try {
    fs.writeFileSync(statePath(), JSON.stringify(state), 'utf8');
  } catch {
    /* window state is best-effort */
  }
}

function buildMenu() {
  const template = [
    {
      label: 'File',
      submenu: [
        {
          label: 'New Project',
          accelerator: 'CmdOrCtrl+N',
          click: () => mainWindow?.webContents.send('menu:new-project'),
        },
        {
          label: 'Open Image…',
          accelerator: 'CmdOrCtrl+O',
          click: () => mainWindow?.webContents.send('menu:open-image'),
        },
        { type: 'separator' },
        { label: 'Quit', accelerator: 'CmdOrCtrl+Q', role: 'quit' },
      ],
    },
    {
      label: 'Generation',
      submenu: [
        {
          label: 'Vectorize',
          accelerator: 'CmdOrCtrl+Enter',
          click: () => mainWindow?.webContents.send('menu:vectorize'),
        },
        {
          label: 'Stop',
          accelerator: 'CmdOrCtrl+.',
          click: () => mainWindow?.webContents.send('menu:stop'),
        },
      ],
    },
    {
      label: 'View',
      submenu: [
        { label: 'Reload', role: 'reload' },
        { label: 'Toggle Developer Tools', role: 'toggleDevTools' },
        { type: 'separator' },
        { label: 'Actual Size', role: 'resetZoom' },
        { label: 'Zoom In', role: 'zoomIn' },
        { label: 'Zoom Out', role: 'zoomOut' },
        { type: 'separator' },
        { label: 'Toggle Fullscreen', role: 'togglefullscreen' },
      ],
    },
    {
      label: 'Help',
      submenu: [
        {
          label: 'About Ai_Vector_Studio',
          click: () => {
            dialog.showMessageBox(mainWindow, {
              type: 'info',
              title: `Ai_Vector_Studio v${app.getVersion()}`,
              message: `Ai_Vector_Studio ${app.getVersion()}`,
              detail:
                'Model-agnostic AI image-to-vector reconstruction.\n' +
                'Author/Publisher: Manjay Dongol · Nepal\n' +
                'License: MIT\n' +
                'Website: https://github.com/manjayofficial01-ui/Ai_Vector_Studio\n' +
                `Backend: ${backendUrl}\n` +
                'Mock mode is deterministic and is not AI.',
              buttons: ['OK'],
            });
          },
        },
        {
          label: 'Quick start',
          click: () => {
            dialog.showMessageBox(mainWindow, {
              type: 'info',
              title: 'Quick start',
              message: 'Add a provider in Settings',
              detail:
                '1. Settings → New provider → Deterministic mock.\n' +
                '2. Choose a sample image or open your own.\n' +
                '3. Press Cmd/Ctrl+Enter to Vectorize.\n\n' +
                'See docs/electron.md in the source repository for packaging details.',
              buttons: ['OK'],
            });
          },
        },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

function registerIpc() {
  // Native menus are OS-rendered. Keep their colors in step with the app theme
  // so a dark app cannot show a light menu (or the reverse).
  ipcMain.handle('desktop:setTheme', (_event, theme) => {
    nativeTheme.themeSource = theme === 'light' || theme === 'dark' ? theme : 'system';
  });

  ipcMain.handle('desktop:info', () => ({
    version: app.getVersion(),
    platform: process.platform,
    packaged: app.isPackaged,
    backendUrl,
    backendRunning: Boolean(backendProcess && !backendProcess.killed),
  }));

  ipcMain.handle('desktop:openImage', async () => {
    const result = await dialog.showOpenDialog(mainWindow, {
      title: 'Choose a source image',
      properties: ['openFile'],
      filters: [
        { name: 'Images', extensions: ['png', 'jpg', 'jpeg', 'webp', 'bmp', 'tiff'] },
        { name: 'All files', extensions: ['*'] },
      ],
    });
    if (result.canceled || !result.filePaths.length) return null;
    const filePath = result.filePaths[0];
    const data = await fsp.readFile(filePath);
    const extension = path.extname(filePath).slice(1).toLowerCase();
    // The bytes travel as a typed array over IPC. A data: URL would have to be
    // re-read with fetch() in the renderer, which the desktop CSP blocks.
    return {
      name: path.basename(filePath),
      size: data.length,
      mime: IMAGE_MIME[extension] ?? 'application/octet-stream',
      bytes: new Uint8Array(data),
    };
  });

  ipcMain.handle('desktop:saveText', async (_event, options) => {
    const { content = '', defaultName = 'vector-studio.svg', filters = [] } = options || {};
    const result = await dialog.showSaveDialog(mainWindow, {
      title: 'Save file',
      defaultPath: defaultName,
      filters: filters.length ? filters : [{ name: 'All files', extensions: ['*'] }],
    });
    if (result.canceled || !result.filePath) return null;
    await fsp.writeFile(result.filePath, content, 'utf8');
    return result.filePath;
  });

  ipcMain.handle('desktop:saveBinary', async (_event, options, data) => {
    const { defaultName = 'vector-studio.bin', filters = [] } = options || {};
    const result = await dialog.showSaveDialog(mainWindow, {
      title: 'Save file',
      defaultPath: defaultName,
      filters: filters.length ? filters : [{ name: 'All files', extensions: ['*'] }],
    });
    if (result.canceled || !result.filePath) return null;
    await fsp.writeFile(result.filePath, Buffer.from(data));
    return result.filePath;
  });

  // Dialog-first save flow: the renderer asks for a path (with the full format
  // list), encodes the chosen format, then writes the bytes here.
  ipcMain.handle('desktop:chooseSavePath', async (_event, options) => {
    const { defaultName = 'vector-studio.svg', filters = [] } = options || {};
    const result = await dialog.showSaveDialog(mainWindow, {
      title: 'Save file',
      defaultPath: defaultName,
      filters: filters.length ? filters : [{ name: 'All files', extensions: ['*'] }],
    });
    if (result.canceled || !result.filePath) return { canceled: true };
    return { canceled: false, filePath: result.filePath };
  });

  ipcMain.handle('desktop:writeBinary', async (_event, filePath, data) => {
    if (typeof filePath !== 'string' || !filePath) throw new Error('A target file path is required');
    await fsp.writeFile(filePath, Buffer.from(data));
    return filePath;
  });
}

function createWindow() {
  const state = loadWindowState();
  mainWindow = new BrowserWindow({
    width: state.width || 1440,
    height: state.height || 900,
    x: state.x,
    y: state.y,
    minWidth: 960,
    minHeight: 640,
    show: false,
    title: `Ai_Vector_Studio v${app.getVersion()}`,
    icon: appIcon(),
    backgroundColor: '#0B0D10',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      ...(apiToken ? { additionalArguments: [`--vector-token=${apiToken}`] } : {}),
    },
  });

  if (state.maximized) mainWindow.maximize();
  const target = app.isPackaged ? backendUrl : DEV_URL;
  // No renderer-created BrowserWindows. External links are handed to the OS
  // browser only when they are HTTPS; everything else is denied.
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https:\/\//i.test(url)) void shell.openExternal(url).catch(() => undefined);
    return { action: 'deny' };
  });
  mainWindow.webContents.on('will-navigate', (event, url) => {
    let parsed;
    try {
      parsed = new URL(url);
    } catch {
      event.preventDefault();
      return;
    }
    if (parsed.origin !== new URL(target).origin) event.preventDefault();
  });
  session.defaultSession.setPermissionRequestHandler((_webContents, _permission, callback) =>
    callback(false),
  );
  mainWindow.once('ready-to-show', () => mainWindow?.show());
  mainWindow.on('close', saveWindowState);
  mainWindow.on('closed', () => {
    mainWindow = null;
  });

  mainWindow.loadURL(target).catch((error) => {
    dialog.showErrorBox('Ai_Vector_Studio', `Could not load ${target}: ${error.message}`);
  });
}

app.whenReady().then(async () => {
  session.defaultSession.webRequest.onHeadersReceived((details, callback) => {
    callback({
      responseHeaders: {
        ...details.responseHeaders,
        'Content-Security-Policy': [CSP],
      },
    });
  });

  registerIpc();
  buildMenu();

  try {
    await startBackend();
    createWindow();
  } catch (error) {
    dialog.showErrorBox('Ai_Vector_Studio failed to start', error.message);
    app.quit();
  }
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});

app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow();
});

app.on('before-quit', () => {
  saveWindowState();
  stopBackend();
});

process.on('exit', stopBackend);
