"""Smoke E2E do Sub-slice 1.1 — valida o pipeline Frontend↔Backend↔Gemini Live.

Cliente Socket.IO Python (não usa nada do CLI Node ainda — esse é o teste do
chassi de backend). Fluxo:

  1) Conecta em http://127.0.0.1:8765 (Socket.IO).
  2) Captura ~4s de áudio via `arecord` (ou usa --input WAV/PCM).
  3) Emite `audio:start` e despeja chunks via `audio:chunk`.
  4) Coleta `audio:response_chunk` + `audio:response_end`.
  5) Salva em `data/e2e_response.wav`. Reproduza com `paplay`.

Pré-requisitos:
  - Backend rodando: `bash scripts/dev.sh` (ou `cd backend && uv run python -m aether.main`).
  - `python-socketio[asyncio_client]` instalado no backend.venv (já é dep da
    Aether — vamos verificar).
  - `arecord` disponível (vem com `alsa-utils` no Fedora KDE).

Uso:
  uv run --project backend python scripts/live_audio_e2e_smoke.py
  uv run --project backend python scripts/live_audio_e2e_smoke.py --input my.wav
  uv run --project backend python scripts/live_audio_e2e_smoke.py --duration 6
"""

from __future__ import annotations

import argparse
import asyncio
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

import socketio

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = REPO_ROOT / "data" / "e2e_response.wav"

INPUT_SAMPLE_RATE = 16_000
OUTPUT_SAMPLE_RATE = 24_000
SAMPLE_WIDTH = 2  # bytes (s16le)
CHANNELS = 1

# ~50 ms a 16 kHz s16le mono = 1600 bytes — chunks pequenos pra simular streaming real.
CHUNK_BYTES = 1600

DEFAULT_BACKEND_URL = "http://127.0.0.1:8765"
DEFAULT_DURATION_SECONDS = 4.0


def banner(msg: str) -> None:
    print(f"\n=== {msg} ===", flush=True)


def capture_with_arecord(duration: float) -> bytes:
    """Grava `duration` segundos do mic default via arecord. Devolve PCM raw."""
    if shutil.which("arecord") is None:
        raise SystemExit("arecord não encontrado — instale `alsa-utils` ou use --input.")
    cmd = [
        "arecord",
        "-q",
        "-f", "S16_LE",
        "-r", str(INPUT_SAMPLE_RATE),
        "-c", str(CHANNELS),
        "-d", str(int(duration)),
        "-t", "raw",
    ]
    print(f"   → gravando {duration:.0f}s do mic ({' '.join(cmd[1:])})...", flush=True)
    print("   → FALE AGORA (ex.: 'oi Aether, abre o firefox pra mim')", flush=True)
    # cmd é hardcoded — flags numéricas formatadas a partir de constantes do módulo.
    result = subprocess.run(cmd, capture_output=True, check=True)  # noqa: S603
    print(f"   ← captura ok: {len(result.stdout)} bytes", flush=True)
    return result.stdout


def load_audio(path: Path) -> bytes:
    """Lê WAV (extrai frames) ou RAW PCM. Espera 16 kHz mono s16le."""
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as wf:
            if (
                wf.getframerate() != INPUT_SAMPLE_RATE
                or wf.getnchannels() != CHANNELS
                or wf.getsampwidth() != SAMPLE_WIDTH
            ):
                raise SystemExit(
                    f"WAV precisa ser {INPUT_SAMPLE_RATE} Hz mono s16le. "
                    f"Recebi: {wf.getframerate()} Hz, {wf.getnchannels()}ch, "
                    f"{wf.getsampwidth() * 8} bits."
                )
            return wf.readframes(wf.getnframes())
    return path.read_bytes()


async def run(url: str, audio: bytes) -> int:
    sio = socketio.AsyncClient(reconnection=False)
    chunks: list[bytes] = []
    end_payload: dict | None = None
    first_chunk_at: float | None = None
    started_at = time.monotonic()
    done = asyncio.Event()
    backend_ready = asyncio.Event()

    @sio.event
    async def connect() -> None:
        print("   ✓ conectado", flush=True)

    @sio.on("audio:started")
    async def on_started(data: dict) -> None:
        # Backend só confirma depois que o WS Gemini Live abriu. Sem isso, os
        # primeiros chunks chegam antes da sessão existir e são descartados.
        backend_ready.set()

    @sio.on("audio:response_chunk")
    async def on_chunk(data: bytes) -> None:
        nonlocal first_chunk_at
        if first_chunk_at is None:
            first_chunk_at = time.monotonic()
            print(
                f"   ← primeiro chunk em "
                f"{(first_chunk_at - started_at) * 1000:.0f} ms",
                flush=True,
            )
        chunks.append(data)

    @sio.on("audio:response_end")
    async def on_end(data: dict) -> None:
        nonlocal end_payload
        end_payload = data
        done.set()

    @sio.on("system:error")
    async def on_error(data: dict) -> None:
        print(f"   ✗ system:error: {data}", flush=True)
        done.set()

    banner(f"1) conectando em {url}")
    await sio.connect(url)

    banner("2) audio:start + aguardando audio:started")
    await sio.emit(
        "audio:start",
        {"sample_rate": INPUT_SAMPLE_RATE, "channels": CHANNELS},
    )
    try:
        await asyncio.wait_for(backend_ready.wait(), timeout=15.0)
    except TimeoutError:
        print("   ✗ backend não confirmou audio:started em 15s", flush=True)
        await sio.disconnect()
        return 1
    print("   ✓ backend pronto pra receber chunks", flush=True)

    # Pad com 1s de silêncio no fim — ajuda o VAD do Gemini Live detectar fim
    # de fala e disparar a resposta. Sem isso o stream "trunca brusco" e o
    # modelo fica esperando mais áudio até o turn-detection vencer por timeout.
    silence = b"\x00" * (INPUT_SAMPLE_RATE * SAMPLE_WIDTH * CHANNELS)
    audio = audio + silence

    banner(f"3) enviando {len(audio)} bytes em chunks de {CHUNK_BYTES}")
    for i in range(0, len(audio), CHUNK_BYTES):
        await sio.emit("audio:chunk", audio[i : i + CHUNK_BYTES])
        # ~50 ms por chunk pra simular tempo real (ALSA + push real teria essa cadência).
        await asyncio.sleep(CHUNK_BYTES / (INPUT_SAMPLE_RATE * SAMPLE_WIDTH * CHANNELS))
    print(f"   ← {len(audio) // CHUNK_BYTES + 1} chunks enviados", flush=True)

    banner("4) aguardando audio:response_end (timeout 30s)")
    try:
        await asyncio.wait_for(done.wait(), timeout=30.0)
    except TimeoutError:
        print("   ✗ timeout aguardando resposta", flush=True)
        await sio.disconnect()
        return 1

    await sio.disconnect()

    banner("5) resultado")
    total = sum(len(c) for c in chunks)
    elapsed = time.monotonic() - started_at
    print(
        f"   chunks={len(chunks)} bytes={total} wall={elapsed * 1000:.0f}ms",
        flush=True,
    )
    if end_payload:
        for k, v in end_payload.items():
            print(f"   {k}: {v!r}", flush=True)

    if total > 0:
        OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(OUT_PATH), "wb") as wf:
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(SAMPLE_WIDTH)
            wf.setframerate(OUTPUT_SAMPLE_RATE)
            wf.writeframes(b"".join(chunks))
        print(f"\n   ✓ gravado em {OUT_PATH}", flush=True)
        print(f"   reproduza com: paplay {OUT_PATH}", flush=True)
        return 0

    print("   (sem áudio de resposta — falhou)", flush=True)
    return 1


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url", default=DEFAULT_BACKEND_URL)
    p.add_argument("--input", type=Path, help="WAV ou RAW PCM 16kHz mono s16le")
    p.add_argument("--duration", type=float, default=DEFAULT_DURATION_SECONDS)
    return p.parse_args()


def main() -> int:
    args = parse_args()
    audio = load_audio(args.input) if args.input else capture_with_arecord(args.duration)
    return asyncio.run(run(args.url, audio))


if __name__ == "__main__":
    sys.exit(main())
