// Contrato do cliente Socket.IO: callbacks injetados pelo entry point.
// Mantém o cliente desacoplado da camada de display.

import type {
  AetherResponse,
  AetherStatus,
  AudioResponseEnd,
  Gesture,
  QueryType,
  SystemError,
  SystemQueryResult,
  WebConfirmRequest,
} from 'shared/types';

export interface IClientHandlers {
  onConnected: () => void;
  onDisconnected: (reason: string) => void;
  onResponse: (response: AetherResponse) => void;
  onStatus: (status: AetherStatus) => void;
  onError: (error: SystemError) => void;
  // Erro local de validação (payload do backend não bate com schema).
  onInvalidPayload: (event: string, issue: string) => void;
  // Canal de voz (Fase 1). Backend confirmou que o WS Gemini Live abriu.
  onAudioStarted: () => void;
  // Chunk de áudio cru da resposta da Aether (PCM s16le 24 kHz mono).
  onAudioResponseChunk: (chunk: Uint8Array) => void;
  // Turno de fala da Aether terminou — carrega transcript e latência.
  onAudioResponseEnd: (payload: AudioResponseEnd) => void;
  // Fase 3 — backend pede OK pra uma ação de escrita do web agent. Resolve com
  // a decisão (true=autoriza); o cliente emite o `web:confirm_response`.
  onConfirmRequest: (payload: WebConfirmRequest) => Promise<boolean>;
}

export interface IClient {
  connect(): Promise<void>;
  disconnect(): void;
  sendUserMessage(text: string): void;
  isConnected(): boolean;
  // Abre o canal de voz: emite `audio:start` (WS Gemini Live lazy no backend).
  // O cliente só deve emitir chunks depois do callback `onAudioStarted`.
  startAudio(sampleRate?: number, channels?: number): void;
  // Empurra um bloco de PCM s16le 16 kHz mono cru pro backend (`audio:chunk`).
  sendAudioChunk(chunk: Uint8Array): void;
  // Barge-in: usuário falou por cima da Aether (`audio:interrupt`).
  interruptAudio(): void;
  // Emite um gesto detectado (Fase 2) — o backend roteia no N1 (`gesture:detected`).
  sendGesture(gesture: Gesture, confidence?: number): void;
  // Pedido síncrono de leitura da memória (`:facts`, `:recall <q>`). Resolve
  // com o payload validado; rejeita por timeout, desconexão, system:error
  // explícito do backend, ou validação zod falhando.
  sendSystemQuery(
    type: QueryType,
    params?: Record<string, string>,
    timeoutMs?: number,
  ): Promise<SystemQueryResult>;
}
