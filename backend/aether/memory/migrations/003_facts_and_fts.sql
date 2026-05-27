-- Slice 4: tabela `facts` (kv categorizado) + busca FTS5 em episodes.
--
-- A virtual table `episodes_fts` usa o pattern "external content" do FTS5:
-- ela não duplica o texto em disco — só armazena os índices invertidos —
-- e três triggers (after insert/update/delete em `episodes`) mantêm o
-- índice em sincronia transacionalmente, sem que o código Python precise
-- conhecer a existência da FTS.

CREATE TABLE IF NOT EXISTS facts (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  category TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_facts_category ON facts(category);

-- External content FTS5 table — vive sincronizada com `episodes` via triggers.
CREATE VIRTUAL TABLE IF NOT EXISTS episodes_fts USING fts5(
  user_input,
  aether_response,
  content='episodes',
  content_rowid='rowid'
);

-- Triggers de sincronia (padrão recomendado pra external content FTS5).
CREATE TRIGGER IF NOT EXISTS episodes_ai_fts AFTER INSERT ON episodes BEGIN
  INSERT INTO episodes_fts(rowid, user_input, aether_response)
  VALUES (new.rowid, new.user_input, new.aether_response);
END;

CREATE TRIGGER IF NOT EXISTS episodes_ad_fts AFTER DELETE ON episodes BEGIN
  INSERT INTO episodes_fts(episodes_fts, rowid, user_input, aether_response)
  VALUES ('delete', old.rowid, old.user_input, old.aether_response);
END;

CREATE TRIGGER IF NOT EXISTS episodes_au_fts AFTER UPDATE ON episodes BEGIN
  INSERT INTO episodes_fts(episodes_fts, rowid, user_input, aether_response)
  VALUES ('delete', old.rowid, old.user_input, old.aether_response);
  INSERT INTO episodes_fts(rowid, user_input, aether_response)
  VALUES (new.rowid, new.user_input, new.aether_response);
END;

-- Repovoa o índice FTS com os episodes que já existiam antes do Slice 4
-- (migration 001 criou episodes; usuários que já rodaram Aether precisam
-- catch-up). O comando 'rebuild' é idempotente — a cada boot ele recria o
-- índice se necessário, custo desprezível em escala pessoal.
INSERT INTO episodes_fts(episodes_fts) VALUES('rebuild');
