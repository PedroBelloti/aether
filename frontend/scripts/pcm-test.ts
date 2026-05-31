// Teste das conversões PCM puras (renderer/voice/pcm.ts) — roda em node via tsx,
// sem depender de Web Audio. Valida a matemática que o canal de voz usa.
//   pnpm tsx scripts/pcm-test.ts
import {
  bytesToInt16,
  float32ToInt16,
  int16ToBytes,
  int16ToFloat32,
} from '../src/renderer/voice/pcm';

let passed = 0;
let failed = 0;

function check(name: string, cond: boolean, detail = ''): void {
  if (cond) {
    passed++;
    console.log(`  ✓ ${name}`);
  } else {
    failed++;
    console.log(`  ✗ ${name}  ${detail}`);
  }
}

console.log('float32ToInt16:');
{
  const out = float32ToInt16(new Float32Array([0, 1, -1, 0.5, -0.5, 2, -2]));
  check('0 → 0', out[0] === 0);
  check('1.0 → 32767', out[1] === 32767, `got ${out[1]}`);
  check('-1.0 → -32768', out[2] === -32768, `got ${out[2]}`);
  check('0.5 ≈ 16383', out[3] === 16383 || out[3] === 16384, `got ${out[3]}`);
  check('-0.5 ≈ -16384', out[4] === -16384, `got ${out[4]}`);
  check('clip 2.0 → 32767', out[5] === 32767, `got ${out[5]}`);
  check('clip -2.0 → -32768', out[6] === -32768, `got ${out[6]}`);
}

console.log('int16ToFloat32:');
{
  const out = int16ToFloat32(new Int16Array([0, 32767, -32768]));
  check('0 → 0', out[0] === 0);
  check('32767 → ~1.0', Math.abs(out[1]! - 1) < 1e-6, `got ${out[1]}`);
  check('-32768 → -1.0', out[2] === -1, `got ${out[2]}`);
}

console.log('roundtrip float→int16→float (tolerância 1/32767):');
{
  const src = new Float32Array(2048);
  for (let i = 0; i < src.length; i++) src[i] = Math.sin(i / 12) * 0.9;
  const back = int16ToFloat32(float32ToInt16(src));
  let maxErr = 0;
  for (let i = 0; i < src.length; i++) maxErr = Math.max(maxErr, Math.abs(src[i]! - back[i]!));
  check('erro máx < 1/32767', maxErr < 1 / 32767 + 1e-7, `maxErr=${maxErr}`);
}

console.log('bytesToInt16 (little-endian):');
{
  const i = bytesToInt16(new Uint8Array([0x00, 0x01, 0xff, 0x7f, 0x00, 0x80]));
  check('[00 01] → 256', i[0] === 256, `got ${i[0]}`);
  check('[ff 7f] → 32767', i[1] === 32767, `got ${i[1]}`);
  check('[00 80] → -32768', i[2] === -32768, `got ${i[2]}`);

  const odd = bytesToInt16(new Uint8Array([0x10, 0x00, 0x99]));
  check('comprimento ímpar descarta byte solto', odd.length === 1 && odd[0] === 16, `len=${odd.length} v=${odd[0]}`);

  // byteOffset ímpar força cópia alinhada.
  const backing = new Uint8Array([0xaa, 0x00, 0x01]);
  const view = backing.subarray(1); // offset 1 (ímpar)
  const aligned = bytesToInt16(view);
  check('byteOffset ímpar → cópia correta', aligned[0] === 256, `got ${aligned[0]}`);
}

console.log('int16ToBytes ↔ bytesToInt16 roundtrip:');
{
  const samples = new Int16Array([0, 1, -1, 12345, -12345, 32767, -32768]);
  const round = bytesToInt16(int16ToBytes(samples));
  let ok = round.length === samples.length;
  for (let i = 0; i < samples.length; i++) ok &&= round[i] === samples[i];
  check('roundtrip preserva amostras', ok);
}

console.log(`\n=== ${passed} passou, ${failed} falhou ===`);
process.exit(failed === 0 ? 0 : 1);
