// Conversa de voz contínua no renderer (espelha a VoiceController do CLI, mas
// com Web Audio). Reusa o canal `audio:*` do backend. Meio-duplex: o mic fica
// mudo enquanto a Aether fala (sem feedback). PINCH liga/desliga; FIST corta.
import type { IClient } from 'client/types';
import type { VoiceState } from 'shared/types';
import { MicCapture } from 'renderer/voice/mic-capture';
import { SpeakerPlayback } from 'renderer/voice/speaker-playback';

type State = 'off' | 'connecting' | 'listening' | 'speaking';

// Após um barge-in, ignoramos chunks residuais (já estavam na rede) por esta
// janela. Latência do Gemini é de segundos, então um turno novo nunca cai aqui.
const SUPPRESS_MS = 600;

export class WebVoiceController {
  private state: State = 'off';
  private suppressing = false;
  private suppressTimer: ReturnType<typeof setTimeout> | null = null;
  private readonly mic: MicCapture;
  private readonly speaker: SpeakerPlayback;

  constructor(
    private readonly client: IClient,
    private readonly onState: (state: VoiceState) => void,
    private readonly onError: (message: string) => void,
  ) {
    this.mic = new MicCapture((chunk) => this.onMicChunk(chunk));
    this.speaker = new SpeakerPlayback(() => this.onDrained());
  }

  // PINCH: liga/desliga a conversa.
  toggle(): void {
    if (this.state === 'off') this.enter();
    else this.exit();
  }

  // FIST: corta a fala da Aether agora e descarta resíduos atrasados do backend.
  interrupt(): void {
    if (this.state === 'off') return;
    if (this.state === 'speaking') this.client.interruptAudio();
    this.speaker.interrupt();
    this.beginSuppress();
    if (this.state !== 'connecting') this.setState('listening');
  }

  // --- Callbacks do socket (fiados no useAether) ----------------------------

  handleAudioStarted(): void {
    if (this.state !== 'connecting') return;
    this.mic
      .start()
      .then(() => {
        if (this.state === 'connecting') this.setState('listening');
      })
      .catch((err: unknown) => {
        this.fail(err instanceof Error ? err.message : String(err));
      });
  }

  handleResponseChunk(chunk: Uint8Array): void {
    if (this.state === 'off') return;
    if (this.suppressing) return; // resíduo de turno cortado — ignora
    if (this.state === 'listening') this.setState('speaking');
    this.speaker.write(chunk);
  }

  handleResponseEnd(): void {
    this.clearSuppress();
    if (this.state === 'speaking') this.speaker.end(); // drena → onDrained → listening
  }

  shutdown(): void {
    this.clearSuppress();
    void this.mic.stop();
    void this.speaker.close();
    this.state = 'off';
  }

  // --- Internos -------------------------------------------------------------

  private onMicChunk(chunk: Uint8Array): void {
    // Meio-duplex: só envia ouvindo. Mudo enquanto a Aether fala.
    if (this.state === 'listening') this.client.sendAudioChunk(chunk);
  }

  private onDrained(): void {
    if (this.state === 'speaking') this.setState('listening');
  }

  private enter(): void {
    this.setState('connecting');
    this.client.startAudio();
  }

  private exit(): void {
    if (this.state === 'speaking') this.client.interruptAudio();
    void this.mic.stop();
    this.speaker.interrupt();
    this.clearSuppress();
    this.setState('off');
  }

  private fail(message: string): void {
    void this.mic.stop();
    this.speaker.interrupt();
    this.setState('off');
    this.onError(message);
  }

  private beginSuppress(): void {
    if (this.suppressTimer) clearTimeout(this.suppressTimer);
    this.suppressing = true;
    this.suppressTimer = setTimeout(() => {
      this.suppressing = false;
      this.suppressTimer = null;
    }, SUPPRESS_MS);
  }

  private clearSuppress(): void {
    if (this.suppressTimer) {
      clearTimeout(this.suppressTimer);
      this.suppressTimer = null;
    }
    this.suppressing = false;
  }

  private setState(state: State): void {
    this.state = state;
    if (state === 'connecting') return;
    const visible: VoiceState =
      state === 'off' ? 'idle' : state === 'listening' ? 'recording' : 'speaking';
    this.onState(visible);
  }
}
