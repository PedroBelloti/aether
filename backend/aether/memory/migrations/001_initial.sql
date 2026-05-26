-- Slice 1: schema mínimo (episodes append-only).
-- Slice 4 acrescenta a tabela `facts` e a virtual table `episodes_fts` (FTS5).

CREATE TABLE IF NOT EXISTS episodes (
  id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL,
  timestamp INTEGER NOT NULL,
  cognitive_engine TEXT NOT NULL,  -- 'gemini' (forward-compat pra futuros motores)
  input_modality TEXT NOT NULL,    -- 'text' | 'voice'
  user_input TEXT NOT NULL,
  aether_response TEXT NOT NULL,
  intent_type TEXT,
  tokens_used INTEGER,
  latency_ms INTEGER
);

CREATE INDEX IF NOT EXISTS idx_episodes_session ON episodes(session_id);
CREATE INDEX IF NOT EXISTS idx_episodes_timestamp ON episodes(timestamp);
