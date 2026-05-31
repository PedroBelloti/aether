// Gestos da Fase 2 (§14). Os 3 que o mapa de ações cobre.
export type Gesture = 'palm' | 'fist' | 'pinch';

export interface GestureReading {
  readonly gesture: Gesture;
  // Categoria crua do MediaPipe (ex.: 'Open_Palm') ou 'custom' (pinch). Pra debug.
  readonly raw: string;
  readonly score: number;
}
