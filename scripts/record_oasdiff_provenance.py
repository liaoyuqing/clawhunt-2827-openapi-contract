"""Record the verified oasdiff provenance (digest, version, rejection proof)."""
from __future__ import annotations

import importlib.util
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / 'evidence' / 'logs'
LOGS.mkdir(parents=True, exist_ok=True)


def load():
    spec = importlib.util.spec_from_file_location(
        'bootstrap_oasdiff', str(ROOT / 'scripts' / 'bootstrap_oasdiff.py')
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules['bootstrap_oasdiff'] = module
    spec.loader.exec_module(module)
    return module


def main():
    bootstrap = load()
    lines = []
    lines.append('pinned oasdiff release: ' + bootstrap.VERSION)
    lines.append('expected version string : ' + bootstrap.EXPECTED_VERSION_STRING)
    lines.append('')
    lines.append('pinned sha256 of every published 1.42.0 asset:')
    for name, digest in sorted(bootstrap.SHA256_BY_ASSET.items()):
        lines.append('  ' + digest + '  ' + name)
    lines.append('')

    binary = os.environ.get('OASDIFF_BIN') or shutil.which('oasdiff')
    if binary and Path(binary).exists():
        digest = bootstrap.sha256_file(Path(binary))
        shown = Path(binary).name if Path(binary).parent == Path(binary).anchor else '<path>/' + Path(binary).name
        lines.append('oasdiff binary in use   : ' + shown)
        lines.append('oasdiff binary sha256   : ' + digest)
        pinned = bootstrap.SHA256_BY_BINARY.get('oasdiff_1.42.0_windows_amd64.tar.gz')
        if Path(binary).name.lower() == 'oasdiff.exe' and pinned:
            lines.append('matches pinned digest  : ' + str(digest == pinned))
        lines.append('oasdiff --version       : ' + bootstrap.read_version(Path(binary)).strip())
    lines.append('')

    # negative control: a tampered archive must be refused and must install nothing
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / 'oasdiff_1.42.0_windows_amd64.tar.gz'
        archive.write_bytes(b'tampered payload')
        dest = Path(tmp) / 'dest'
        try:
            bootstrap.install(archive, dest)
            lines.append('tampered archive       : ACCEPTED (unexpected!)')
        except SystemExit as exc:
            lines.append('tampered archive       : REJECTED -> ' + str(exc))
        installed = list(dest.glob('oasdiff*')) if dest.exists() else []
        lines.append('binary left behind      : ' + (str(installed) if installed else 'none'))

    text = chr(10).join(lines) + chr(10)
    (LOGS / 'oasdiff-provenance.txt').write_text(text, encoding='utf-8')
    print(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
