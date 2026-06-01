// REPL: lê linhas do stdin, despacha pra special-commands ou client.

import readline from 'node:readline';

import type { IClient } from 'client/types';
import { userPromptSymbol, voiceHint } from 'cli/ansi';
import type { IFormatter } from 'cli/formatter';
import { installKeybindings } from 'cli/keybindings';
import { handleSpecial } from 'cli/special-commands';

export interface ReplOptions {
  // Toggle do push-to-talk. Ligado tanto ao Ctrl+Space quanto ao :voice.
  // Ausente quando a sessão não tem canal de voz.
  readonly onVoiceToggle?: () => void;
}

export class Repl {
  private rl: readline.Interface | null = null;
  private removeKeybindings: (() => void) | null = null;

  constructor(
    private readonly client: IClient,
    private readonly formatter: IFormatter,
    private readonly options: ReplOptions = {},
  ) {}

  start(): Promise<void> {
    const rl = readline.createInterface({
      input: process.stdin,
      output: process.stdout,
      prompt: userPromptSymbol(),
    });
    this.rl = rl;

    if (this.options.onVoiceToggle) {
      this.removeKeybindings = installKeybindings({
        onPushToTalk: this.options.onVoiceToggle,
      });
      this.formatter.displaySystem(voiceHint());
    }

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
        this.removeKeybindings?.();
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

  // Confirmação interativa (Fase 3) das ações de escrita do web agent. Usa
  // rl.question (o próximo input vai pra ele, não pro handler de 'line'). Sem
  // REPL ativo ou resposta não-afirmativa → nega (default seguro).
  askConfirm(question: string): Promise<boolean> {
    const rl = this.rl;
    if (!rl) return Promise.resolve(false);
    return new Promise((resolve) => {
      rl.question(`${question} [s/N] `, (answer) => {
        const a = answer.trim().toLowerCase();
        resolve(a === 's' || a === 'sim' || a === 'y' || a === 'yes');
        this.rl?.prompt();
      });
    });
  }

  private async onLine(line: string): Promise<void> {
    if (line.length === 0) {
      this.rl?.prompt();
      return;
    }

    const result = await handleSpecial(line, {
      formatter: this.formatter,
      client: this.client,
      // exactOptionalPropertyTypes: só incluímos a chave se houver toggle.
      ...(this.options.onVoiceToggle ? { onVoiceToggle: this.options.onVoiceToggle } : {}),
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
