// Widget discreto de debug: miniatura da câmera com landmarks + gesto atual.
// Fica escondido por padrão (overlay limpo); `visible` liga em debug. O vídeo/canvas
// NUNCA desmontam — são a fonte dos frames pro GestureRecognizer; esconder é só opacity.
import { useRef } from 'react';
import type { JSX } from 'react';

import { useGestureRecognizer } from 'renderer/gestures/useGestureRecognizer';
import type { GestureReading } from 'renderer/gestures/types';

const STATUS_LABEL: Record<string, string> = {
  loading: 'carregando…',
  ready: 'câmera ok',
  error: 'erro',
};

export interface CameraDebugProps {
  // Disparado na transição de gesto (App fia pra ação: backend / overlay).
  readonly onGesture?: (reading: GestureReading | null) => void;
  // Mostra a miniatura+landmarks. Default escondido (mas a câmera segue rodando).
  readonly visible?: boolean;
}

export function CameraDebug({ onGesture, visible = false }: CameraDebugProps): JSX.Element {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const { status, reading, error } = useGestureRecognizer(videoRef, canvasRef, onGesture);

  return (
    <div className={visible ? 'cam-debug' : 'cam-debug cam-debug--hidden'}>
      <div className="cam-frame">
        <video ref={videoRef} muted playsInline />
        <canvas ref={canvasRef} />
      </div>
      <div className="cam-meta">
        <span className={`cam-status cam-status--${status}`}>
          {error ?? STATUS_LABEL[status]}
        </span>
        <span className="cam-gesture">
          {reading ? `${reading.gesture} · ${(reading.score * 100).toFixed(0)}%` : '—'}
        </span>
      </div>
    </div>
  );
}
