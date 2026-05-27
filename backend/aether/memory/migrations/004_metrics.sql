-- Slice 5: tabela de métricas (counters + timings).
--
-- Append-only, igual `audit_log` e `episodes`. Agregação é feita em query time
-- por `MetricsLogger.fetch_summary()` — não pré-agregamos pra não perder
-- granularidade caso queiramos olhar timeseries depois.

CREATE TABLE IF NOT EXISTS metrics (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp INTEGER NOT NULL,
  metric_name TEXT NOT NULL,
  metric_type TEXT NOT NULL,           -- 'counter' | 'timing'
  value REAL NOT NULL,
  tags_json TEXT                       -- JSON com tags (engine, rule, etc) ou NULL
);

CREATE INDEX IF NOT EXISTS idx_metrics_name_time ON metrics(metric_name, timestamp);
