"""Download the pinned oasdiff release binary into _tools/ (convenience helper)."""
from __future__ import annotations

import os
import platform
import stat
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = 'v1.42.0'


def asset_name():
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = 'arm64' if machine in ('arm64', 'aarch64') else 'amd64'
    os_name = {'windows': 'windows', 'darwin': 'darwin', 'linux': 'linux'}.get(system)
    if os_name is None:
        raise SystemExit('unsupported platform: ' + system)
    return 'oasdiff_1.42.0_' + os_name + '_' + arch + '.tar.gz'


def main():
    if os.environ.get('OASDIFF_BIN') and Path(os.environ['OASDIFF_BIN']).exists():
        print('OASDIFF_BIN already set:', os.environ['OASDIFF_BIN'])
        return 0
    name = asset_name()
    url = 'https://github.com/oasdiff/oasdiff/releases/download/' + VERSION + '/' + name
    dest = ROOT / '_tools'
    dest.mkdir(exist_ok=True)
    archive = dest / name
    print('downloading', url)
    urllib.request.urlretrieve(url, archive)
    with tarfile.open(archive) as tar:
        tar.extractall(dest)
    exe = dest / ('oasdiff.exe' if platform.system().lower() == 'windows' else 'oasdiff')
    if not platform.system().lower() == 'windows':
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    print('oasdiff ready ->', exe)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
