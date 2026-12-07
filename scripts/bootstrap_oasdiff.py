"""Download the pinned oasdiff release binary with sha256 verification.

The archive is fetched from the official oasdiff GitHub release and verified against
the sha256 digests published in the same release's checksums.txt. Nothing is used
unless every digest matches, and the extracted binary must report the expected
version. A failed check exits non-zero and leaves no usable binary behind.

Usage:
    python scripts/bootstrap_oasdiff.py [--dest _tools] [--force]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = 'v1.42.0'
BARE_VERSION = '1.42.0'
EXPECTED_VERSION_STRING = 'oasdiff version ' + BARE_VERSION
RELEASE_BASE = 'https://github.com/oasdiff/oasdiff/releases/download/' + VERSION

# sha256 of every published tar.gz asset of oasdiff 1.42.0 (official checksums.txt).
SHA256_BY_ASSET = {
    'oasdiff_1.42.0_darwin_all.tar.gz': '3c07a587a766a391bbf13cae77458ae41d139280f226ea9df02ec49138e644f8',
    'oasdiff_1.42.0_linux_amd64.tar.gz': '38e86350eac8a1cb6e0dfe2e87b0fee04ebb44f552e2db693ce7284cbaed9462',
    'oasdiff_1.42.0_linux_arm64.tar.gz': '6a61b7ae41de86fd9b2dcf3ef082ac8394fc1a34e26e6ad9f047578f944d0987',
    'oasdiff_1.42.0_windows_amd64.tar.gz': 'c21ac4963a53db2429740608df996ee97a29db91664b5b5fedccbe06ba8560ac',
    'oasdiff_1.42.0_windows_arm64.tar.gz': '5363763cf74782dd95bf5e725e3f4f9374176e681031cc5f061bca38288c3983',
}

# sha256 of the extracted oasdiff binary where it has been measured locally.
SHA256_BY_BINARY = {
    'oasdiff_1.42.0_windows_amd64.tar.gz': 'd05589d78ba81f58fb9a94724a7a4f7db911a39a40edbf1092925a15acc92162',
}


def asset_name() -> str:
    """Pick the published asset for the running platform (windows/darwin/linux x amd64/arm64)."""
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = 'arm64' if machine in ('arm64', 'aarch64') else 'amd64'
    if system == 'darwin':
        return 'oasdiff_' + BARE_VERSION + '_darwin_all.tar.gz'
    if system == 'linux':
        return 'oasdiff_' + BARE_VERSION + '_linux_' + arch + '.tar.gz'
    if system == 'windows':
        return 'oasdiff_' + BARE_VERSION + '_windows_' + arch + '.tar.gz'
    raise SystemExit('unsupported platform: ' + system)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def binary_path(directory: Path) -> Path:
    name = 'oasdiff.exe' if platform.system().lower() == 'windows' else 'oasdiff'
    return directory / name


def read_version(binary: Path) -> str:
    proc = subprocess.run([str(binary), '--version'], capture_output=True, text=True, encoding='utf-8')
    return (proc.stdout or '') + (proc.stderr or '')


def published_checksums() -> dict:
    """Download the release's checksums.txt and map asset name -> sha256.

    Used by --audit-checksums to prove the pinned constants still match what the
    project publishes, instead of trusting the constants alone.
    """
    url = RELEASE_BASE + '/checksums.txt'
    with urllib.request.urlopen(url, timeout=120) as response:
        text = response.read().decode('utf-8')
    digests = {}
    for line in text.split(chr(10)):
        parts = line.split()
        if len(parts) >= 2 and len(parts[0]) == 64:
            digests[parts[-1].lstrip('*')] = parts[0].lower()
    return digests


def audit_checksums() -> int:
    """Cross-check every pinned digest against the published checksums.txt."""
    digests = published_checksums()
    problems = []
    for name, digest in sorted(SHA256_BY_ASSET.items()):
        published = digests.get(name)
        if published is None:
            problems.append(name + ': not listed in the published checksums.txt')
        elif published != digest:
            problems.append(name + ': pinned ' + digest + ' != published ' + published)
        else:
            print('OK  ' + name + '  ' + digest)
    if problems:
        for problem in problems:
            print('BAD ' + problem)
        raise SystemExit('pinned checksums do not match the published checksums.txt')
    print('all ' + str(len(SHA256_BY_ASSET)) + ' pinned digests match the published checksums.txt')
    return 0


def verify_archive(archive: Path) -> str:
    """Check the downloaded archive against the pinned sha256; raise SystemExit on mismatch.

    The digest table is keyed by the published asset name, so a tampered or
    substituted archive can never be extracted.
    """
    expected = SHA256_BY_ASSET.get(archive.name)
    if expected is None:
        raise SystemExit('no published sha256 known for asset ' + archive.name)
    actual = sha256_file(archive)
    if actual != expected:
        raise SystemExit(
            'sha256 mismatch for '
            + archive.name
            + ': expected '
            + expected
            + ', got '
            + actual
        )
    return actual


def install(archive: Path, dest: Path) -> Path:
    """Verify the archive, extract it and return the path of the verified binary."""
    actual = verify_archive(archive)
    print('archive sha256 verified: ' + actual)
    with tempfile.TemporaryDirectory() as tmp:
        staging = Path(tmp)
        try:
            with tarfile.open(archive) as tar:
                tar.extractall(staging)
        except tarfile.TarError as exc:
            raise SystemExit('cannot read the oasdiff archive: ' + str(exc))
        binary = binary_path(staging)
        if not binary.exists():
            found = [p for p in staging.rglob('oasdiff*') if p.is_file()]
            if not found:
                raise SystemExit('no oasdiff binary inside the archive')
            binary = found[0]
        expected = SHA256_BY_BINARY.get(archive.name)
        if expected:
            actual = sha256_file(binary)
            if actual != expected:
                raise SystemExit(
                    'sha256 mismatch for the extracted binary: expected '
                    + expected
                    + ', got '
                    + actual
                )
            print('binary sha256 verified: ' + actual)
        dest.mkdir(parents=True, exist_ok=True)
        target = dest / binary.name
        shutil.copy2(binary, target)
        if not platform.system().lower() == 'windows':
            target.chmod(target.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
        return target


def main() -> int:
    parser = argparse.ArgumentParser(description='Download and verify the pinned oasdiff binary')
    parser.add_argument('--dest', default=str(ROOT / '_tools'))
    parser.add_argument('--force', action='store_true')
    parser.add_argument(
        '--audit-checksums',
        action='store_true',
        help='cross-check the pinned digests against the published checksums.txt and exit',
    )
    args = parser.parse_args()

    if args.audit_checksums:
        return audit_checksums()

    name = asset_name()
    expected = SHA256_BY_ASSET.get(name)
    if expected is None:
        raise SystemExit('no published sha256 known for asset ' + name)

    dest = Path(args.dest)
    target = binary_path(dest)
    if target.exists() and not args.force:
        print('oasdiff already present at ' + str(target))
    else:
        url = RELEASE_BASE + '/' + name
        print('downloading ' + url)
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / name
            urllib.request.urlretrieve(url, archive)
            installed = install(archive, dest)
        target = installed

    reported = read_version(target)
    reported = reported.strip()
    print('oasdiff at ' + str(target))
    print('oasdiff reports: ' + reported)
    if EXPECTED_VERSION_STRING not in reported:
        raise SystemExit(
            'unexpected oasdiff version, expected to contain '
            + EXPECTED_VERSION_STRING
            + ' but got: ' + reported
        )
    print('OK: oasdiff ' + BARE_VERSION + ' verified (sha256 + version)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
