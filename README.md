# cbor-emela

A [CBOR](https://www.rfc-editor.org/rfc/rfc8949) library for Emela 0.29.2 with no external dependencies.
It reads one item into a recursive value and writes definite-length CBOR.

## Usage

The Pome name is `github.com/kanaru0928/cbor-emela`.
Import it as `CborEmela` in a dependent Pome or as `Lib` in this repository's tests.
The supported API is in the root module.
Modules under `CborEmela.Internal` may change without notice.

```emela
import CborEmela.{Value, InvalidCbor, Tagged, Integer}
import Std.Bytes.{Bytes}

fn round_trip(body: Bytes) -> Bytes fails InvalidCbor {
  value = CborEmela.parse(body, 16777216, 128)
  CborEmela.encode(value, 16777216, 128)
}

fn main() {
  body = Bytes.hex("c101")
  assert CborEmela.parse(body, 2, 2) == Tagged(1, Integer(1))
  assert round_trip(body) == body
}
```

## API

```emela
pub error InvalidCbor

pub enum Value {
  NullValue
  Undefined
  Simple(code: Int)
  BigInteger(negative: Bool, magnitude: Bytes)
  NaNBits(bits: Bytes)
  Half(value: Float)
  Boolean(value: Bool)
  Integer(value: Int64)
  Single(value: Float)
  Double(value: Float)
  Binary(value: Bytes)
  Text(value: String)
  ArrayValue(items: List[Value])
  ObjectValue(fields: List[(String, Value)])
  MapValue(entries: List[(Value, Value)])
  Tagged(tag: Int64, item: Value)
} derive Eq

pub fn parse(body: Bytes, max_bytes: Int, max_depth: Int) -> Value fails InvalidCbor
pub fn encode(value: Value, max_bytes: Int, max_depth: Int) -> Bytes fails InvalidCbor
```

Both limits are required, positive and inclusive.
`max_bytes` counts encoded bytes, including headers.
The root has depth 1.
Array elements, map keys, map values and tagged items each add one level.
String chunks do not add depth.
Callers must separately bound the input while receiving it.

- `Integer` covers the signed 64-bit range.
  Larger values use `BigInteger(negative, magnitude)` with unsigned big-endian bytes representing `n`.
  The value is `n` for positive integers and `-1 - n` for negative integers.
  Tags 2 and 3 with byte strings are interpreted as integers.
  Leading zeros are removed and the encoder uses major types 0 and 1 whenever possible.
  A bignum that needs a tag and a byte string occupies two depth levels.
  Tag numbers must fit a nonnegative `Int64`.
- Both `parse` and `encode` require text for tag 0 and an integer or floating-point value for tag 1.
  The type check does not validate date syntax or timestamp ranges.
- Maps preserve entry order.
  Empty maps and maps with only text keys decode to `ObjectValue`.
  Other maps decode to `MapValue`, which accepts any key type.
  Duplicate keys are rejected by comparing their re-encoded bytes, including float widths and map order.
  Byte strings stay binary.
  Each chunk of an indefinite text string must independently contain valid UTF-8.
- The decoder accepts definite and indefinite strings, arrays and maps.
  The encoder uses definite lengths and the shortest integer, tag and length headers.
  `Undefined` and `NullValue` are distinct.
  `Simple` accepts codes 0–19 and 32–255.
- `Half`, `Single` and `Double` preserve binary16, binary32 and binary64 widths respectively.
  Conversion to narrower widths rounds ties to even.
  Signed zero and infinities survive conversion.
  Decoded NaNs use `NaNBits` with 2, 4 or 8 big-endian IEEE 754 bytes, excluding the CBOR header.
  This preserves the sign, signaling bit and payload.
  Encoding rejects other lengths and non-NaN bit patterns.
  Passing a numeric NaN to `Half`, `Single` or `Double` produces a quiet NaN in that width.
- Malformed input, trailing data, unsupported values, duplicate keys and limit violations raise `InvalidCbor`.

## Project layout

- `src/lib.emel` defines the public API and traverses nested values using explicit stacks.
- `src/internal/reader.emel` reads CBOR arguments, strings and container lengths.
- `src/internal/writer.emel` emits CBOR headers and payloads within the output budget.
- `src/internal/wire.emel` shares byte and numeric operations between the reader and writer.
  `src/internal/ieee754.emel` handles floating-point conversion.
- `test/` contains the unit tests and their shared assertions.
- `src/internal/coverage/` runs the external vector suites.
  `scripts/wg/` converts the Working Group fixtures to JSON.

## Verification

Run `emela check` and `emela test`.
Tests include [RFC 8949 Appendix A](https://www.rfc-editor.org/rfc/rfc8949#appendix-A) examples, invalid encodings, limit boundaries and deeply nested values.

### CBOR test vector coverage

GitHub Actions verifies the checksum of [cbor/test-vectors Appendix A](https://github.com/cbor/test-vectors/blob/aba89b653e484bc8573c22f3ff35641d79dfd8c1/appendix_a.json) (RFC 7049) and reports the percentage and unsupported inputs in the job summary.
To run the same 82 vectors locally, pipe the JSON into the Emela program from the repository root.

```sh
curl -fsSL https://raw.githubusercontent.com/cbor/test-vectors/aba89b653e484bc8573c22f3ff35641d79dfd8c1/appendix_a.json | emela run src/internal/coverage/appendix_a.emel
```

A vector counts as supported if decoding and re-encoding reproduce the input bytes, allowing conversion to definite lengths.
The old `f818` vector is rejected because [RFC 8949 section 3.3](https://www.rfc-editor.org/rfc/rfc8949#section-3.3) requires a code of at least 32 after `f8`.
The percentage is informational.
An incomplete measurement or a failure in the regular test suite fails CI.

### CBOR Working Group vectors

CI also runs the [CBOR Working Group suite](https://github.com/cbor-wg/cbor-test-vectors/tree/7e84843b646676a715d4da21c719f263e4c43440/tests) separately.
Its 1,381 vectors overlap with the older Appendix A examples.
The summary reports three independent pass rates, and the expandable lists identify failures by file and one-based case number.

- **Decode** compares 1,334 inputs with the supplied values.
  Float comparisons distinguish signed zero and accept any NaN payload.
- **Encode** encodes the supplied values for the 693 cases where the suite expects identical bytes.
- **Reject** checks that 47 negative cases raise `InvalidCbor`.

These rates measure agreement with the selected vectors.
RFC 8949 requirements do not map one-to-one to these cases.
Unsupported values count as failures.
As with the older suite, only measurement errors fail the coverage step.

The fixture converter uses Node.js 24 and `cbor2` to read the suite's CBOR files.
Emela checks the original inputs against the converted expectations.
Run the following commands from the repository root.

```sh
npm ci --prefix scripts/wg --ignore-scripts
mkdir -p target/wg
curl -fsSL https://codeload.github.com/cbor-wg/cbor-test-vectors/tar.gz/7e84843b646676a715d4da21c719f263e4c43440 | tar -xz --strip-components=1 -C target/wg
node scripts/wg/fixtures.mjs target/wg/tests | emela run src/internal/coverage/working_group.emel
```
