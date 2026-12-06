"""Prepare the Brotli site using the November release as the content control.

Requires Python's brotli module and the brotli encoder from Unity 6000.3.24f1.
The output directory must be new. Cache entries are accepted only when decoding
them gives the exact original payload.
"""
import argparse
import gzip
import hashlib
from pathlib import Path
import subprocess
import tempfile
import zipfile

import brotli

CONTROL_SHA256 = "d38f1053f570755b394e0fe3311c9afffdd0adf6f5b1df12e1c33fb2e4d48206"
STREAMS = ("Web.data.unityweb", "Web.wasm.unityweb", "Web.framework.js.unityweb")


def encode(original, encoder, cache_file):
    if cache_file.is_file():
        cached = cache_file.read_bytes()
        if brotli.decompress(cached) == original:
            return cached
    with tempfile.TemporaryDirectory(dir=cache_file.parent) as staging:
        raw = Path(staging) / "input"
        result = Path(staging) / "output"
        raw.write_bytes(original)
        subprocess.run(
            [str(encoder), "-i", str(raw), "-o", str(result),
             "--comment", "UnityWeb Compressed Content (brotli)"],
            check=True,
        )
        encoded = result.read_bytes()
        if brotli.decompress(encoded) != original:
            raise ValueError("Unity encoder round trip failed")
        result.replace(cache_file)
        return encoded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("control-zip", "unity-web", "encoder", "cache", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    if hashlib.sha256(args.control_zip.read_bytes()).hexdigest() != CONTROL_SHA256:
        raise ValueError("Expected the November 15 Gzip release archive")
    if args.output.exists():
        raise FileExistsError(args.output)
    (args.cache / "Build").mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Publish a complete directory only after all inputs pass validation.
    with tempfile.TemporaryDirectory(dir=args.output.parent) as staging:
        site = Path(staging) / "site"
        (site / "Build").mkdir(parents=True)
        with zipfile.ZipFile(args.control_zip) as control:
            html = control.read("index.html")
            if html != (args.unity_web / "index.html").read_bytes():
                raise ValueError("Unity template output differs from control")
            (site / "index.html").write_bytes(html)
            loader = Path("Build/Web.loader.js")
            (site / loader).write_bytes((args.unity_web / loader).read_bytes())
            for name in STREAMS:
                relative = Path("Build") / name
                original = gzip.decompress(control.read(relative.as_posix()))
                encoded = (args.unity_web / relative).read_bytes()
                if brotli.decompress(encoded) != original:
                    encoded = encode(original, args.encoder, args.cache / relative)
                    print(f"Encoded November release payload: {name}")
                else:
                    print(f"Verified Unity build payload: {name}")
                (site / relative).write_bytes(encoded)
        site.rename(args.output)


if __name__ == "__main__":
    main()
