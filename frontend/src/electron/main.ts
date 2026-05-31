// Processo main do Electron (Fase 2). Cria a janela translúcida flutuante da
// Aether — o "corpo visual cósmico". No 2.0 é só a casca; câmera/gestos/voz
// entram nos sub-slices seguintes.

import { join } from 'node:path';

import { app, BrowserWindow } from 'electron';

// Wayland (KDE Plasma do Belloti): hint pro Ozone usar Wayland nativo — sem
// isso a transparência e o always-on-top podem cair no XWayland e falhar.
app.commandLine.appendSwitch('ozone-platform-hint', 'auto');

// Build CJS (ver electron.vite.config.ts): __dirname é nativo aqui.

function createWindow(): void {
  const win = new BrowserWindow({
    width: 360,
    height: 520,
    transparent: true,
    frame: false,
    alwaysOnTop: true,
    skipTaskbar: true,
    resizable: false,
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

  const devUrl = process.env['ELECTRON_RENDERER_URL'];
  if (devUrl) {
    void win.loadURL(devUrl);
  } else {
    void win.loadFile(join(__dirname, '../renderer/index.html'));
  }
}

void app.whenReady().then(() => {
  createWindow();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  app.quit();
});
