// Preload mínimo (2.0): expõe só um marcador de versão via contextBridge.
// Os canais de gesto/voz entram nos sub-slices 2.2+ por aqui.
import { contextBridge } from 'electron';

contextBridge.exposeInMainWorld('aether', {
  phase: 2,
});
