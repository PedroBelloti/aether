// Overlay cósmico + fiação de gestos (2.2). PALM esconde/mostra o overlay via
// CSS (mantém a câmera detectando); FIST/PINCH vão pro backend rotear no N1.
import { useCallback, useState } from 'react';
import type { JSX } from 'react';

import { CameraDebug } from 'renderer/components/CameraDebug';
import type { GestureReading } from 'renderer/gestures/types';
import { useBackendClient } from 'renderer/net/useBackendClient';

export function App(): JSX.Element {
  const client = useBackendClient();
  const [hidden, setHidden] = useState(false);

  const handleGesture = useCallback(
    (reading: GestureReading | null): void => {
      if (!reading) return;
      if (reading.gesture === 'palm') {
        // Esconde/mostra o overlay localmente (CSS). A câmera continua rodando
        // — por isso o PALM de "voltar" é detectado. Avisa o main pra deixar a
        // janela invisível click-through (não bloqueia cliques por baixo).
        setHidden((prev) => {
          const next = !prev;
          window.aether?.setClickThrough(next);
          return next;
        });
        return;
      }
      // FIST/PINCH: backend decide a ação no N1.
      client?.sendGesture(reading.gesture, reading.score);
    },
    [client],
  );

  return (
    <div className={hidden ? 'overlay overlay--hidden' : 'overlay'}>
      <div className="halo" />
      <div className="label">✨ Aether</div>
      <div className="sub">presença ativada · Fase 2</div>
      <CameraDebug onGesture={handleGesture} />
    </div>
  );
}
