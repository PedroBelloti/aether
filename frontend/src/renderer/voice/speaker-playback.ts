// Playback da fala da Aether no renderer (Web Audio). Recebe PCM s16le 24 kHz
// mono e agenda AudioBufferSourceNodes em sequência (streaming suave, sem
// worklet). interrupt() corta tudo na hora (barge-in); end() drena e avisa.
import { bytesToInt16, int16ToFloat32 } from 'renderer/voice/pcm';

export const OUTPUT_SAMPLE_RATE = 24_000;
// Pequeno avanço pra nunca agendar no passado (jitter de rede).
const SCHEDULE_LEAD_SECONDS = 0.05;

export class SpeakerPlayback {
  private ctx: AudioContext | null = null;
  private nextStartTime = 0;
  private readonly sources = new Set<AudioBufferSourceNode>();
  private draining = false;

  // onDrained: a fila terminou de TOCAR após end() (não dispara em interrupt()).
  constructor(private readonly onDrained: () => void) {}

  // Enfileira um chunk (bytes s16le 24 kHz) pra tocar logo após o anterior.
  write(bytes: Uint8Array): void {
    const ctx = this.ensureCtx();
    const float = int16ToFloat32(bytesToInt16(bytes));
    if (float.length === 0) return;

    const buffer = ctx.createBuffer(1, float.length, OUTPUT_SAMPLE_RATE);
    // .set() em vez de copyToChannel: evita a incompatibilidade do genérico
    // Float32Array<ArrayBufferLike> vs <ArrayBuffer> do TS 5.7.
    buffer.getChannelData(0).set(float);

    const src = ctx.createBufferSource();
    src.buffer = buffer;
    src.connect(ctx.destination);

    const start = Math.max(this.nextStartTime, ctx.currentTime + SCHEDULE_LEAD_SECONDS);
    src.start(start);
    this.nextStartTime = start + buffer.duration;

    this.sources.add(src);
    src.onended = () => {
      this.sources.delete(src);
      if (this.draining && this.sources.size === 0) {
        this.draining = false;
        this.onDrained();
      }
    };
  }

  // Fim do turno: deixa a fila drenar; quando o último source terminar, onDrained.
  end(): void {
    if (this.sources.size === 0) {
      this.onDrained();
      return;
    }
    this.draining = true;
  }

  // Barge-in: corta tudo já, descarta a fila e zera o relógio. Sem onDrained.
  interrupt(): void {
    this.draining = false;
    for (const src of this.sources) {
      src.onended = null;
      try {
        src.stop();
      } catch {
        // já parado — ignora
      }
      src.disconnect();
    }
    this.sources.clear();
    this.nextStartTime = 0;
  }

  async close(): Promise<void> {
    this.interrupt();
    if (this.ctx) {
      await this.ctx.close();
      this.ctx = null;
    }
  }

  private ensureCtx(): AudioContext {
    if (!this.ctx) {
      this.ctx = new AudioContext({ sampleRate: OUTPUT_SAMPLE_RATE });
      this.nextStartTime = 0;
    }
    return this.ctx;
  }
}
