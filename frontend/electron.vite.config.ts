// Config do electron-vite. Mantém o CLI (src/main.ts) intacto: aponta cada
// build pros diretórios novos (electron/ e renderer/), sem tocar no entry da CLI.
import { fileURLToPath } from 'node:url';

import react from '@vitejs/plugin-react';
import { defineConfig, externalizeDepsPlugin } from 'electron-vite';

// Resolve caminhos relativos a este arquivo (ESM — sem __dirname).
const r = (p: string): string => fileURLToPath(new URL(p, import.meta.url));

export default defineConfig({
  main: {
    build: {
      rollupOptions: {
        input: r('src/electron/main.ts'),
        // `electron` PRECISA ficar external: senão o rolldown (vite 8) embute o
        // shim npm (getElectronPath) e o app quebra. External → require('electron')
        // resolve o módulo built-in do runtime.
        external: ['electron'],
        // CJS .cjs: o root é type:module, mas main/preload precisam ser CJS pra
        // `require('electron')` funcionar. .cjs é sempre CJS independente do type.
        output: { format: 'cjs', entryFileNames: '[name].cjs' },
      },
    },
    plugins: [externalizeDepsPlugin()],
  },
  preload: {
    build: {
      rollupOptions: {
        input: r('src/electron/preload.ts'),
        external: ['electron'],
        output: { format: 'cjs', entryFileNames: '[name].cjs' },
      },
    },
    plugins: [externalizeDepsPlugin()],
  },
  renderer: {
    root: r('src/renderer'),
    build: {
      rollupOptions: { input: r('src/renderer/index.html') },
    },
    // Espelha os paths do tsconfig pro renderer reusar shared/client/audio.
    resolve: {
      alias: {
        shared: r('src/shared'),
        client: r('src/client'),
        cli: r('src/cli'),
        audio: r('src/audio'),
        renderer: r('src/renderer'),
      },
    },
    plugins: [react()],
  },
});
