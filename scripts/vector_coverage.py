"""Measure how many Appendix A values survive decoding and re-encoding."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
REVISION = "aba89b653e484bc8573c22f3ff35641d79dfd8c1"
URL = f"https://raw.githubusercontent.com/cbor/test-vectors/{REVISION}/appendix_a.json"
SHA256 = "80e78dc2f53cfdc9836094791d09e84c6818edf380f7cdd4be26a5c2dc4e9f3a"


def expected_hex(vector, vectors):
    data = vector["hex"]
    if data.startswith("f9"):
        # Half precision expands to Single, including signed zero and infinities.
        (value,) = struct.unpack(">e", bytes.fromhex(data[2:]))
        return "fa" + struct.pack(">f", value).hex()
    if vector["roundtrip"] or data.startswith(("fa", "fb")):
        return data

    # Indefinite-length containers and strings are written with definite lengths.
    if "decoded" in vector:
        for other in vectors:
            if other["roundtrip"] and other.get("decoded") == vector["decoded"]:
                return other["hex"]
    return {
        "5f42010243030405ff": "450102030405",
        "7f657374726561646d696e67ff": "6973747265616d696e67",
        "bf6346756ef563416d7421ff": "a26346756ef563416d7421",
    }[data]


def measure(vectors):
    tests = ["import Lib", "import Std.Bytes"]
    for index, vector in enumerate(vectors):
        tests.append(f"""
@test
fn vector_{index}() {{
  value = Lib.parse(Bytes.hex("{vector['hex']}"), 1024, 128)
  assert Bytes.to_hex(Lib.encode(value, 1024, 128)) == "{expected_hex(vector, vectors)}"
}}
""")

    with tempfile.TemporaryDirectory() as directory:
        project = Path(directory)
        shutil.copy(ROOT / "Pome.toml", project)
        shutil.copytree(ROOT / "src", project / "src")
        (project / "test").mkdir()
        (project / "test/vectors.emel").write_text("\n".join(tests))
        run = subprocess.run(
            ["emela", "test", "--reporter", "plain"],
            cwd=project,
            stdout=subprocess.PIPE,
            text=True,
        )

    results = re.findall(
        r"^test Vectors\.vector_(\d+) \.\.\. (ok|FAILED)$", run.stdout, re.MULTILINE
    )
    failed = [int(i) for i, status in results if status == "FAILED"]
    complete = sorted(int(i) for i, _ in results) == list(range(len(vectors)))
    if not complete or run.returncode != int(bool(failed)):
        print(run.stdout)
        raise SystemExit("Could not collect a complete Appendix A test run")
    return [vectors[i] for i in failed]


def main():
    with urlopen(URL, timeout=30) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit("Unexpected appendix_a.json checksum")
    vectors = json.loads(data)
    failed = measure(vectors)
    total = len(vectors)
    passed = total - len(failed)
    lines = [
        f"## CBOR [Appendix A]({URL}) coverage",
        "",
        f"**{passed}/{total} ({passed / total:.1%})** supported · {len(failed)} unsupported",
        "",
        "Decode and re-encode, allowing definite lengths and half-to-single conversion.",
        "",
    ]
    if failed:
        lines.extend(["| Unsupported input (hex) | Value |", "|---|---|"])
        for vector in failed:
            value = vector.get("diagnostic", vector.get("decoded"))
            lines.append(f"| `{vector['hex']}` | `{value}` |")
    report = "\n".join(lines)
    print(report)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            print(report, file=summary)


if __name__ == "__main__":
    main()
