"""Diagnóstico — envia áudio ao Gemini Live sem passar pelo backend.

Bypassa todo o `LiveAudioClient`/`Orchestrator` pra isolar se o problema é no
nosso wiring ou na API/modelo. Captura via arecord, manda direto via SDK,
grava resposta. Throwaway igual aos outros PoCs.

Uso:
    uv run --project backend python scripts/live_audio_in_poc.py
    uv run --project backend python scripts/live_audio_in_poc.py \\
        --model gemini-live-2.5-flash-preview
"""

from __future__ import annotations

import argparse
import asyncio
import os
import subprocess
import sys
import time
import wave
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = REPO_ROOT / "data" / "audio_in_poc_response.wav"

INPUT_SR = 16_000
OUTPUT_SR = 24_000
SAMPLE_WIDTH = 2
CHANNELS = 1

DEFAULT_MODEL = "gemini-2.5-flash-native-audio-preview-12-2025"


def capture(duration: int) -> bytes:
    cmd = [
        "arecord", "-q",
        "-f", "S16_LE", "-r", str(INPUT_SR),
        "-c", str(CHANNELS), "-d", str(duration), "-t", "raw",
    ]
    print(f"→ gravando {duration}s do mic... FALE AGORA", flush=True)
    return subprocess.run(cmd, capture_output=True, check=True).stdout  # noqa: S603


async def main(model: str, duration: int, use_media: bool) -> int:
    load_dotenv(REPO_ROOT / ".env")
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        print("ERRO: GOOGLE_API_KEY ausente.", file=sys.stderr)
        return 2

    audio = capture(duration)
    silence = b"\x00" * (INPUT_SR * SAMPLE_WIDTH)  # 1s padding pro VAD
    audio = audio + silence
    print(f"   capturado: {len(audio) - INPUT_SR * SAMPLE_WIDTH}B fala + 1s silêncio", flush=True)

    client = genai.Client(api_key=api_key)
    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
    )

    chunks: list[bytes] = []
    transcript_in: list[str] = []
    transcript_out: list[str] = []
    started = time.monotonic()
    first_chunk_at: float | None = None

    print(f"\n→ conectando em {model} (use_media={use_media})", flush=True)
    async with client.aio.live.connect(model=model, config=config) as session:
        print("✓ conectado", flush=True)
        blob = types.Blob(data=audio, mime_type=f"audio/pcm;rate={INPUT_SR}")
        print(f"→ enviando {len(audio)}B inteiros num único send_realtime_input", flush=True)
        if use_media:
            await session.send_realtime_input(media=blob)
        else:
            await session.send_realtime_input(audio=blob)

        print("→ aguardando respostas...", flush=True)
        try:
            async with asyncio.timeout(45):
                async for response in session.receive():
                    data = getattr(response, "data", None)
                    if data:
                        if first_chunk_at is None:
                            first_chunk_at = time.monotonic()
                            print(
                                f"← primeiro chunk em "
                                f"{(first_chunk_at - started) * 1000:.0f}ms",
                                flush=True,
                            )
                        chunks.append(data)
                    sc = getattr(response, "server_content", None)
                    if sc:
                        it = getattr(sc, "input_transcription", None)
                        if it and getattr(it, "text", None):
                            transcript_in.append(it.text)
                        ot = getattr(sc, "output_transcription", None)
                        if ot and getattr(ot, "text", None):
                            transcript_out.append(ot.text)
                        if getattr(sc, "turn_complete", False):
                            print("← turn_complete", flush=True)
                            break
        except TimeoutError:
            print("✗ timeout 45s sem turn_complete", flush=True)

    total = sum(len(c) for c in chunks)
    print(f"\ntotal: {total}B em {len(chunks)} chunks", flush=True)
    if transcript_in:
        print(f"transcript_in:  {''.join(transcript_in)!r}", flush=True)
    if transcript_out:
        print(f"transcript_out: {''.join(transcript_out)!r}", flush=True)

    if total > 0:
        OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(OUT_PATH), "wb") as wf:
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(SAMPLE_WIDTH)
            wf.setframerate(OUTPUT_SR)
            wf.writeframes(b"".join(chunks))
        print(f"✓ gravado em {OUT_PATH}", flush=True)
        return 0
    return 1


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--duration", type=int, default=4)
    p.add_argument("--media", action="store_true", help="usa media= ao invés de audio=")
    args = p.parse_args()
    sys.exit(asyncio.run(main(args.model, args.duration, args.media)))
