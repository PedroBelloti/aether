// Wrapper do socket.io-client. Valida todo payload de entrada com zod antes
// de despachar via callbacks.

import { io, type Socket } from 'socket.io-client';
import { z } from 'zod';

import type { IClient, IClientHandlers } from 'client/types';
import {
  AetherResponseSchema,
  AetherStatusSchema,
  SystemErrorSchema,
  UserMessageSchema,
} from 'shared/schemas';

export interface SocketClientConfig {
  host: string;
  port: number;
}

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
