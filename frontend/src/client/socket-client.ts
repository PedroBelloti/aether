// Wrapper do socket.io-client. Valida todo payload de entrada com zod antes
// de despachar via callbacks.

import { io, type Socket } from 'socket.io-client';
import { z } from 'zod';

import type { IClient, IClientHandlers } from 'client/types';
import {
  AetherResponseSchema,
  AetherStatusSchema,
  AudioResponseEndSchema,
  AudioStartSchema,
  GestureDetectedSchema,
  SystemErrorSchema,
  SystemQueryResultSchema,
  SystemQuerySchema,
  UserMessageSchema,
  WebConfirmRequestSchema,
} from 'shared/schemas';
import type { Gesture, QueryType, SystemQueryResult } from 'shared/types';

export interface SocketClientConfig {
  host: string;
  port: number;
}

const DEFAULT_QUERY_TIMEOUT_MS = 5_000;

export class SocketClient implements IClient {
  private readonly url: string;
  private socket: Socket | null = null;

  constructor(
    config: SocketClientConfig,
    private readonly handlers: IClientHandlers,
  ) {
    this.url = `http://${config.host}:${config.port}`;
  }

  connect(): Promise<void> {
    if (this.socket) return Promise.resolve();

    const socket = io(this.url, {
      path: '/socket.io',
      transports: ['websocket'],
      reconnection: true,
      reconnectionDelay: 500,
      reconnectionDelayMax: 5_000,
    });
    this.socket = socket;

    socket.on('connect', () => this.handlers.onConnected());
    socket.on('disconnect', (reason: string) => this.handlers.onDisconnected(reason));

    socket.on('aether:response', (data: unknown) => {
      this.parseAndDispatch('aether:response', data, AetherResponseSchema, this.handlers.onResponse);
    });

    socket.on('aether:status', (data: unknown) => {
      this.parseAndDispatch('aether:status', data, AetherStatusSchema, this.handlers.onStatus);
    });

    socket.on('system:error', (data: unknown) => {
      this.parseAndDispatch('system:error', data, SystemErrorSchema, this.handlers.onError);
    });

    // Canal de voz (Fase 1) ---------------------------------------------------

    socket.on('audio:started', () => this.handlers.onAudioStarted());

    socket.on('audio:response_chunk', (data: unknown) => {
      // Chunk binário cru — não passa por zod. Normalizamos pra Uint8Array sem
      // tocar no global `Buffer` (que não existe no renderer Electron). O Buffer
      // do Node É um Uint8Array, então `instanceof Uint8Array` cobre os dois.
      const chunk = toUint8Array(data);
      if (chunk) {
        this.handlers.onAudioResponseChunk(chunk);
        return;
      }
      this.handlers.onInvalidPayload('audio:response_chunk', 'chunk não-binário');
    });

    socket.on('audio:response_end', (data: unknown) => {
      this.parseAndDispatch(
        'audio:response_end',
        data,
        AudioResponseEndSchema,
        this.handlers.onAudioResponseEnd,
      );
    });

    // Web agent (Fase 3): pedido de confirmação de escrita. Pergunta ao usuário
    // (via handler) e devolve a decisão casada por request_id. Em qualquer erro
    // de payload, nega por segurança.
    socket.on('web:confirm_request', (data: unknown) => {
      const parsed = WebConfirmRequestSchema.safeParse(data);
      if (!parsed.success) {
        this.handlers.onInvalidPayload('web:confirm_request', parsed.error.message);
        return;
      }
      void this.handlers
        .onConfirmRequest(parsed.data)
        .then((approved) => {
          socket.emit('web:confirm_response', {
            request_id: parsed.data.request_id,
            approved,
          });
        })
        .catch(() => {
          socket.emit('web:confirm_response', {
            request_id: parsed.data.request_id,
            approved: false,
          });
        });
    });

    return new Promise((resolve, reject) => {
      const onceConnect = (): void => {
        socket.off('connect_error', onceError);
        resolve();
      };
      const onceError = (err: Error): void => {
        socket.off('connect', onceConnect);
        reject(err);
      };
      socket.once('connect', onceConnect);
      socket.once('connect_error', onceError);
    });
  }

  disconnect(): void {
    if (!this.socket) return;
    this.socket.removeAllListeners();
    this.socket.disconnect();
    this.socket = null;
  }

  sendUserMessage(text: string): void {
    if (!this.socket?.connected) {
      this.handlers.onInvalidPayload('user:message', 'socket desconectado');
      return;
    }
    const payload = UserMessageSchema.parse({ text });
    this.socket.emit('user:message', payload);
  }

  startAudio(sampleRate?: number, channels?: number): void {
    if (!this.socket?.connected) {
      this.handlers.onInvalidPayload('audio:start', 'socket desconectado');
      return;
    }
    // Zod aplica os defaults (16 kHz mono) quando os args vêm undefined.
    const payload = AudioStartSchema.parse({ sample_rate: sampleRate, channels });
    this.socket.emit('audio:start', payload);
  }

  sendAudioChunk(chunk: Uint8Array): void {
    // Bytes crus — sem envelope JSON, sem zod. socket.io-client serializa
    // Uint8Array/Buffer como binário. Silencioso se desconectado: a captura
    // pode adiantar um chunk durante uma reconexão e não vale derrubar nada.
    if (!this.socket?.connected) return;
    this.socket.emit('audio:chunk', chunk);
  }

  interruptAudio(): void {
    if (!this.socket?.connected) return;
    this.socket.emit('audio:interrupt', {});
  }

  sendGesture(gesture: Gesture, confidence = 1): void {
    if (!this.socket?.connected) return;
    const payload = GestureDetectedSchema.parse({ gesture, confidence });
    this.socket.emit('gesture:detected', payload);
  }

  sendSystemQuery(
    type: QueryType,
    params: Record<string, string> = {},
    timeoutMs: number = DEFAULT_QUERY_TIMEOUT_MS,
  ): Promise<SystemQueryResult> {
    if (!this.socket?.connected) {
      return Promise.reject(new Error('socket desconectado'));
    }
    const socket = this.socket;
    const payload = SystemQuerySchema.parse({ type, params });

    return new Promise<SystemQueryResult>((resolve, reject) => {
      // Listener-per-call: o REPL atual chama serial, então não há overlap.
      // Filtramos por `type` no envelope pra ignorar resultados de outro tipo
      // caso o backend emita em paralelo no futuro.
      const onResult = (data: unknown): void => {
        const parsed = SystemQueryResultSchema.safeParse(data);
        if (!parsed.success) {
          return; // payload corrompido — segue esperando o real
        }
        if (parsed.data.type !== type) {
          return; // resultado de outra query — ignora
        }
        cleanup();
        resolve(parsed.data);
      };
      const onError = (data: unknown): void => {
        const parsed = SystemErrorSchema.safeParse(data);
        cleanup();
        reject(
          new Error(
            parsed.success
              ? `${parsed.data.code}: ${parsed.data.message}`
              : 'erro de payload no system:error',
          ),
        );
      };
      const timer = setTimeout(() => {
        cleanup();
        reject(new Error(`timeout aguardando system:query_result (${timeoutMs}ms)`));
      }, timeoutMs);
      const cleanup = (): void => {
        clearTimeout(timer);
        socket.off('system:query_result', onResult);
        socket.off('system:error', onError);
      };

      socket.on('system:query_result', onResult);
      socket.on('system:error', onError);
      socket.emit('system:query', payload);
    });
  }

  isConnected(): boolean {
    return this.socket?.connected ?? false;
  }

  // `S extends z.ZodTypeAny` permite schemas com `.default()` (input/output
  // assimétricos), inferindo o output via `z.output<S>`.
  private parseAndDispatch<S extends z.ZodTypeAny>(
    event: string,
    data: unknown,
    schema: S,
    handler: (value: z.output<S>) => void,
  ): void {
    const parsed = schema.safeParse(data);
    if (!parsed.success) {
      this.handlers.onInvalidPayload(event, parsed.error.message);
      return;
    }
    handler(parsed.data);
  }
}

// Normaliza o que o socket.io entrega como binário (Buffer no Node, ArrayBuffer
// ou TypedArray no browser) num Uint8Array, sem referenciar o global `Buffer`.
function toUint8Array(data: unknown): Uint8Array | null {
  if (data instanceof Uint8Array) return data; // cobre Buffer do Node também
  if (data instanceof ArrayBuffer) return new Uint8Array(data);
  if (ArrayBuffer.isView(data)) {
    return new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
  }
  return null;
}
