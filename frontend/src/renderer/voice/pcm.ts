// Conversões PCM puras entre Float32 (Web Audio) e Int16 (s16le do wire).
// Sem efeitos colaterais — testadas por script (scripts/pcm-test.ts).

// Float32 [-1,1] → Int16 [-32768,32767], com saturação (clamp) nas pontas.
// Negativos escalam por 0x8000 e positivos por 0x7fff (mapeamento simétrico
// padrão de PCM s16le).
export function float32ToInt16(input: Float32Array): Int16Array {
  const out = new Int16Array(input.length);
  for (let i = 0; i < input.length; i++) {
    const s = Math.max(-1, Math.min(1, input[i]!));
    out[i] = s < 0 ? Math.round(s * 0x8000) : Math.round(s * 0x7fff);
  }
  return out;
}

// Int16 → Float32 [-1,1].
export function int16ToFloat32(input: Int16Array): Float32Array {
  const out = new Float32Array(input.length);
  for (let i = 0; i < input.length; i++) {
    const v = input[i]!;
    out[i] = v < 0 ? v / 0x8000 : v / 0x7fff;
  }
  return out;
}

// Reinterpreta bytes crus (s16le) como Int16Array, com cópia alinhada quando o
// byteOffset não é par (Int16Array exige alinhamento de 2 bytes) ou o tamanho é
// ímpar (descarta o byte solto).
export function bytesToInt16(bytes: Uint8Array): Int16Array {
  const evenLen = bytes.byteLength - (bytes.byteLength % 2);
  if (bytes.byteOffset % 2 === 0) {
    return new Int16Array(bytes.buffer, bytes.byteOffset, evenLen / 2);
  }
  const copy = bytes.slice(0, evenLen);
  return new Int16Array(copy.buffer, 0, evenLen / 2);
}

// Int16Array → Uint8Array (view dos mesmos bytes) pra mandar no socket.
export function int16ToBytes(samples: Int16Array): Uint8Array {
  return new Uint8Array(samples.buffer, samples.byteOffset, samples.byteLength);
}
