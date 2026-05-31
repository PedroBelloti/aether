// Preload: ponte segura renderer↔main. PALM (gesto local) mostra/esconde a
// janela via IPC; os demais gestos vão pro backend pelo Socket.IO no renderer.
import { contextBridge, ipcRenderer } from 'electron';

contextBridge.exposeInMainWorld('aether', {
  phase: 2,
  // Quando o overlay some (PALM), deixa a janela invisível click-through pra
  // não bloquear cliques por baixo. A detecção segue rodando no renderer.
  setClickThrough: (on: boolean) => ipcRenderer.send('overlay:click-through', on),
});
