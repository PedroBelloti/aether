// Camada de display do REPL. Sem lógica de negócio: só escreve no stdout.

import {
  aetherLabel,
  aetherText,
  errorTag,
  hint,
  statusDim,
  userPromptSymbol,
  voiceEnded,
  voiceRecording,
  voiceSpeaking,
} from 'cli/ansi';
import type {
  AetherResponse,
  AetherStatus,
  AudioResponseEnd,
  SystemError,
  VoiceState,
} from 'shared/types';

export interface IFormatter {
  display(response: AetherResponse): void;
  showStatus(status: AetherStatus): void;
  displayError(error: SystemError): void;
  displaySystem(text: string): void;
  showVoiceState(state: VoiceState): void;
  showTranscript(payload: AudioResponseEnd): void;
}

export class ConsoleFormatter implements IFormatter {
  display(response: AetherResponse): void {
    process.stdout.write(`${aetherLabel()}: ${aetherText(response.text)}\n`);
  }

  showStatus(status: AetherStatus): void {
    // Slice 0 imprime status como linha — futuro pode virar spinner.
    if (status.status === 'idle') return;
    process.stdout.write(`${statusDim(status.status)}\n`);
  }

  displayError(error: SystemError): void {
    process.stdout.write(`${errorTag(error.code)} ${error.message}\n`);
  }

  displaySystem(text: string): void {
    process.stdout.write(`${hint(text)}\n`);
  }

  showVoiceState(state: VoiceState): void {
    switch (state) {
      case 'recording':
        process.stdout.write(`${voiceRecording()}\n`);
        return;
      case 'speaking':
        process.stdout.write(`${voiceSpeaking()}\n`);
        return;
      case 'idle':
        // Idle só é emitido ao encerrar a conversa (o estado inicial não emite).
        process.stdout.write(`${voiceEnded()}\n`);
        return;
    }
  }

  showTranscript(payload: AudioResponseEnd): void {
    // Transcript é opcional — o backend pode não mandar. Exibimos o que vier.
    if (payload.transcript_in) {
      process.stdout.write(`${userPromptSymbol()}${payload.transcript_in}\n`);
    }
    if (payload.transcript_out) {
      process.stdout.write(`${aetherLabel()}: ${aetherText(payload.transcript_out)}\n`);
    }
  }
}
