// Schemas zod que espelham backend/aether/shared/types.py.
// Quando alterar um, alterar o outro — eles definem o protocolo Socket.IO.

import { z } from 'zod';

export const RegisterSchema = z.enum(['technical', 'casual']);
export const StatusKindSchema = z.enum(['thinking', 'executing', 'idle']);

// Frontend → Backend ---------------------------------------------------------

export const UserMessageSchema = z.object({
  text: z.string().min(1).max(10_000),
  session_id: z.string().nullable().optional(),
});

// Backend → Frontend ---------------------------------------------------------

export const AetherResponseSchema = z.object({
  text: z.string(),
  register: RegisterSchema.default('technical'),
  is_streaming: z.boolean().default(false),
  chunk_id: z.string().nullable().optional(),
});

export const AetherStatusSchema = z.object({
  status: StatusKindSchema,
});

export const SystemErrorSchema = z.object({
  code: z.string(),
  message: z.string(),
});

// `:facts` (sem params) e `:recall <q>` (params={query, limit?}) viajam por
// system:query. A resposta vem em system:query_result com a mesma `type` no
// envelope — `data` é uma lista de dicts cuja shape depende do tipo da query.

export const SystemQuerySchema = z.object({
  type: z.enum(['facts', 'recall', 'metrics', 'audit_recent']),
  params: z.record(z.string(), z.string()).default({}),
});

// Fase 1 — canal de voz (ARCHITECTURE §12 + Sub-slice 1.1).
// Chunks binários (`audio:chunk` FE→BE, `audio:response_chunk` BE→FE) trafegam
// como bytes diretos pelo Socket.IO — não passam por zod. Aqui só os envelopes
// JSON (start, interrupt, response_end).

export const AudioStartSchema = z.object({
  sample_rate: z.number().int().min(8_000).max(48_000).default(16_000),
  channels: z.number().int().min(1).max(2).default(1),
  session_id: z.string().nullable().optional(),
});

export const AudioInterruptSchema = z.object({}).strict();

// Backend confirma que o WS Gemini Live abriu — cliente deve esperar este
// evento antes de começar a emitir `audio:chunk` (evita race no handshake).
export const AudioStartedSchema = z.object({}).strict();

export const AudioResponseEndSchema = z.object({
  transcript_in: z.string().nullable().optional(),
  transcript_out: z.string().nullable().optional(),
  latency_ms: z.number().nullable().optional(),
});

// Fase 2 — gesto detectado no renderer (evento `gesture:detected`, FE→BE).
// Espelha o pydantic `GestureDetected`.
export const GestureSchema = z.enum(['palm', 'fist', 'pinch']);

export const GestureDetectedSchema = z.object({
  gesture: GestureSchema,
  confidence: z.number().min(0).max(1).default(1),
});

// Fase 3 — confirmação de ação de escrita do web agent. `web:confirm_request`
// chega do backend (BE→FE); `web:confirm_response` volta com a decisão (FE→BE).
export const WebConfirmRequestSchema = z.object({
  request_id: z.string(),
  description: z.string(),
});

export const WebConfirmResponseSchema = z.object({
  request_id: z.string().min(1),
  approved: z.boolean(),
});

export const SystemQueryResultSchema = z.object({
  type: z.string(),
  data: z.array(z.record(z.string(), z.unknown())),
});

// Schemas dos items em `data` quando `type` é 'facts' / 'recall'. Servem
// pra que o CLI valide antes de exibir — o backend pode mudar o shape
// e o frontend reclama em vez de imprimir lixo.

export const FactItemSchema = z.object({
  key: z.string(),
  value: z.string(),
  category: z.string(),
  updated_at: z.number(),
});

export const RecallItemSchema = z.object({
  id: z.string(),
  timestamp: z.number(),
  user_input: z.string(),
  aether_response: z.string(),
  snippet: z.string().nullable(),
});

export const MetricItemSchema = z.object({
  name: z.string(),
  type: z.enum(['counter', 'timing']),
  count: z.number(),
  total: z.number(),
  avg: z.number(),
  min: z.number(),
  max: z.number(),
});

export const AuditItemSchema = z.object({
  timestamp: z.number(),
  action_type: z.string(),
  target: z.string().nullable(),
  params: z.record(z.string(), z.unknown()).nullable(),
  success: z.boolean(),
  triggered_by: z.string(),
  cognitive_engine: z.string().nullable(),
  duration_ms: z.number().nullable(),
});
