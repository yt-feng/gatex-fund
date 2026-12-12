"""Install pinned Source Serif 4 fonts for Technology Frontiers PDF rendering."""

from __future__ import annotations

import hashlib
import time
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import urlopen


FONT_DIR = Path(__file__).resolve().parents[1] / ".local" / "frontier-fonts"
COMMIT = "80d3f8894c09c937bebfa9011247d2e1c79fd6f4"
BASE_URL = f"https://raw.githubusercontent.com/adobe-fonts/source-serif/{COMMIT}/TTF"
SHA256 = {
    "SourceSerif4-Regular.ttf": "e5a4ee6a3d87bb9024796be390c6771e2a0eb1883dae25effaf57ca01668e24b",
    "SourceSerif4-Semibold.ttf": "36db62940cb5728b12b1802476dc7fcf4c6c519a7bdd476ba23a4e555fc4655f",
    "SourceSerif4Display-Semibold.ttf": "ba711c7443224e9c95bc5fcd24a98f3d921e50b3873c27667884351067927a03",
}


def verify(name: str, data: bytes) -> None:
    if hashlib.sha256(data).hexdigest() != SHA256[name]:
        raise RuntimeError(f"Source Serif SHA-256 mismatch for {name}")


def download(name: str) -> bytes | None:
    for delay in (0, 1, 2):
        if delay:
            time.sleep(delay)
        try:
            with urlopen(f"{BASE_URL}/{name}", timeout=8) as response:
                return response.read(1024 * 1024)
        except HTTPError as error:
            if error.code not in (408, 429) and error.code < 500:
                break
        except (OSError, HTTPException):
            continue
    return None


def install(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    missing = []
    for name in SHA256:
        path = directory / name
        if path.is_file():
            verify(name, path.read_bytes())
        else:
            missing.append(name)

    # Keep incomplete downloads out of the renderer's search path.
    with TemporaryDirectory(dir=directory) as staging:
        for name in missing:
            data = download(name)
            if data is None:
                print(f"Source Serif unavailable ({name}). Using Liberation fonts.")
                return
            verify(name, data)
            (Path(staging) / name).write_bytes(data)
        for name in missing:
            (Path(staging) / name).replace(directory / name)
    print("Source Serif 4 fonts verified.")


if __name__ == "__main__":
    install(FONT_DIR)
