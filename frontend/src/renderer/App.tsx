// Overlay cósmico estático (2.0). Câmera + gestos entram no 2.1.
import type { JSX } from 'react';

export function App(): JSX.Element {
  return (
    <div className="overlay">
      <div className="halo" />
      <div className="label">✨ Aether</div>
      <div className="sub">presença ativada · Fase 2</div>
    </div>
  );
}
