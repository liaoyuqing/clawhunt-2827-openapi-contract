"""Safety: the oasdiff bootstrap must verify sha256 and the reported version."""
from __future__ import annotations

import hashlib
import importlib.util
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_module():
    spec = importlib.util.spec_from_file_location(
        'bootstrap_oasdiff', str(ROOT / 'scripts' / 'bootstrap_oasdiff.py')
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules['bootstrap_oasdiff'] = module
    spec.loader.exec_module(module)
    return module


bootstrap = _load_module()


def test_every_published_asset_has_a_pinned_sha256():
    assets = bootstrap.SHA256_BY_ASSET
    assert assets, 'no sha256 pinned'
    for name, digest in assets.items():
        assert name.startswith('oasdiff_1.42.0_'), name
        assert name.endswith('.tar.gz'), name
        assert len(digest) == 64 and all(c in '0123456789abcdef' for c in digest), name


def test_pinned_windows_amd64_digests_match_the_official_release():
    # oasdiff 1.42.0 official checksums.txt
    assert bootstrap.SHA256_BY_ASSET['oasdiff_1.42.0_windows_amd64.tar.gz'] == (
        'c21ac4963a53db2429740608df996ee97a29db91664b5b5fedccbe06ba8560ac'
    )
    assert bootstrap.SHA256_BY_BINARY['oasdiff_1.42.0_windows_amd64.tar.gz'] == (
        'd05589d78ba81f58fb9a94724a7a4f7db911a39a40edbf1092925a15acc92162'
    )


def test_sha256_helper_detects_tampering(tmp_path):
    target = tmp_path / 'blob.bin'
    target.write_bytes(b'original payload')
    digest = bootstrap.sha256_file(target)
    assert len(digest) == 64
    target.write_bytes(b'tampered payload')
    assert bootstrap.sha256_file(target) != digest


def test_install_rejects_a_binary_with_the_wrong_sha256(tmp_path, monkeypatch):
    archive = tmp_path / 'oasdiff_1.42.0_windows_amd64.tar.gz'
    archive.write_bytes(b'not a real archive')
    # the digest table is consulted for the archive name, so the mismatch is detected
    # before anything is extracted or copied into the destination.
    with pytest.raises(SystemExit):
        bootstrap.install(archive, tmp_path / 'dest')
    assert not (tmp_path / 'dest').exists() or not list((tmp_path / 'dest').glob('oasdiff*'))


def test_verify_archive_rejects_a_tampered_download(tmp_path):
    archive = tmp_path / 'oasdiff_1.42.0_windows_amd64.tar.gz'
    archive.write_bytes(b'tampered payload that is not the published archive')
    with pytest.raises(SystemExit) as excinfo:
        bootstrap.verify_archive(archive)
    message = str(excinfo.value)
    assert 'sha256 mismatch' in message
    assert bootstrap.SHA256_BY_ASSET['oasdiff_1.42.0_windows_amd64.tar.gz'] in message


def test_install_refuses_a_tampered_archive_and_installs_nothing(tmp_path):
    archive = tmp_path / 'oasdiff_1.42.0_windows_amd64.tar.gz'
    archive.write_bytes(b'tampered payload')
    dest = tmp_path / 'dest'
    with pytest.raises(SystemExit):
        bootstrap.install(archive, dest)
    installed = list(dest.glob('oasdiff*')) if dest.exists() else []
    assert installed == [], 'a rejected archive must not leave a binary behind'


def test_live_oasdiff_binary_matches_the_pinned_windows_amd64_digest():
    """The oasdiff binary in use must hash to the digest pinned in the bootstrap.

    This is the end-to-end proof that the pinned constant describes the real
    release artefact and not a value copied blindly from somewhere else.
    """
    binary = os.environ.get('OASDIFF_BIN') or shutil.which('oasdiff')
    if not binary or not Path(binary).exists():
        pytest.skip('set OASDIFF_BIN or put oasdiff on PATH')
    binary = Path(binary)
    if binary.name.lower() != 'oasdiff.exe':
        pytest.skip('the pinned windows_amd64 digest applies to oasdiff.exe')
    digest = bootstrap.sha256_file(binary)
    assert digest == bootstrap.SHA256_BY_BINARY['oasdiff_1.42.0_windows_amd64.tar.gz']
    version = bootstrap.read_version(binary)
    assert bootstrap.EXPECTED_VERSION_STRING in version


def test_version_string_is_enforced():
    assert bootstrap.EXPECTED_VERSION_STRING == 'oasdiff version 1.42.0'


def test_asset_name_covers_the_published_platforms(monkeypatch):
    cases = [
        ('Windows', 'AMD64', 'oasdiff_1.42.0_windows_amd64.tar.gz'),
        ('Windows', 'ARM64', 'oasdiff_1.42.0_windows_arm64.tar.gz'),
        ('Linux', 'x86_64', 'oasdiff_1.42.0_linux_amd64.tar.gz'),
        ('Linux', 'aarch64', 'oasdiff_1.42.0_linux_arm64.tar.gz'),
        ('Darwin', 'arm64', 'oasdiff_1.42.0_darwin_all.tar.gz'),
    ]
    for system, machine, expected in cases:
        monkeypatch.setattr(bootstrap.platform, 'system', lambda s=system: s)
        monkeypatch.setattr(bootstrap.platform, 'machine', lambda m=machine: m)
        assert bootstrap.asset_name() == expected
        assert expected in bootstrap.SHA256_BY_ASSET


def test_unsupported_platform_is_rejected(monkeypatch):
    monkeypatch.setattr(bootstrap.platform, 'system', lambda: 'Plan9')
    with pytest.raises(SystemExit):
        bootstrap.asset_name()
