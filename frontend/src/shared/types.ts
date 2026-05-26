// Tipos inferidos dos schemas zod. Único ponto de verdade pros payloads.

import type { z } from 'zod';

import type {
  AetherResponseSchema,
  AetherStatusSchema,
  RegisterSchema,
  StatusKindSchema,
  SystemErrorSchema,
  UserMessageSchema,
} from 'shared/schemas';

export type Register = z.infer<typeof RegisterSchema>;
export type StatusKind = z.infer<typeof StatusKindSchema>;

export type UserMessage = z.infer<typeof UserMessageSchema>;
export type AetherResponse = z.infer<typeof AetherResponseSchema>;
export type AetherStatus = z.infer<typeof AetherStatusSchema>;
export type SystemError = z.infer<typeof SystemErrorSchema>;
