// Traduz a saída do MediaPipe pros 3 gestos da Aether. Função pura: facilita
// testar e mantém a perceção (IO) separada da decisão (que vai pro N1 no 2.2).
import type { GestureRecognizerResult, NormalizedLandmark } from '@mediapipe/tasks-vision';

import type { GestureReading } from 'renderer/gestures/types';

// Índices dos landmarks da mão (MediaPipe Hand).
const WRIST = 0;
const THUMB_TIP = 4;
const INDEX_TIP = 8;
const MIDDLE_MCP = 9;

// Distância euclidiana 2D entre dois landmarks normalizados.
function dist(a: NormalizedLandmark, b: NormalizedLandmark): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

// Pinch não é gesto built-in: proximidade polegar(4)↔indicador(8), normalizada
// pelo tamanho da mão (wrist 0 ↔ middle_mcp 9) pra robustez à distância da câmera.
function isPinch(lm: readonly NormalizedLandmark[]): boolean {
  const handSize = dist(lm[WRIST]!, lm[MIDDLE_MCP]!) || 1e-6;
  return dist(lm[THUMB_TIP]!, lm[INDEX_TIP]!) / handSize < 0.4;
}

export function classifyGesture(result: GestureRecognizerResult): GestureReading | null {
  const lm = result.landmarks[0];
  if (!lm || lm.length < 21) return null;

  const g = result.gestures[0]?.[0];

  // Punho nativo tem prioridade: o Closed_Fist do MediaPipe é robusto, e checá-lo
  // antes do isPinch impede que um punho (polegar e indicador também próximos)
  // seja lido como pinça.
  if (g?.categoryName === 'Closed_Fist') {
    return { gesture: 'fist', raw: g.categoryName, score: g.score };
  }

  // Pinch: proximidade polegar↔indicador (não é gesto built-in).
  if (isPinch(lm)) return { gesture: 'pinch', raw: 'custom', score: 1 };

  if (g?.categoryName === 'Open_Palm') {
    return { gesture: 'palm', raw: g.categoryName, score: g.score };
  }
  return null;
}
