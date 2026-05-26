// Tipos inferidos dos schemas zod. Único ponto de verdade pros payloads.

import type { z } from 'zod';

import type {
  AetherResponseSchema,
  AetherStatusSchema,
  ModeNameSchema,
  RegisterSchema,
  StatusKindSchema,
  SystemErrorSchema,
  SystemModeChangedSchema,
  UserMessageSchema,
} from 'shared/schemas';

export type Register = z.infer<typeof RegisterSchema>;
export type ModeName = z.infer<typeof ModeNameSchema>;
export type StatusKind = z.infer<typeof StatusKindSchema>;

export type UserMessage = z.infer<typeof UserMessageSchema>;
export type AetherResponse = z.infer<typeof AetherResponseSchema>;
export type AetherStatus = z.infer<typeof AetherStatusSchema>;
export type SystemError = z.infer<typeof SystemErrorSchema>;
export type SystemModeChanged = z.infer<typeof SystemModeChangedSchema>;
