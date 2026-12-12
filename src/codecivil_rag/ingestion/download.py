import re
import shutil
import tarfile
from pathlib import Path
from typing import IO

import httpx

from codecivil_rag.config import CODE_CIVIL_ID

_FULL_DUMP = re.compile(r"Freemium_legi_global_(\d{8}-\d{6})\.tar\.gz")
_ARTICLE_FILE = re.compile(r"LEGIARTI\d{12}\.xml")


def latest_dump(index_html: str) -> str:
    timestamps = set(_FULL_DUMP.findall(index_html))
    if not timestamps:
        raise RuntimeError("no full LEGI dump found in the DILA index")
    return f"Freemium_legi_global_{max(timestamps)}.tar.gz"


def download_latest_dump(base_url: str, raw_dir: Path) -> Path:
    raw_dir.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=httpx.Timeout(60.0, read=300.0), follow_redirects=True) as client:
        index = client.get(base_url)
        index.raise_for_status()
        name = latest_dump(index.text)
        target = raw_dir / name
        if target.exists():
            return target

        partial = target.with_suffix(".part")
        with client.stream("GET", base_url.rstrip("/") + "/" + name) as response:
            response.raise_for_status()
            with partial.open("wb") as file:
                for chunk in response.iter_bytes(chunk_size=1 << 20):
                    file.write(chunk)
        partial.rename(target)
        return target


def extract_articles(
    archive: Path | IO[bytes], target_dir: Path, code_id: str = CODE_CIVIL_ID
) -> int:
    # Extract into a fresh directory, then swap: files of articles removed from LEGI
    # must not survive from a previous run, and a failed extraction keeps the old set.
    staging = target_dir.with_name(f"{target_dir.name}.staging")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    marker = f"/{code_id}/article/"
    count = 0
    with _open_stream(archive) as tar:
        for member in tar:
            if not member.isfile() or marker not in member.name:
                continue
            # Write flat, by validated file name only: archive paths are never trusted.
            name = member.name.rsplit("/", 1)[-1]
            if not _ARTICLE_FILE.fullmatch(name):
                continue
            content = tar.extractfile(member)
            if content is None:
                continue
            (staging / name).write_bytes(content.read())
            count += 1
    shutil.rmtree(target_dir, ignore_errors=True)
    staging.rename(target_dir)
    return count


def _open_stream(archive: Path | IO[bytes]) -> tarfile.TarFile:
    if isinstance(archive, Path):
        return tarfile.open(archive, mode="r|gz")
    return tarfile.open(fileobj=archive, mode="r|gz")
