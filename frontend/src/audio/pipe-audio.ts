// I/O de áudio do CLI via shell-out PipeWire (ARCHITECTURE §6.8). Encapsula o
// ciclo de vida dos processos nativos: nenhum binding nativo, mesmo padrão que
// o SystemControl do backend usa pra wmctrl/kioclient5.
//
// Captura  (mic → backend):   PCM s16le 16 kHz mono no stdout de pw-record.
// Playback (backend → alto-falante): PCM s16le 24 kHz mono no stdin de pw-play.
//
// Sample rates são os nativos do Gemini Live — o cliente não reamostra, só
// transporta bytes.

import { spawn, type ChildProcess } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';

// Sample rates nativos do Gemini Live (§6.8). Defaults; o caller pode sobrescrever.
export const INPUT_SAMPLE_RATE = 16_000;
export const OUTPUT_SAMPLE_RATE = 24_000;
export const CHANNELS = 1;

// Nenhuma ferramenta de áudio disponível no PATH — captura ou playback impossível.
export class AudioUnavailableError extends Error {
  constructor(kind: 'captura' | 'playback', tried: readonly string[]) {
    super(
      `Sem ferramenta de ${kind} disponível. Tentei: ${tried.join(', ')}. ` +
        'Instale pipewire-utils (pw-record/pw-play), pulseaudio-utils (parec/pacat) ou alsa-utils (arecord/aplay).',
    );
    this.name = 'AudioUnavailableError';
  }
}

interface ToolSpec {
  readonly bin: string;
  // Constrói os argumentos pra um dado rate/canais. PCM raw s16le no stdio.
  readonly buildArgs: (rate: number, channels: number) => string[];
}

// Ordem de preferência: PipeWire nativo → PulseAudio → ALSA. Cada um produz/
// consome PCM s16le cru no stdout/stdin (sem header WAV).
const RECORD_TOOLS: readonly ToolSpec[] = [
  {
    bin: 'pw-record',
    buildArgs: (r, c) => [`--rate=${r}`, `--channels=${c}`, '--format=s16', '--raw', '-'],
  },
  {
    bin: 'parec',
    buildArgs: (r, c) => ['--record', '--raw', `--rate=${r}`, `--channels=${c}`, '--format=s16le'],
  },
  {
    bin: 'arecord',
    buildArgs: (r, c) => ['-q', '-t', 'raw', '-f', 'S16_LE', `-r`, `${r}`, '-c', `${c}`],
  },
];

const PLAY_TOOLS: readonly ToolSpec[] = [
  {
    bin: 'pw-play',
    buildArgs: (r, c) => [`--rate=${r}`, `--channels=${c}`, '--format=s16', '--raw', '-'],
  },
  {
    bin: 'pacat',
    buildArgs: (r, c) => ['--playback', '--raw', `--rate=${r}`, `--channels=${c}`, '--format=s16le'],
  },
  {
    bin: 'aplay',
    buildArgs: (r, c) => ['-q', '-t', 'raw', '-f', 'S16_LE', `-r`, `${r}`, '-c', `${c}`],
  },
];

// Resolve um binário no PATH sem executá-lo (evita custo de spawn na detecção).
function findInPath(bin: string): boolean {
  const dirs = (process.env['PATH'] ?? '').split(path.delimiter);
  return dirs.some((dir) => dir.length > 0 && existsSync(path.join(dir, bin)));
}

function selectTool(candidates: readonly ToolSpec[], kind: 'captura' | 'playback'): ToolSpec {
  const found = candidates.find((spec) => findInPath(spec.bin));
  if (!found) {
    throw new AudioUnavailableError(
      kind,
      candidates.map((spec) => spec.bin),
    );
  }
  return found;
}

// Diagnóstico pro startup do CLI: quais binários seriam usados (ou null).
export function selectedAudioTools(): { record: string | null; play: string | null } {
  return {
    record: RECORD_TOOLS.find((s) => findInPath(s.bin))?.bin ?? null,
    play: PLAY_TOOLS.find((s) => findInPath(s.bin))?.bin ?? null,
  };
}

export interface MicRecorderOptions {
  // Disparado a cada bloco de PCM cru lido do mic. Forwarding é O(1): o stream
  // do stdout já chega em chunks pelo event loop, não bloqueamos aqui.
  readonly onChunk: (chunk: Buffer) => void;
  readonly onError?: (err: Error) => void;
  readonly sampleRate?: number;
  readonly channels?: number;
}

// Gerencia o processo de captura. start() liga o mic; stop() mata o processo.
export class MicRecorder {
  private proc: ChildProcess | null = null;
  // stop() pediu o encerramento — pw-record às vezes captura o SIGTERM e sai
  // com código 1 em vez de morrer pelo sinal, então não dá pra confiar só no
  // `signal` pra distinguir parada normal de falha.
  private stopping = false;
  private readonly sampleRate: number;
  private readonly channels: number;

  constructor(private readonly opts: MicRecorderOptions) {
    this.sampleRate = opts.sampleRate ?? INPUT_SAMPLE_RATE;
    this.channels = opts.channels ?? CHANNELS;
  }

  start(): void {
    if (this.proc) return; // já gravando — idempotente

    this.stopping = false;
    const tool = selectTool(RECORD_TOOLS, 'captura');
    const proc = spawn(tool.bin, tool.buildArgs(this.sampleRate, this.channels), {
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    this.proc = proc;

    proc.stdout?.on('data', (chunk: Buffer) => this.opts.onChunk(chunk));

    // stderr só interessa se o processo morrer com erro — acumulamos pra mensagem.
    let stderr = '';
    proc.stderr?.on('data', (d: Buffer) => {
      stderr += d.toString();
    });

    proc.on('error', (err: Error) => {
      this.proc = null;
      this.opts.onError?.(err);
    });

    proc.on('exit', (code) => {
      // Parada pedida por stop() nunca é erro, independente do código de saída.
      // Só reportamos saída anômala quando NÃO pedimos pra parar (ex.: device
      // ocupado, desconexão do mic).
      const requested = this.stopping;
      if (this.proc === proc) this.proc = null;
      if (!requested && code !== 0 && code !== null) {
        this.opts.onError?.(new Error(`${tool.bin} saiu com código ${code}: ${stderr.trim()}`));
      }
    });
  }

  stop(): void {
    if (!this.proc) return;
    const proc = this.proc;
    this.stopping = true;
    this.proc = null;
    proc.stdout?.removeAllListeners('data');
    proc.kill('SIGTERM');
  }

  isActive(): boolean {
    return this.proc !== null;
  }
}

export interface SpeakerPlayerOptions {
  readonly onError?: (err: Error) => void;
  // Disparado quando o player drena e sai naturalmente após end() — ou seja, a
  // fala terminou de TOCAR (não só de chegar). Usado pra half-duplex: o mic só
  // reabre aqui. Não dispara em destroy() (corte por barge-in/saída).
  readonly onPlaybackEnd?: () => void;
  readonly sampleRate?: number;
  readonly channels?: number;
}

// Reproduz a fala da Aether em streaming. O processo é lazy: nasce no primeiro
// write() de um turno e morre no end() (drenagem natural) ou destroy() (corte
// imediato, ex.: barge-in). Evita processo zumbi entre turnos.
export class SpeakerPlayer {
  private proc: ChildProcess | null = null;
  // destroy() (barge-in/saída) não deve disparar onPlaybackEnd; só a drenagem
  // natural após end() dispara.
  private killed = false;
  private readonly sampleRate: number;
  private readonly channels: number;

  constructor(private readonly opts: SpeakerPlayerOptions = {}) {
    this.sampleRate = opts.sampleRate ?? OUTPUT_SAMPLE_RATE;
    this.channels = opts.channels ?? CHANNELS;
  }

  // Escreve um chunk no player, spawnando-o sob demanda. Backpressure: como a
  // fonte são eventos de socket (não pausáveis), só escrevemos; o buffer de
  // stdin do kernel absorve a folga normal de um turno de fala.
  write(chunk: Uint8Array): void {
    const proc = this.proc ?? this.spawnPlayer();
    if (!proc.stdin || proc.stdin.destroyed) return;
    proc.stdin.write(chunk);
  }

  // Fim do turno: fecha o stdin pra que o player drene o que falta e saia sozinho.
  end(): void {
    if (!this.proc?.stdin || this.proc.stdin.destroyed) return;
    this.proc.stdin.end();
  }

  // Corte imediato (barge-in): mata o processo na hora, descartando o buffer.
  destroy(): void {
    if (!this.proc) return;
    const proc = this.proc;
    this.killed = true;
    this.proc = null;
    proc.stdin?.destroy();
    proc.kill('SIGKILL');
  }

  isPlaying(): boolean {
    return this.proc !== null;
  }

  private spawnPlayer(): ChildProcess {
    this.killed = false;
    const tool = selectTool(PLAY_TOOLS, 'playback');
    const proc = spawn(tool.bin, tool.buildArgs(this.sampleRate, this.channels), {
      stdio: ['pipe', 'ignore', 'pipe'],
    });
    this.proc = proc;

    let stderr = '';
    proc.stderr?.on('data', (d: Buffer) => {
      stderr += d.toString();
    });

    // EPIPE acontece se o processo morre enquanto escrevemos — silenciamos, o
    // 'exit' abaixo já reporta a causa real.
    proc.stdin?.on('error', () => {});

    proc.on('error', (err: Error) => {
      if (this.proc === proc) this.proc = null;
      this.opts.onError?.(err);
    });

    proc.on('exit', (code) => {
      if (this.proc === proc) this.proc = null;
      if (this.killed) {
        // Corte por destroy() — sem callback de fim de playback.
        this.killed = false;
        return;
      }
      if (code !== 0 && code !== null) {
        this.opts.onError?.(new Error(`${tool.bin} saiu com código ${code}: ${stderr.trim()}`));
      }
      // Drenagem natural: a fala terminou de tocar. Libera o mic.
      this.opts.onPlaybackEnd?.();
    });

    return proc;
  }
}
