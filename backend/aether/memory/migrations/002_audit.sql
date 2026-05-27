-- Slice 2: Tabela de auditoria para ações executadas no sistema operacional.

CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp INTEGER NOT NULL,
  action_type TEXT NOT NULL,
  target TEXT,
  params_json TEXT,
  success INTEGER NOT NULL,
  triggered_by TEXT NOT NULL,          -- 'rule_<name>' | 'llm_tool_use'
  cognitive_engine_at_time TEXT,       -- forward-compat
  duration_ms INTEGER
);

CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp);
