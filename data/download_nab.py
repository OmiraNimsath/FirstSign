"""Download and verify the AWS CloudWatch subset of Numenta's NAB."""

import hashlib
import re
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

REVISION = "ea702d75cc2258d9d7dd35ca8e5e2539d71f3140"
BASE_URL = f"https://raw.githubusercontent.com/numenta/NAB/{REVISION}"
MANIFEST = Path(__file__).with_name("nab.sha256")
DESTINATION = MANIFEST.parent / "nab"
LABELS = "labels/combined_windows.json"


def read_manifest(path: Path) -> dict[str, str]:
    """Accept only the expected NAB paths, relative to the pinned revision."""
    files = {}
    for line in path.read_text(encoding="ascii").splitlines():
        digest, name = line.split()
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"Invalid SHA-256 for {name}")
        if name != LABELS and not re.fullmatch(
            r"data/realAWSCloudwatch/[\w-]+\.csv", name
        ):
            raise ValueError(f"Unexpected NAB path: {name}")
        if name in files:
            raise ValueError(f"Duplicate NAB path: {name}")
        files[name] = digest
    if LABELS not in files or len(files) < 2:
        raise ValueError("Expected both AWS metrics and anomaly windows")
    return files


def download_file(root: Path, name: str, digest: str) -> bool:
    """Return True for a fresh download and False for a verified cache hit."""
    target = root / name
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == digest:
        return False

    # Each file in this snapshot is under 150 KB. Verify before writing.
    with urlopen(f"{BASE_URL}/{name}", timeout=30) as response:
        content = response.read()
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch for {name}")

    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as folder:
        temp = Path(folder) / target.name
        temp.write_bytes(content)
        temp.replace(target)
    return True


def main() -> None:
    files = read_manifest(MANIFEST)
    downloaded = 0
    for name, digest in files.items():
        try:
            if download_file(DESTINATION, name, digest):
                downloaded += 1
        except (HTTPException, OSError, ValueError) as exc:
            raise SystemExit(f"Could not fetch {name}: {exc}") from exc
    print(f"Verified {len(files)} files in {DESTINATION} ({downloaded} downloaded).")


if __name__ == "__main__":
    main()
