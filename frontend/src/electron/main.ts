// Processo main do Electron (Fase 2). Cria a janela translúcida flutuante da
// Aether — o "corpo visual cósmico". No 2.0 é só a casca; câmera/gestos/voz
// entram nos sub-slices seguintes.

import { join } from 'node:path';

import { app, BrowserWindow, ipcMain, session } from 'electron';

// Wayland (KDE Plasma do Belloti): hint pro Ozone usar Wayland nativo — sem
// isso a transparência e o always-on-top podem cair no XWayland e falhar.
app.commandLine.appendSwitch('ozone-platform-hint', 'auto');
// Voz (2.3): sem isso o AudioContext de playback nasce suspenso (autoplay
// policy) e a fala da Aether não toca — o gesto PINCH não é um "user gesture"
// do DOM que destravaria o áudio.
app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required');

// Build CJS (ver electron.vite.config.ts): __dirname é nativo aqui.

// Referência à janela pro IPC do PALM (mostra/esconde).
let mainWindow: BrowserWindow | null = null;

function createWindow(): void {
  const win = new BrowserWindow({
    width: 360,
    height: 520,
    minWidth: 260,
    minHeight: 320,
    transparent: true,
    frame: false,
    alwaysOnTop: true,
    skipTaskbar: true,
    resizable: true,
    hasShadow: false,
    backgroundColor: '#00000000',
    webPreferences: {
      // electron-vite emite o preload em out/preload/preload.cjs (main em out/main).
      preload: join(__dirname, '../preload/preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });

  // Sobre tudo, inclusive fullscreen de outros apps.
  win.setAlwaysOnTop(true, 'screen-saver');
  mainWindow = win;
  win.on('closed', () => {
    mainWindow = null;
  });

  const devUrl = process.env['ELECTRON_RENDERER_URL'];
  if (devUrl) {
    void win.loadURL(devUrl);
    // Em dev, abre o DevTools destacado pra ver erros do renderer (MediaPipe/câmera).
    win.webContents.openDevTools({ mode: 'detach' });
  } else {
    void win.loadFile(join(__dirname, '../renderer/index.html'));
  }
}

void app.whenReady().then(() => {
  // Concede câmera/mic (gestos na Fase 2, voz no 2.3). App local pessoal.
  // Precisa dos DOIS handlers: o request (async, prompt) e o check (síncrono,
  // que o getUserMedia consulta e por padrão NEGA mídia no Electron).
  session.defaultSession.setPermissionRequestHandler((_wc, permission, callback) => {
    callback(permission === 'media');
  });
  session.defaultSession.setPermissionCheckHandler((_wc, permission) => {
    return permission === 'media';
  });

  // PALM esconde o overlay via CSS (não hide() — esconder a janela pausa o
  // rAF e a câmera pararia de detectar o PALM de "voltar"). Aqui só deixamos a
  // janela invisível click-through pra não bloquear cliques por baixo.
  ipcMain.on('overlay:click-through', (_event, on: boolean) => {
    mainWindow?.setIgnoreMouseEvents(Boolean(on), { forward: true });
  });

  createWindow();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  app.quit();
});
