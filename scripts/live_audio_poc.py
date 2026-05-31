"""Discovery PoC — Gemini Live Audio (Sub-slice 1.0 da Fase 1).

Throwaway. Confirma de forma standalone, sem nenhum import de `aether.*`:

1) Qual modelo Live nativo de áudio está disponível em 2026-05
2) Formato/handshake da API `client.aio.live.connect` no `google-genai` 2.6
3) Que o servidor devolve PCM 24 kHz mono s16le como prometido
4) Latência grossa (first-byte e total)

Como rodar (a partir da raiz do repo):
    uv run --project backend python scripts/live_audio_poc.py

Saída esperada:
    data/poc_response.wav  — áudio falado pela Aether, tocável com `paplay`.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import wave
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = REPO_ROOT / "data" / "poc_response.wav"

# Candidatos em ordem de preferência (vide ARCHITECTURE §6.3 — "ou equivalente atual").
# A lista é fallback caso a varredura `models.list()` não encontre nada útil.
MODEL_CANDIDATES = [
    "gemini-2.5-flash-native-audio-preview-09-2025",
    "gemini-2.5-flash-preview-native-audio-dialog",
    "gemini-2.5-flash-exp-native-audio-thinking-dialog",
    "gemini-live-2.5-flash-preview",
    "gemini-2.5-flash-live",
]

# Formato nativo do Live (out): PCM 24 kHz mono 16-bit signed little-endian.
OUTPUT_SAMPLE_RATE = 24_000
OUTPUT_CHANNELS = 1
OUTPUT_SAMPLE_WIDTH = 2  # bytes

PROMPT_TEXT = (
    "Diga em uma frase curta, em português brasileiro: "
    "'Aether ouvindo, pronto pra falar com você'."
)


def banner(title: str) -> None:
    print(f"\n=== {title} ===", flush=True)


def list_live_capable_models(client: genai.Client) -> list[str]:
    """Varre modelos disponíveis e filtra os que parecem suportar áudio nativo."""
    banner("1) listando modelos disponíveis")
    matches: list[str] = []
    try:
        for m in client.models.list():
            name = m.name or ""
            short = name.removeprefix("models/")
            # heurística: queremos algo "live" ou "native-audio"
            if "live" in short.lower() or "native-audio" in short.lower():
                matches.append(short)
                print(f"   ★ candidato: {short}", flush=True)
            else:
                print(f"     {short}", flush=True)
    except Exception as exc:
        print(f"   ! falha em models.list(): {exc}", flush=True)
    print(f"\n   matches detectados: {matches or '(nenhum)'}", flush=True)
    return matches


async def try_live_session(client: genai.Client, model: str) -> bool:
    """Tenta abrir sessão Live no modelo e capturar áudio. Devolve True se gravou WAV."""
    banner(f"2) abrindo sessão Live no modelo: {model}")

    config = types.LiveConnectConfig(response_modalities=["AUDIO"])

    audio_chunks: list[bytes] = []
    transcript_parts: list[str] = []
    first_chunk_at: float | None = None
    started_at = time.monotonic()

    try:
        async with client.aio.live.connect(model=model, config=config) as session:
            print("   ✓ conectado", flush=True)
            await session.send_client_content(
                turns=types.Content(role="user", parts=[types.Part(text=PROMPT_TEXT)]),
                turn_complete=True,
            )
            print(f"   → enviado prompt: {PROMPT_TEXT!r}", flush=True)

            async for response in session.receive():
                # áudio inline
                if getattr(response, "data", None):
                    if first_chunk_at is None:
                        first_chunk_at = time.monotonic()
                        print(
                            f"   ← primeiro chunk em {(first_chunk_at - started_at) * 1000:.0f} ms",
                            flush=True,
                        )
                    audio_chunks.append(response.data)

                # transcript (se vier)
                sc = getattr(response, "server_content", None)
                if sc is not None:
                    out_tx = getattr(sc, "output_transcription", None)
                    if out_tx and getattr(out_tx, "text", None):
                        transcript_parts.append(out_tx.text)
                    if getattr(sc, "turn_complete", False):
                        print("   ← turn_complete recebido, fechando", flush=True)
                        break
    except Exception as exc:
        print(f"   ✗ falha no modelo {model}: {type(exc).__name__}: {exc}", flush=True)
        return False

    total_bytes = sum(len(c) for c in audio_chunks)
    elapsed = time.monotonic() - started_at
    print(
        f"\n   total: {total_bytes} bytes em {len(audio_chunks)} chunks, "
        f"{elapsed * 1000:.0f} ms",
        flush=True,
    )
    if transcript_parts:
        print(f"   transcript: {''.join(transcript_parts)!r}", flush=True)

    if total_bytes == 0:
        print("   (sem áudio — pulando gravação)", flush=True)
        return False

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT_PATH), "wb") as wf:
        wf.setnchannels(OUTPUT_CHANNELS)
        wf.setsampwidth(OUTPUT_SAMPLE_WIDTH)
        wf.setframerate(OUTPUT_SAMPLE_RATE)
        wf.writeframes(b"".join(audio_chunks))
    print(f"   ✓ gravado em {OUT_PATH}", flush=True)
    print(f"   reproduza com: paplay {OUT_PATH}", flush=True)
    return True


async def main() -> int:
    load_dotenv(REPO_ROOT / ".env")
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        print("ERRO: GOOGLE_API_KEY não está no .env", file=sys.stderr)
        return 2

    client = genai.Client(api_key=api_key)

    discovered = list_live_capable_models(client)
    # tenta primeiro o que a API listou, depois os candidatos hardcoded
    order: list[str] = []
    for name in discovered + MODEL_CANDIDATES:
        if name not in order:
            order.append(name)

    for model in order:
        ok = await try_live_session(client, model)
        if ok:
            banner(f"3) SUCESSO no modelo: {model}")
            print("Anote este ID no ARCHITECTURE §6.3 / config.\n", flush=True)
            return 0

    print("\nNenhum modelo Live respondeu. Investigar manualmente.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
