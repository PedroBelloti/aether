// Contrato do cliente Socket.IO: callbacks injetados pelo entry point.
// Mantém o cliente desacoplado da camada de display.

import type {
  AetherResponse,
  AetherStatus,
  QueryType,
  SystemError,
  SystemQueryResult,
} from 'shared/types';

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
  // Pedido síncrono de leitura da memória (`:facts`, `:recall <q>`). Resolve
  // com o payload validado; rejeita por timeout, desconexão, system:error
  // explícito do backend, ou validação zod falhando.
  sendSystemQuery(
    type: QueryType,
    params?: Record<string, string>,
    timeoutMs?: number,
  ): Promise<SystemQueryResult>;
}
