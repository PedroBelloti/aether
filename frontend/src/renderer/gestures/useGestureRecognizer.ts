// Hook de perceção de gestos: liga a câmera, roda o GestureRecognizer do
// MediaPipe e desenha os landmarks no canvas. Expõe o gesto atual + status.
// É IO puro (detecta o gesto cru); a decisão da ação vai pro backend N1 no 2.2.
import {
  DrawingUtils,
  FilesetResolver,
  GestureRecognizer,
} from '@mediapipe/tasks-vision';
import { useEffect, useRef, useState } from 'react';

import { classifyGesture } from 'renderer/gestures/classify';
import type { GestureReading } from 'renderer/gestures/types';

// Versão casada com o pacote npm (@mediapipe/tasks-vision@0.10.14). wasm e
// modelo vêm de CDN pra não precisar copiar assets no build.
const WASM_BASE = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm';
const MODEL_URL =
  'https://storage.googleapis.com/mediapipe-models/gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task';

// Estabilidade: um gesto só dispara depois de se manter o MESMO por esta janela.
// Filtra o ruído frame-a-frame do MediaPipe (leituras passageiras enquanto a mão
// se move) e dá uma cadência deliberada — "segura o gesto pra valer". Ajuste pra
// gosto: menor = mais responsivo/sensível, maior = mais preciso/lento.
const GESTURE_HOLD_MS = 350;

export type RecognizerStatus = 'loading' | 'ready' | 'error';

export interface GestureRecognizerState {
  readonly status: RecognizerStatus;
  readonly reading: GestureReading | null;
  readonly error: string | null;
}

export function useGestureRecognizer(
  videoRef: React.RefObject<HTMLVideoElement | null>,
  canvasRef: React.RefObject<HTMLCanvasElement | null>,
  onGesture?: (reading: GestureReading | null) => void,
): GestureRecognizerState {
  const [status, setStatus] = useState<RecognizerStatus>('loading');
  const [reading, setReading] = useState<GestureReading | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Última leitura emitida — evita re-render a cada frame (só na transição).
  const lastGesture = useRef<string | null>(null);
  // Gate de estabilidade: candidato atual + desde quando ele aparece sem mudar.
  // Só vira emissão quando se mantém por GESTURE_HOLD_MS.
  const candidate = useRef<string | null>(null);
  const candidateSince = useRef<number>(0);
  // Ref pro callback: mantém o loop estável sem re-rodar o effect a cada render.
  const onGestureRef = useRef(onGesture);
  onGestureRef.current = onGesture;

  useEffect(() => {
    let cancelled = false;
    let raf = 0;
    let recognizer: GestureRecognizer | null = null;
    let stream: MediaStream | null = null;
    let lastVideoTime = -1;

    async function init(): Promise<void> {
      try {
        const vision = await FilesetResolver.forVisionTasks(WASM_BASE);
        recognizer = await GestureRecognizer.createFromOptions(vision, {
          baseOptions: { modelAssetPath: MODEL_URL, delegate: 'GPU' },
          runningMode: 'VIDEO',
          numHands: 1,
        });
        if (cancelled) return;

        stream = await navigator.mediaDevices.getUserMedia({
          video: { width: 320, height: 240 },
          audio: false,
        });
        const video = videoRef.current;
        const canvas = canvasRef.current;
        if (cancelled || !video || !canvas) return;

        video.srcObject = stream;
        await video.play();
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;
        const draw = new DrawingUtils(ctx);
        setStatus('ready');

        const loop = (): void => {
          if (cancelled) return;
          const v = videoRef.current;
          if (v && recognizer && v.readyState >= 2 && v.currentTime !== lastVideoTime) {
            lastVideoTime = v.currentTime;
            const result = recognizer.recognizeForVideo(v, performance.now());

            ctx.clearRect(0, 0, canvas.width, canvas.height);
            const lm = result.landmarks[0];
            if (lm) {
              draw.drawConnectors(lm, GestureRecognizer.HAND_CONNECTIONS, {
                color: '#a636cc',
                lineWidth: 2,
              });
              draw.drawLandmarks(lm, { color: '#ff46a3', radius: 2 });
            }

            const next = classifyGesture(result);
            const key = next?.gesture ?? null;
            const now = performance.now();
            // Reinicia o relógio do candidato sempre que a classificação muda —
            // flicker (fist→palm→fist) nunca acumula tempo suficiente.
            if (key !== candidate.current) {
              candidate.current = key;
              candidateSince.current = now;
            }
            // Só emite quando o candidato difere do último emitido E se manteve
            // estável pela janela de hold. Dá a cadência e mata as leituras espúrias.
            if (key !== lastGesture.current && now - candidateSince.current >= GESTURE_HOLD_MS) {
              lastGesture.current = key;
              setReading(next);
              onGestureRef.current?.(next);
            }
          }
          raf = requestAnimationFrame(loop);
        };
        raf = requestAnimationFrame(loop);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : String(err));
          setStatus('error');
        }
      }
    }

    void init();

    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      stream?.getTracks().forEach((t) => t.stop());
      recognizer?.close();
    };
  }, [videoRef, canvasRef]);

  return { status, reading, error };
}
