// Tipagem do que o preload expõe via contextBridge em `window.aether`.
export {};

declare global {
  interface Window {
    aether?: {
      readonly phase: number;
      // Liga/desliga click-through da janela quando o overlay some (PALM).
      setClickThrough: (on: boolean) => void;
    };
  }
}
