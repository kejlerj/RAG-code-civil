import hashlib
import sys
import urllib.request
from pathlib import Path

SHA256 = {
    ("v0.2.52", "amd64"): "e618162b8c48b42027460defcfebf68349011c99c65e263a9965623a035be48f",
    ("v0.2.52", "arm64"): "24b5a952bd025cb4d49f900b9c68e3d7c525e155296b08457cb9bc6514be2a1d",
}


def main(version: str, arch: str, target: str) -> None:
    expected = SHA256[(version, arch)]
    url = (
        "https://github.com/aptible/supercronic/releases/download/"
        f"{version}/supercronic-linux-{arch}"
    )
    with urllib.request.urlopen(url) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit(f"checksum mismatch for {url}")
    path = Path(target)
    path.write_bytes(data)
    path.chmod(0o755)


if __name__ == "__main__":
    main(*sys.argv[1:])
