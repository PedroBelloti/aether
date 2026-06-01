// Bridge do renderer com o backend: um único SocketClient serve gestos E voz.
// Os eventos `audio:*` são roteados pro WebVoiceController; gestos vão direto.
import { useEffect, useRef, useState } from 'react';

import { SocketClient } from 'client/socket-client';
import type { IClient, IClientHandlers } from 'client/types';
import type { Gesture, VoiceState } from 'shared/types';
import { WebVoiceController } from 'renderer/voice/web-voice-controller';

const BACKEND = { host: '127.0.0.1', port: 8765 };

export interface AetherBridge {
  readonly voiceState: VoiceState;
  readonly voiceError: string | null;
  readonly sendGesture: (gesture: Gesture, confidence: number) => void;
  readonly toggleVoice: () => void;
  readonly interruptVoice: () => void;
}

export function useAether(): AetherBridge {
  const [voiceState, setVoiceState] = useState<VoiceState>('idle');
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const clientRef = useRef<IClient | null>(null);
  const controllerRef = useRef<WebVoiceController | null>(null);

  useEffect(() => {
    let active = true;

    const handlers: IClientHandlers = {
      onConnected: () => {},
      onDisconnected: () => {},
      onResponse: () => {},
      onStatus: () => {},
      onError: () => {},
      onInvalidPayload: () => {},
      // Roteia o canal de voz pro controller.
      onAudioStarted: () => controllerRef.current?.handleAudioStarted(),
      onAudioResponseChunk: (chunk) => controllerRef.current?.handleResponseChunk(chunk),
      onAudioResponseEnd: () => controllerRef.current?.handleResponseEnd(),
      // O overlay não dispara tarefas web (tools só no canal texto/CLI) — nega.
      onConfirmRequest: () => Promise.resolve(false),
    };

    const client = new SocketClient(BACKEND, handlers);
    const controller = new WebVoiceController(
      client,
      (state) => {
        if (active) setVoiceState(state);
      },
      (message) => {
        if (active) setVoiceError(message);
      },
    );
    clientRef.current = client;
    controllerRef.current = controller;

    // Backend fora do ar não derruba a UI — gestos/voz só não chegam.
    client.connect().catch(() => {});

    return () => {
      active = false;
      controller.shutdown();
      client.disconnect();
      clientRef.current = null;
      controllerRef.current = null;
    };
  }, []);

  return {
    voiceState,
    voiceError,
    sendGesture: (gesture, confidence) => clientRef.current?.sendGesture(gesture, confidence),
    toggleVoice: () => controllerRef.current?.toggle(),
    interruptVoice: () => controllerRef.current?.interrupt(),
  };
}
