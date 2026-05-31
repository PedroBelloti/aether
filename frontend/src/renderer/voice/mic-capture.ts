// Captura do mic no renderer (Web Audio). getUserMedia → AudioContext a 16 kHz
// (o Chromium reamostra) → ScriptProcessorNode (deprecado mas infalível no
// Chromium embarcado; 16 kHz mono é leve) → Float32→Int16 → callback de bytes.
//
// Por que ScriptProcessorNode e não AudioWorklet: o worklet exige carregar um
// módulo isolado, com pegadinhas de bundling no electron-vite (ver ADR §16).
import { float32ToInt16, int16ToBytes } from 'renderer/voice/pcm';

export const INPUT_SAMPLE_RATE = 16_000;
const BUFFER_SIZE = 2048; // ~128 ms a 16 kHz — poucos callbacks, sem glitch

export class MicCapture {
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private processor: ScriptProcessorNode | null = null;

  // onChunk recebe PCM s16le 16 kHz mono cru (pronto pro `audio:chunk`).
  constructor(private readonly onChunk: (chunk: Uint8Array) => void) {}

  async start(): Promise<void> {
    if (this.ctx) return; // já capturando

    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      video: false,
    });

    const ctx = new AudioContext({ sampleRate: INPUT_SAMPLE_RATE });
    this.ctx = ctx;
    await ctx.resume();

    this.source = ctx.createMediaStreamSource(this.stream);
    const processor = ctx.createScriptProcessor(BUFFER_SIZE, 1, 1);
    this.processor = processor;

    processor.onaudioprocess = (e: AudioProcessingEvent): void => {
      const input = e.inputBuffer.getChannelData(0); // Float32 @ 16 kHz
      const int16 = float32ToInt16(input);
      // Cópia: o buffer do socket pode ser reaproveitado; int16 é efêmero aqui.
      this.onChunk(new Uint8Array(int16ToBytes(int16)));
    };

    // ScriptProcessor só dispara conectado ao destino. Não escrevemos no output
    // (fica em silêncio), então o mic NÃO volta pros alto-falantes.
    this.source.connect(processor);
    processor.connect(ctx.destination);
  }

  async stop(): Promise<void> {
    if (this.processor) {
      this.processor.onaudioprocess = null;
      this.processor.disconnect();
      this.processor = null;
    }
    this.source?.disconnect();
    this.source = null;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    if (this.ctx) {
      await this.ctx.close();
      this.ctx = null;
    }
  }

  isActive(): boolean {
    return this.ctx !== null;
  }
}
