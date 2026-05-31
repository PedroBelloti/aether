// Conecta o renderer ao backend reusando o SocketClient da Fase 0/1. No 2.2 só
// emite gestos; os métodos de áudio (Buffer) ficam dormentes até o 2.3.
import { useEffect, useState } from 'react';

import { SocketClient } from 'client/socket-client';
import type { IClient, IClientHandlers } from 'client/types';

// O renderer não exibe nada do socket (sem CLI); handlers são no-op.
const NOOP_HANDLERS: IClientHandlers = {
  onConnected: () => {},
  onDisconnected: () => {},
  onResponse: () => {},
  onStatus: () => {},
  onError: () => {},
  onInvalidPayload: () => {},
  onAudioStarted: () => {},
  onAudioResponseChunk: () => {},
  onAudioResponseEnd: () => {},
};

const BACKEND = { host: '127.0.0.1', port: 8765 };

// Devolve o client após conectar (null enquanto conecta / se falhar).
export function useBackendClient(): IClient | null {
  const [client, setClient] = useState<IClient | null>(null);

  useEffect(() => {
    const c = new SocketClient(BACKEND, NOOP_HANDLERS);
    let active = true;
    c.connect()
      .then(() => {
        if (active) setClient(c);
      })
      .catch(() => {
        // Backend fora do ar — gestos simplesmente não chegam; sem crashar a UI.
      });
    return () => {
      active = false;
      c.disconnect();
    };
  }, []);

  return client;
}
