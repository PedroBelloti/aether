// Interceptador de comandos com prefixo `:` (Intent Router N1 — local, sem rede).
//
// Comandos puramente de UI (:help, :clear, :exit) são consumidos localmente.
// Comandos backed pelo backend (:facts, :recall) emitem system:query via
// Socket.IO e aguardam system:query_result com timeout. Stubs de slices
// futuros (:metrics, :audit) seguem listados pra orientar o usuário.

import { formatCommand, hint, orchid, pink } from 'cli/ansi';
import type { IFormatter } from 'cli/formatter';
import type { IClient } from 'client/types';
import {
  AuditItemSchema,
  FactItemSchema,
  MetricItemSchema,
  RecallItemSchema,
} from 'shared/schemas';
import type { AuditItem, FactItem, MetricItem, RecallItem } from 'shared/types';

export type SpecialResult =
  | { kind: 'consumed' }
  | { kind: 'exit' }
  | { kind: 'unhandled' };

export interface SpecialContext {
  formatter: IFormatter;
  client: IClient;
  // Toggle do push-to-talk (mesmo efeito do Ctrl+Space). Fallback pra terminais
  // onde a tecla não chega. Ausente se o canal de voz não foi montado.
  onVoiceToggle?: () => void;
}

interface HelpLine {
  readonly cmd: string;
  readonly desc: string;
}

const HELP_LINES: readonly HelpLine[] = [
  { cmd: ':help', desc: 'mostra esta ajuda' },
  { cmd: ':clear', desc: 'limpa a tela' },
  { cmd: ':exit', desc: 'encerra a sessão' },
  { cmd: ':voice', desc: 'fala com a Aether por voz (= Ctrl+Space)' },
  { cmd: ':facts', desc: 'lista fatos memorizados sobre você' },
  { cmd: ':recall <query>', desc: 'busca em episódios passados (FTS5)' },
  { cmd: ':metrics', desc: 'agregados de métricas desde o primeiro turn' },
  { cmd: ':audit recent', desc: 'últimas ações executadas no SO' },
];

const RECALL_DEFAULT_LIMIT = '5';

/**
 * Tenta tratar `line` como comando especial. Devolve:
 * - `consumed` se foi tratado localmente ou via system:query (não enviar pro backend)
 * - `exit` se o REPL deve encerrar
 * - `unhandled` se a linha não começa com `:` (deixa o REPL enviar como user:message)
 */
export async function handleSpecial(
  line: string,
  ctx: SpecialContext,
): Promise<SpecialResult> {
  if (!line.startsWith(':')) return { kind: 'unhandled' };

  const [command] = line.slice(1).split(/\s+/, 1);
  const { formatter, client } = ctx;

  switch (command) {
    case 'voice':
      if (ctx.onVoiceToggle) {
        ctx.onVoiceToggle();
      } else {
        formatter.displaySystem('canal de voz indisponível nesta sessão.');
      }
      return { kind: 'consumed' };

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
      await runFacts(client, formatter);
      return { kind: 'consumed' };

    case 'recall': {
      const query = line.slice(':recall'.length).trim();
      if (!query) {
        formatter.displaySystem('uso: :recall <texto a buscar>');
        return { kind: 'consumed' };
      }
      await runRecall(client, formatter, query);
      return { kind: 'consumed' };
    }

    case 'metrics':
      await runMetrics(client, formatter);
      return { kind: 'consumed' };

    case 'audit': {
      const sub = line.slice(':audit'.length).trim();
      if (sub !== '' && sub !== 'recent') {
        formatter.displaySystem('uso: :audit recent');
        return { kind: 'consumed' };
      }
      await runAuditRecent(client, formatter);
      return { kind: 'consumed' };
    }

    default:
      formatter.displaySystem(`comando desconhecido: :${command} (use :help)`);
      return { kind: 'consumed' };
  }
}

async function runFacts(client: IClient, formatter: IFormatter): Promise<void> {
  let result;
  try {
    result = await client.sendSystemQuery('facts');
  } catch (err) {
    formatter.displaySystem(`erro em :facts — ${(err as Error).message}`);
    return;
  }

  const items: FactItem[] = [];
  for (const raw of result.data) {
    const parsed = FactItemSchema.safeParse(raw);
    if (parsed.success) items.push(parsed.data);
  }
  if (items.length === 0) {
    formatter.displaySystem('Nenhum fato memorizado ainda.');
    return;
  }

  const byCategory = new Map<string, FactItem[]>();
  for (const item of items) {
    const bucket = byCategory.get(item.category) ?? [];
    bucket.push(item);
    byCategory.set(item.category, bucket);
  }

  process.stdout.write(`${pink.bold(`${items.length} fato(s) memorizado(s):`)}\n`);
  for (const category of [...byCategory.keys()].sort()) {
    process.stdout.write(`  ${orchid.bold(category)}\n`);
    const bucket = byCategory.get(category) ?? [];
    bucket.sort((a, b) => a.key.localeCompare(b.key));
    for (const fact of bucket) {
      process.stdout.write(
        `    ${pink(fact.key.padEnd(20))} ${hint('=')} ${fact.value}\n`,
      );
    }
  }
}

async function runRecall(
  client: IClient,
  formatter: IFormatter,
  query: string,
): Promise<void> {
  let result;
  try {
    result = await client.sendSystemQuery('recall', {
      query,
      limit: RECALL_DEFAULT_LIMIT,
    });
  } catch (err) {
    formatter.displaySystem(`erro em :recall — ${(err as Error).message}`);
    return;
  }

  const items: RecallItem[] = [];
  for (const raw of result.data) {
    const parsed = RecallItemSchema.safeParse(raw);
    if (parsed.success) items.push(parsed.data);
  }
  if (items.length === 0) {
    formatter.displaySystem(`Nenhum episódio encontrado pra ${JSON.stringify(query)}.`);
    return;
  }

  process.stdout.write(
    `${pink.bold(`${items.length} resultado(s) pra ${JSON.stringify(query)}:`)}\n`,
  );
  for (const ep of items) {
    const when = formatTimestamp(ep.timestamp);
    // O snippet já vem com ANSI escapes (pink cósmico) injetados pelo SQLite.
    const preview = ep.snippet ?? ep.aether_response.slice(0, 80);
    process.stdout.write(`  ${hint(`[${when}]`)} ${preview}\n`);
  }
}

function formatTimestamp(ms: number): string {
  return new Date(ms).toLocaleString('pt-BR', {
    dateStyle: 'short',
    timeStyle: 'short',
  });
}

async function runMetrics(client: IClient, formatter: IFormatter): Promise<void> {
  let result;
  try {
    result = await client.sendSystemQuery('metrics');
  } catch (err) {
    formatter.displaySystem(`erro em :metrics — ${(err as Error).message}`);
    return;
  }

  const items: MetricItem[] = [];
  for (const raw of result.data) {
    const parsed = MetricItemSchema.safeParse(raw);
    if (parsed.success) items.push(parsed.data);
  }
  if (items.length === 0) {
    formatter.displaySystem('Nenhuma métrica registrada ainda.');
    return;
  }

  process.stdout.write(`${pink.bold(`${items.length} métrica(s):`)}\n`);
  for (const m of items) {
    const isCounter = m.type === 'counter';
    const headline = isCounter
      ? `${orchid('count=')}${m.count}  ${orchid('total=')}${formatNumber(m.total)}`
      : `${orchid('count=')}${m.count}  ${orchid('avg=')}${formatNumber(m.avg)}ms  ${orchid('min=')}${formatNumber(m.min)}ms  ${orchid('max=')}${formatNumber(m.max)}ms`;
    process.stdout.write(
      `  ${pink(m.name.padEnd(28))} ${hint(`(${m.type})`)}  ${headline}\n`,
    );
  }
}

async function runAuditRecent(client: IClient, formatter: IFormatter): Promise<void> {
  let result;
  try {
    result = await client.sendSystemQuery('audit_recent', { limit: '10' });
  } catch (err) {
    formatter.displaySystem(`erro em :audit recent — ${(err as Error).message}`);
    return;
  }

  const items: AuditItem[] = [];
  for (const raw of result.data) {
    const parsed = AuditItemSchema.safeParse(raw);
    if (parsed.success) items.push(parsed.data);
  }
  if (items.length === 0) {
    formatter.displaySystem('Nenhuma ação auditada ainda.');
    return;
  }

  process.stdout.write(`${pink.bold(`${items.length} ação(ões) recente(s):`)}\n`);
  for (const e of items) {
    const status = e.success ? pink('✓') : orchid('✗');
    const when = formatTimestamp(e.timestamp);
    const target = e.target ? ` ${hint('→')} ${e.target}` : '';
    const duration = e.duration_ms !== null ? hint(` (${e.duration_ms}ms)`) : '';
    process.stdout.write(
      `  ${status} ${hint(`[${when}]`)} ${pink(e.action_type.padEnd(16))} ${hint(e.triggered_by)}${target}${duration}\n`,
    );
  }
}

function formatNumber(n: number): string {
  // 1 casa decimal pra timings em ms, inteiro pros counters (já vem como float).
  return Number.isInteger(n) ? String(n) : n.toFixed(1);
}
