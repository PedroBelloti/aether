// Overlay cósmico + gestos (2.2) + voz (2.3). PALM esconde/mostra (local);
// FIST corta a fala e cancela no backend; PINCH liga/desliga a conversa por voz.
import { useCallback, useRef, useState } from 'react';
import type { JSX } from 'react';

import { CameraDebug } from 'renderer/components/CameraDebug';
import type { GestureReading } from 'renderer/gestures/types';
import { useAether } from 'renderer/net/useAether';

// PINCH tremido gera flicker; só aceita um toggle de voz a cada janela destas.
const PINCH_DEBOUNCE_MS = 1000;

const VOICE_LABEL: Record<string, string> = {
  recording: '🔴 ouvindo',
  speaking: '🔊 falando',
  idle: '',
};

export function App(): JSX.Element {
  const { voiceState, voiceError, sendGesture, toggleVoice, interruptVoice } = useAether();
  const [hidden, setHidden] = useState(false);
  const lastPinchAt = useRef(0);

  const handleGesture = useCallback(
    (reading: GestureReading | null): void => {
      if (!reading) return;
      switch (reading.gesture) {
        case 'palm':
          // Local: alterna a janela sem ir ao backend (a câmera segue rodando).
          setHidden((prev) => {
            const next = !prev;
            window.aether?.setClickThrough(next);
            return next;
          });
          return;
        case 'fist':
          // Freio: corta a fala localmente já e avisa o backend (cancela turno).
          interruptVoice();
          sendGesture('fist', reading.score);
          return;
        case 'pinch': {
          // Liga/desliga a voz, com debounce contra o flicker do pinch.
          const now = Date.now();
          if (now - lastPinchAt.current < PINCH_DEBOUNCE_MS) return;
          lastPinchAt.current = now;
          toggleVoice();
          sendGesture('pinch', reading.score);
          return;
        }
      }
    },
    [interruptVoice, sendGesture, toggleVoice],
  );

  return (
    <div className={hidden ? 'overlay overlay--hidden' : 'overlay'}>
      <div className="halo" />
      <div className="label">✨ Aether</div>
      <div className="sub">presença ativada · Fase 2</div>
      {voiceState !== 'idle' && <div className="voice-state">{VOICE_LABEL[voiceState]}</div>}
      {voiceError && <div className="voice-error">voz: {voiceError}</div>}
      <CameraDebug onGesture={handleGesture} />
    </div>
  );
}
