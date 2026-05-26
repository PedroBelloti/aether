// Contrato do cliente Socket.IO: callbacks injetados pelo entry point.
// Mantém o cliente desacoplado da camada de display.

import type { AetherResponse, AetherStatus, SystemError } from 'shared/types';

export interface IClientHandlers {
  onConnected: () => void;
  onDisconnected: (reason: string) => void;
  onResponse: (response: AetherResponse) => void;
  onStatus: (status: AetherStatus) => void;
  onError: (error: SystemError) => void;
  // Erro local de validação (payload do backend não bate com schema).
  onInvalidPayload: (event: string, issue: string) => void;
}

export interface IClient {
  connect(): Promise<void>;
  disconnect(): void;
  sendUserMessage(text: string): void;
  isConnected(): boolean;
}
