# Aether — Backend

Backend Python do assistente Aether. Ver [`../ARCHITECTURE.md`](../ARCHITECTURE.md) seção 6.

## Comandos

```bash
uv sync                              # instala deps
uv run python -m aether.main         # sobe servidor
uv run ruff check aether/            # lint
uv run mypy aether/                  # type check
uv run pytest                        # testes
```
