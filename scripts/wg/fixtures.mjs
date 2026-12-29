import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { decode, getEncoded, Simple, Tag } from 'cbor2';

const hex = bytes => Buffer.from(bytes).toString('hex');

// Preserve CBOR types that JSON would merge, round, or discard.
function value(v) {
  if (v === undefined) return ['undefined'];
  if (v instanceof Simple) return ['simple', v.value];
  if (v instanceof Tag && (v.tag === 2 || v.tag === 3) && v.contents instanceof Uint8Array) {
    return ['big', v.tag === 3, hex(v.contents)];
  }
  if (v instanceof Tag) return ['tag', String(v.tag), value(v.contents)];
  if (v instanceof Uint8Array) return ['bytes', hex(v)];
  if (v instanceof Map) {
    const kind = [...v.keys()].every(k => k instanceof String) ? 'object' : 'map';
    return [kind, ...Array.from(v, ([k, x]) => [value(k), value(x)])];
  }
  if (Array.isArray(v)) return ['array', ...v.map(value)];
  if (v instanceof Number || typeof v?.valueOf() === 'bigint') {
    const encoded = getEncoded(v);
    if (Number.isNaN(v.valueOf())) return ['nan', hex(encoded.subarray(1))];
    const head = encoded[0];
    if (head < 0xf9) {
      const n = BigInt(v.valueOf());
      if (BigInt.asIntN(64, n) !== n) {
        return ['big', n < 0n, (n < 0n ? ~n : n).toString(16).padStart(16, '0')];
      }
      return ['integer', String(n)];
    }
    const width = head === 0xfb ? 'double' : head === 0xfa ? 'single' : 'half';
    return [width, Object.is(v.valueOf(), -0) ? '-0' : String(v)];
  }
  assert(v === null || v instanceof String || typeof v === 'boolean');
  return v;
}

const root = process.argv[2];
const files = readdirSync(root, { recursive: true }).filter(f => f.endsWith('.cbor')).sort();
assert.equal(files.length, 13);
const vectors = files.flatMap(file => {
  // Only unpack the fixture. The encoded input stays opaque until Emela reads it.
  const suite = Object.fromEntries(decode(readFileSync(join(root, file)), {
    boxed: true, ignoreGlobalTags: true, maxDepth: 2048,
  }));
  return suite.tests.map((entry, i) => {
    const test = Object.fromEntries(entry);
    const fail = suite.fail || test.fail || false;
    assert(test.encoded instanceof Uint8Array);
    assert.equal(Object.hasOwn(test, 'decoded'), !fail);
    return {
      name: `${file} #${i + 1} ${test.description}`,
      hex: hex(test.encoded),
      fail,
      roundtrip: !fail && (test.roundtrip ?? true),
      decoded: fail ? null : value(test.decoded),
    };
  });
});
console.log(JSON.stringify(vectors));
