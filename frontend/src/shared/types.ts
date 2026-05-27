// Tipos inferidos dos schemas zod. Único ponto de verdade pros payloads.

import type { z } from 'zod';

import type {
  AetherResponseSchema,
  AetherStatusSchema,
  AuditItemSchema,
  FactItemSchema,
  MetricItemSchema,
  RecallItemSchema,
  RegisterSchema,
  StatusKindSchema,
  SystemErrorSchema,
  SystemQueryResultSchema,
  SystemQuerySchema,
  UserMessageSchema,
} from 'shared/schemas';

export type Register = z.infer<typeof RegisterSchema>;
export type StatusKind = z.infer<typeof StatusKindSchema>;

export type UserMessage = z.infer<typeof UserMessageSchema>;
export type AetherResponse = z.infer<typeof AetherResponseSchema>;
export type AetherStatus = z.infer<typeof AetherStatusSchema>;
export type SystemError = z.infer<typeof SystemErrorSchema>;
export type SystemQuery = z.infer<typeof SystemQuerySchema>;
export type SystemQueryResult = z.infer<typeof SystemQueryResultSchema>;
export type QueryType = SystemQuery['type'];
export type FactItem = z.infer<typeof FactItemSchema>;
export type RecallItem = z.infer<typeof RecallItemSchema>;
export type MetricItem = z.infer<typeof MetricItemSchema>;
export type AuditItem = z.infer<typeof AuditItemSchema>;
