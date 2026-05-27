// Interceptador de comandos com prefixo `:` (Intent Router N1 — local, sem rede).
//
// Comandos puramente de UI (:help, :clear, :exit) são consumidos aqui sem
// tocar o backend. Os stubs de slices futuros (:facts, :recall, :metrics,
// :audit) seguem listados pra orientar o usuário — backend habilita nos
// slices 4-5. Tudo que não bate em `:` é repassado intacto pro backend, que
// roda o Intent Router N2 (pattern matching) e, em miss, escala pro Gemini.

import { formatCommand } from 'cli/ansi';
import type { IFormatter } from 'cli/formatter';

export type SpecialResult =
  | { kind: 'consumed' }
  | { kind: 'exit' }
  | { kind: 'unhandled' };

interface HelpLine {
  readonly cmd: string;
  readonly desc: string;
}

const HELP_LINES: readonly HelpLine[] = [
  { cmd: ':help', desc: 'mostra esta ajuda' },
  { cmd: ':clear', desc: 'limpa a tela' },
  { cmd: ':exit', desc: 'encerra a sessão' },
  { cmd: ':facts', desc: '(Slice 4+) lista fatos memorizados' },
  { cmd: ':recall <query>', desc: '(Slice 4+) busca em episódios' },
  { cmd: ':metrics', desc: '(Slice 5+) métricas da sessão' },
  { cmd: ':audit recent', desc: '(Slice 5+) últimas ações executadas' },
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
      for (const entry of HELP_LINES) {
        formatter.displaySystem(formatCommand(entry.cmd, entry.desc));
      }
      return { kind: 'consumed' };

    case 'clear':
      // ANSI: clear screen + cursor home.
      process.stdout.write('\x1b[2J\x1b[H');
      return { kind: 'consumed' };

    case 'exit':
      return { kind: 'exit' };

    case 'facts':
    case 'recall':
    case 'metrics':
    case 'audit':
      formatter.displaySystem(
        `:${command} ainda não está disponível nesta fase. Veja :help.`,
      );
      return { kind: 'consumed' };

    default:
      formatter.displaySystem(`comando desconhecido: :${command} (use :help)`);
      return { kind: 'consumed' };
  }
}
