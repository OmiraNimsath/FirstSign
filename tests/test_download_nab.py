"""Exercise the NAB download without contacting GitHub."""

from hashlib import sha256
from io import BytesIO

import pytest

from data import download_nab as nab

METRIC = "data/realAWSCloudwatch/example.csv"
CSV = b"timestamp,value\n2026-01-01 00:00:00,10\n"
DIGEST = sha256(CSV).hexdigest()


def test_pinned_manifest_covers_cloudwatch_and_labels():
    files = nab.read_manifest(nab.MANIFEST)
    assert nab.LABELS in files
    assert len(files) == 18


@pytest.mark.parametrize(
    "bad_entry",
    [
        f"{DIGEST}  ../outside.csv",
        f"{DIGEST}  data/realAWSCloudwatch/../outside.csv",
        "invalid  data/realAWSCloudwatch/another.csv",
        f"{DIGEST}  {nab.LABELS}",
    ],
)
def test_rejects_invalid_manifest(tmp_path, bad_entry):
    path = tmp_path / "nab.sha256"
    path.write_text(
        f"{DIGEST}  {nab.LABELS}\n{DIGEST}  {METRIC}\n{bad_entry}\n", encoding="ascii"
    )
    with pytest.raises(ValueError):
        nab.read_manifest(path)


@pytest.mark.parametrize("name", [METRIC, nab.LABELS])
def test_rejects_incomplete_manifest(tmp_path, name):
    path = tmp_path / "nab.sha256"
    path.write_text(f"{DIGEST}  {name}\n", encoding="ascii")
    with pytest.raises(ValueError, match="Expected both"):
        nab.read_manifest(path)


def test_download_reuses_valid_files_and_repairs_corruption(tmp_path, monkeypatch):
    payloads = {METRIC: CSV, nab.LABELS: b'{"realAWSCloudwatch/example.csv": []}'}
    manifest = tmp_path / "nab.sha256"
    manifest.write_text(
        "".join(
            f"{sha256(content).hexdigest()}  {name}\n"
            for name, content in payloads.items()
        ),
        encoding="ascii",
    )
    root = tmp_path / "nab"
    requests = []

    def fetch(url, timeout):
        name = url.removeprefix(f"{nab.BASE_URL}/")
        requests.append(name)
        return BytesIO(payloads[name])

    monkeypatch.setattr(nab, "MANIFEST", manifest)
    monkeypatch.setattr(nab, "DESTINATION", root)
    monkeypatch.setattr(nab, "urlopen", fetch)

    nab.main()
    assert requests == [METRIC, nab.LABELS]
    assert (root / nab.LABELS).read_bytes() == payloads[nab.LABELS]

    requests.clear()
    nab.main()
    assert requests == []

    (root / METRIC).write_bytes(b"corrupt")
    nab.main()
    assert requests == [METRIC]
    assert (root / METRIC).read_bytes() == CSV


def test_mismatch_preserves_existing_file(tmp_path, monkeypatch):
    target = tmp_path / METRIC
    target.parent.mkdir(parents=True)
    target.write_bytes(b"old data")
    monkeypatch.setattr(nab, "urlopen", lambda url, timeout: BytesIO(b"truncated"))

    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        nab.download_file(tmp_path, METRIC, DIGEST)
    assert target.read_bytes() == b"old data"
