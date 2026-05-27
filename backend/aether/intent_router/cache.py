"""Cache LRU de classificação do Nível 2.

Evita recomputar regex em entradas repetidas (ex: o Belloti dá "abre firefox"
dez vezes na sessão). Chaveado pelo texto já normalizado pelo router; valor é
a `MatchResult` vencedora ou `None` (escalation).
"""

from __future__ import annotations

from collections import OrderedDict

from aether.intent_router.base import MatchResult

# `MatchResult | None` no valor: None significa "já avaliei e nenhuma regra
# casou" — também vale guardar pra não rodar regex de novo num input que
# vai escalar.
CachedDecision = MatchResult | None


class IntentCache:
    """LRU simples mapeando texto normalizado → decisão do Nível 2."""

    def __init__(self, max_size: int = 128) -> None:
        if max_size <= 0:
            raise ValueError("max_size deve ser positivo")
        self._max_size = max_size
        self._store: OrderedDict[str, CachedDecision] = OrderedDict()

    def get(self, key: str) -> tuple[bool, CachedDecision]:
        """Retorna (hit, value). Tupla pra distinguir miss de hit-com-None."""
        if key not in self._store:
            return False, None
        self._store.move_to_end(key)
        return True, self._store[key]

    def put(self, key: str, value: CachedDecision) -> None:
        if key in self._store:
            self._store.move_to_end(key)
            self._store[key] = value
            return
        self._store[key] = value
        if len(self._store) > self._max_size:
            self._store.popitem(last=False)

    def clear(self) -> None:
        self._store.clear()

    def __len__(self) -> int:
        return len(self._store)
