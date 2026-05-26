// Schemas zod que espelham backend/aether/shared/types.py.
// Quando alterar um, alterar o outro — eles definem o protocolo Socket.IO.

import { z } from 'zod';

export const RegisterSchema = z.enum(['technical', 'casual']);
export const ModeNameSchema = z.enum(['development', 'default']);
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

export const SystemModeChangedSchema = z.object({
  previous: ModeNameSchema,
  current: ModeNameSchema,
});
