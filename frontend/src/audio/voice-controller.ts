// Controla o canal de voz como uma CONVERSA CONTÍNUA, não push-to-talk por
// turno. O Gemini Live faz detecção de fala (VAD) server-side: basta manter o
// mic aberto e ele cuida da vez de falar. O backend mantém a sessão viva e
// escuta turno após turno (idle 300s).
//
// Toggle (Ctrl+Space ou :voice):
//   off → abre canal, espera audio:started, abre o mic e mantém aberto
//   qualquer estado ativo → encerra a conversa (fecha mic e corta playback)
//
// Entre turnos o mic NUNCA fecha: você fala, ela responde, você fala de novo,
// sem reapertar nada. Requer headset (senão a fala da Aether volta pro mic).

import { MicRecorder, SpeakerPlayer } from 'audio/pipe-audio';
import type { IClient } from 'client/types';
import type { VoiceState } from 'shared/types';

// Estados internos. 'connecting' é o intervalo entre audio:start e audio:started.
type InternalState = 'off' | 'connecting' | 'listening' | 'speaking';

export interface VoiceControllerOptions {
  // Notifica mudança de estado pro CLI desenhar o indicador.
  readonly onStateChange: (state: VoiceState) => void;
  // Erro de I/O de áudio (device ausente/ocupado) — o CLI exibe.
  readonly onError: (message: string) => void;
}

export class VoiceController {
  private state: InternalState = 'off';
  private readonly recorder: MicRecorder;
  private readonly player: SpeakerPlayer;

  constructor(
    private readonly client: IClient,
    private readonly opts: VoiceControllerOptions,
  ) {
    this.recorder = new MicRecorder({
      onChunk: (chunk) => {
        // Half-duplex: só mandamos áudio quando estamos OUVINDO. Enquanto a
        // Aether fala (ou conecta), descartamos o mic — senão a voz dela volta
        // pro Gemini, o VAD acha que é o usuário e ela se interrompe em loop.
        if (this.state !== 'listening') return;
        this.client.sendAudioChunk(chunk);
      },
      onError: (err) => this.fail(err.message),
    });
    this.player = new SpeakerPlayer({
      onError: (err) => this.opts.onError(err.message),
      // O mic só reabre quando a fala TERMINOU DE TOCAR, não quando o último
      // chunk chegou — evita captar o rabo do áudio dela.
      onPlaybackEnd: () => this.onPlaybackDrained(),
    });
  }

  // Acionado pelo Ctrl+Space e pelo :voice. Liga/desliga a conversa.
  toggle(): void {
    if (this.state === 'off') {
      this.enterConversation();
    } else {
      this.exitConversation();
    }
  }

  // --- Callbacks vindos do socket (fiados no main.ts) -----------------------

  // Backend confirmou que o WS Gemini Live abriu: agora é seguro emitir chunks.
  handleAudioStarted(): void {
    if (this.state !== 'connecting') return;
    try {
      this.recorder.start();
    } catch (err) {
      this.fail(err instanceof Error ? err.message : String(err));
      return;
    }
    this.setState('listening');
  }

  handleResponseChunk(chunk: Uint8Array): void {
    // Resposta da Aether só faz sentido com a conversa ativa.
    if (this.state === 'off') return;
    if (this.state === 'listening') this.setState('speaking');
    this.player.write(chunk);
  }

  handleResponseEnd(): void {
    // Fim do turno: drena o player. NÃO reabrimos o mic aqui — esperamos o
    // playback terminar de tocar (onPlaybackDrained) pra não captar o rabo da
    // fala. Se nenhum áudio chegou (não entrou em 'speaking'), seguimos ouvindo.
    if (this.state === 'speaking') {
      this.player.end();
    }
  }

  // Playback drenou de fato: agora é seguro reabrir o mic pro próximo turno.
  private onPlaybackDrained(): void {
    if (this.state === 'speaking') this.setState('listening');
  }

  // --- Internos -------------------------------------------------------------

  private enterConversation(): void {
    this.setState('connecting');
    this.client.startAudio();
  }

  private exitConversation(): void {
    // Se a Aether está falando, corta a fala dela no backend também.
    if (this.state === 'speaking') this.client.interruptAudio();
    this.recorder.stop();
    this.player.destroy();
    this.setState('off');
  }

  private fail(message: string): void {
    this.recorder.stop();
    this.player.destroy();
    this.setState('off');
    this.opts.onError(message);
  }

  // 'connecting' é interno; o CLI vê idle/recording/speaking.
  private setState(state: InternalState): void {
    this.state = state;
    if (state === 'connecting') return;
    const visible: VoiceState =
      state === 'off' ? 'idle' : state === 'listening' ? 'recording' : 'speaking';
    this.opts.onStateChange(visible);
  }
}
