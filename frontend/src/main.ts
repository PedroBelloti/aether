// Entry point do frontend CLI. Composição: instancia client, formatter, repl.

import { z } from 'zod';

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

  const handlers: IClientHandlers = {
    onConnected: () => formatter.displaySystem(`conectado em ${env.BACKEND_HOST}:${env.BACKEND_PORT}`),
    onDisconnected: (reason) => formatter.displaySystem(`desconectado (${reason})`),
    onResponse: (response) => formatter.display(response),
    onStatus: (status) => formatter.showStatus(status),
    onError: (error) => formatter.displayError(error),
    onInvalidPayload: (event, issue) =>
      formatter.displayError({ code: 'frontend.payload.invalid', message: `${event}: ${issue}` }),
  };

  const client = new SocketClient(
    { host: env.BACKEND_HOST, port: env.BACKEND_PORT },
    handlers,
  );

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

  const repl = new Repl(client, formatter);
  await repl.start();

  client.disconnect();
}

main().catch((err: unknown) => {
  const message = err instanceof Error ? err.stack ?? err.message : String(err);
  process.stderr.write(`erro fatal: ${message}\n`);
  process.exit(1);
});
