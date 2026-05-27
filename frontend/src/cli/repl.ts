// REPL: lê linhas do stdin, despacha pra special-commands ou client.

import readline from 'node:readline';

import type { IClient } from 'client/types';
import { userPromptSymbol } from 'cli/ansi';
import type { IFormatter } from 'cli/formatter';
import { handleSpecial } from 'cli/special-commands';

export class Repl {
  private rl: readline.Interface | null = null;

  constructor(
    private readonly client: IClient,
    private readonly formatter: IFormatter,
  ) {}

  start(): Promise<void> {
    const rl = readline.createInterface({
      input: process.stdin,
      output: process.stdout,
      prompt: userPromptSymbol(),
    });
    this.rl = rl;

    return new Promise((resolve) => {
      rl.on('line', (line) => {
        // handleSpecial pode emitir system:query e aguardar resposta; deixamos
        // a Promise rolar em background, fazendo cleanup do prompt no fim.
        this.onLine(line.trim()).catch((err: Error) => {
          this.formatter.displaySystem(`erro inesperado: ${err.message}`);
          this.rl?.prompt();
        });
      });
      rl.on('close', () => {
        this.formatter.displaySystem('encerrando.');
        resolve();
      });
      // Ctrl+C: encerra graciosamente. Readline por padrão ignora SIGINT no
      // prompt — capturamos explicitamente.
      rl.on('SIGINT', () => rl.close());

      rl.prompt();
    });
  }

  stop(): void {
    this.rl?.close();
  }

  private async onLine(line: string): Promise<void> {
    if (line.length === 0) {
      this.rl?.prompt();
      return;
    }

    const result = await handleSpecial(line, {
      formatter: this.formatter,
      client: this.client,
    });

    switch (result.kind) {
      case 'exit':
        this.rl?.close();
        return;
      case 'consumed':
        this.rl?.prompt();
        return;
      case 'unhandled':
        this.client.sendUserMessage(line);
        // Não chama prompt agora — o `aether:status` idle ou `aether:response`
        // imprime sua linha e depois reabrimos o prompt no próximo tick.
        setImmediate(() => this.rl?.prompt());
        return;
    }
  }
}
