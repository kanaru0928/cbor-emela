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
  Boolean(value: Bool)
  Integer(value: Int64)
  Single(value: Float)
  Double(value: Float)
  Binary(value: Bytes)
  Text(value: String)
  ArrayValue(items: List[Value])
  ObjectValue(fields: List[(String, Value)])
  Tagged(tag: Int64, item: Value)
} derive Eq

pub fn parse(body: Bytes, max_bytes: Int, max_depth: Int) -> Value fails InvalidCbor
pub fn encode(value: Value, max_bytes: Int, max_depth: Int) -> Bytes fails InvalidCbor
```

Both limits are required, positive and inclusive.
`max_bytes` counts encoded bytes, including headers.
The root has depth 1.
Array elements, map values and tagged items each add one level.
String chunks do not add depth.
Callers must separately bound the input while receiving it.

- Integers cover the signed 64-bit range.
  Tags accept nonnegative `Int64` numbers and leave their interpretation to the caller.
- Maps preserve field order and require unique UTF-8 text keys.
  Byte strings stay binary.
  Each chunk of an indefinite text string must independently contain valid UTF-8.
- The decoder accepts definite and indefinite strings, arrays and maps.
  The encoder uses definite lengths and the shortest integer, tag and length headers.
  Undefined decodes to `NullValue`, which encodes as null.
- Half precision expands to `Single`.
  `Single` writes binary32 with ties rounded to even, and `Double` writes binary64.
  Signed zero and infinities survive conversion.
  NaNs encode as quiet NaNs without preserving their sign or payload.
- Malformed input, trailing data, unsupported values, duplicate keys and limit violations raise `InvalidCbor`.

## Verification

Run `emela check` and `emela test`.
Tests include [RFC 8949 Appendix A](https://www.rfc-editor.org/rfc/rfc8949#appendix-A) examples, invalid encodings, limit boundaries and deeply nested values.

### CBOR test vector coverage

GitHub Actions verifies the checksum of [cbor/test-vectors Appendix A](https://github.com/cbor/test-vectors/blob/aba89b653e484bc8573c22f3ff35641d79dfd8c1/appendix_a.json) (RFC 7049) and reports the percentage and unsupported inputs in the job summary.
To run the same 82 vectors locally, pipe the JSON into the Emela program from the repository root.

```sh
curl -fsSL https://raw.githubusercontent.com/cbor/test-vectors/aba89b653e484bc8573c22f3ff35641d79dfd8c1/appendix_a.json | emela run src/internal/vector_coverage.emel
```

A vector counts as supported if decoding and re-encoding reproduce the input bytes, allowing definite lengths and expansion of half precision to binary32.
For example, undefined (`f7`) counts as unsupported because it becomes null (`f6`).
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
For example, the library preserves tags instead of interpreting tagged integers or validating date contents.
As with the older suite, only measurement errors fail the coverage step.

The fixture converter uses Node.js 24 and `cbor2` to read the suite's CBOR files.
Emela checks the original inputs against the converted expectations.
Run the following commands from the repository root.

```sh
npm ci --prefix scripts/wg --ignore-scripts
mkdir -p target/wg
curl -fsSL https://codeload.github.com/cbor-wg/cbor-test-vectors/tar.gz/7e84843b646676a715d4da21c719f263e4c43440 | tar -xz --strip-components=1 -C target/wg
node scripts/wg/fixtures.mjs target/wg/tests | emela run src/internal/wg_coverage.emel
```
