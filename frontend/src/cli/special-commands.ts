// Interceptador de comandos com prefixo `:`.
//
// Slice 0: só comandos locais (:help, :clear, :exit). Os comandos que dependem
// do backend (:mode, :facts, :recall, :metrics, :audit) ficam stubados —
// ARCHITECTURE seção 6.8 + 12 define o protocolo, mas o backend só implementa
// a partir dos slices 4-5.

import type { IFormatter } from 'cli/formatter';

export type SpecialResult =
  | { kind: 'consumed' }
  | { kind: 'exit' }
  | { kind: 'unhandled' };

const HELP_LINES: readonly string[] = [
  ':help               mostra esta ajuda',
  ':clear              limpa a tela',
  ':exit               encerra a sessão',
  ':mode <name>        (Slice 4+) troca de modo',
  ':facts              (Slice 4+) lista fatos memorizados',
  ':recall <query>     (Slice 4+) busca em episódios',
  ':metrics            (Slice 5+) métricas da sessão',
  ':audit recent       (Slice 5+) últimas ações executadas',
];

/**
 * Tenta tratar `line` como comando especial. Devolve:
 * - `consumed` se foi tratado localmente (não enviar pro backend)
 * - `exit` se o REPL deve encerrar
 * - `unhandled` se a linha não começa com `:` (deixa o REPL enviar pro backend)
 */
export function handleSpecial(line: string, formatter: IFormatter): SpecialResult {
  if (!line.startsWith(':')) return { kind: 'unhandled' };

  const [command] = line.slice(1).split(/\s+/, 1);

  switch (command) {
    case 'help':
      for (const entry of HELP_LINES) formatter.displaySystem(entry);
      return { kind: 'consumed' };

    case 'clear':
      // ANSI: clear screen + cursor home.
      process.stdout.write('\x1b[2J\x1b[H');
      return { kind: 'consumed' };

    case 'exit':
      return { kind: 'exit' };

    case 'mode':
    case 'facts':
    case 'recall':
    case 'metrics':
    case 'audit':
      formatter.displaySystem(
        `:${command} ainda não está disponível na Fase 0 (Slice 0). Veja :help.`,
      );
      return { kind: 'consumed' };

    default:
      formatter.displaySystem(`comando desconhecido: :${command} (use :help)`);
      return { kind: 'consumed' };
  }
}
