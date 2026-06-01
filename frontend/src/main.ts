// Entry point do frontend CLI. Composição: instancia client, formatter, repl.

import { z } from 'zod';

import { selectedAudioTools } from 'audio/pipe-audio';
import { VoiceController } from 'audio/voice-controller';
import { SocketClient } from 'client/socket-client';
import type { IClientHandlers } from 'client/types';
import { showCosmicBanner } from 'cli/ansi';
import { ConsoleFormatter } from 'cli/formatter';
import { Repl } from 'cli/repl';

const EnvSchema = z.object({
  BACKEND_HOST: z.string().default('127.0.0.1'),
  BACKEND_PORT: z.coerce.number().int().positive().max(65535).default(8765),
});

async function main(): Promise<void> {
  const env = EnvSchema.parse({
    BACKEND_HOST: process.env['BACKEND_HOST'],
    BACKEND_PORT: process.env['BACKEND_PORT'],
  });

  const formatter = new ConsoleFormatter();

  // Atribuídos após existirem (callbacks só disparam depois da conexão / no turno).
  let controller: VoiceController | null = null;
  let repl: Repl | null = null;

  const handlers: IClientHandlers = {
    onConnected: () => formatter.displaySystem(`conectado em ${env.BACKEND_HOST}:${env.BACKEND_PORT}`),
    onDisconnected: (reason) => formatter.displaySystem(`desconectado (${reason})`),
    onResponse: (response) => formatter.display(response),
    onStatus: (status) => formatter.showStatus(status),
    onError: (error) => formatter.displayError(error),
    onInvalidPayload: (event, issue) =>
      formatter.displayError({ code: 'frontend.payload.invalid', message: `${event}: ${issue}` }),
    onAudioStarted: () => controller?.handleAudioStarted(),
    onAudioResponseChunk: (chunk) => controller?.handleResponseChunk(chunk),
    onAudioResponseEnd: (payload) => {
      controller?.handleResponseEnd();
      formatter.showTranscript(payload);
    },
    // Confirmação de escrita do web agent (Fase 3): mostra a ação e pergunta s/N
    // na REPL. Sem REPL ainda (turno não roda antes do prompt), nega por segurança.
    onConfirmRequest: (payload) =>
      repl ? repl.askConfirm(`Aether quer ${payload.description}. Autorizar?`) : Promise.resolve(false),
  };

  const client = new SocketClient(
    { host: env.BACKEND_HOST, port: env.BACKEND_PORT },
    handlers,
  );

  controller = new VoiceController(client, {
    onStateChange: (state) => formatter.showVoiceState(state),
    onError: (message) => formatter.displayError({ code: 'frontend.audio', message }),
  });

  try {
    await client.connect();
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    formatter.displayError({ code: 'frontend.connect.failed', message });
    process.exitCode = 1;
    return;
  }

  process.stdout.write(showCosmicBanner());
  formatter.displaySystem('Digite uma mensagem ou :help. :exit pra sair.');

  // Só oferecemos voz se houver ferramenta de captura E playback no sistema.
  const tools = selectedAudioTools();
  const voiceAvailable = tools.record !== null && tools.play !== null;
  if (!voiceAvailable) {
    formatter.displaySystem(
      'voz desabilitada: faltam ferramentas de áudio (pw-record/pw-play, parec/pacat ou arecord/aplay).',
    );
  }

  repl = new Repl(
    client,
    formatter,
    // exactOptionalPropertyTypes: omite a chave em vez de passar undefined.
    voiceAvailable ? { onVoiceToggle: () => controller?.toggle() } : {},
  );
  await repl.start();

  client.disconnect();
}

main().catch((err: unknown) => {
  const message = err instanceof Error ? err.stack ?? err.message : String(err);
  process.stderr.write(`erro fatal: ${message}\n`);
  process.exit(1);
});
