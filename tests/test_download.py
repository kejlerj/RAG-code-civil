import io
import tarfile
from pathlib import Path

import pytest

from codecivil_rag.ingestion.download import extract_articles, latest_dump

CODE = "LEGITEXT000006070721"
BASE = "legi/global/code_et_TNC_en_vigueur/code_en_vigueur/LEGI/TEXT/00/00/06/07/07"
OTHER_CODE = f"{BASE}/LEGITEXT000006072050"


def _archive(files: dict[str, bytes]) -> io.BytesIO:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    buffer.seek(0)
    return buffer


def test_latest_dump_picks_the_most_recent() -> None:
    index = """
    <a href="Freemium_legi_global_20250713-140000.tar.gz">...</a>
    <a href="LEGI_20251201-212037.tar.gz">...</a>
    <a href="Freemium_legi_global_20251110-090000.tar.gz">...</a>
    """
    assert latest_dump(index) == "Freemium_legi_global_20251110-090000.tar.gz"


def test_latest_dump_without_match() -> None:
    with pytest.raises(RuntimeError):
        latest_dump("<html>empty</html>")


def test_extract_keeps_only_articles_of_the_code(tmp_path: Path) -> None:
    archive = _archive(
        {
            f"{BASE}/{CODE}/article/LEGI/ARTI/00/00/06/41/92/LEGIARTI000006419284.xml": b"<a/>",
            f"{BASE}/{CODE}/article/LEGI/ARTI/00/00/32/04/15/LEGIARTI000032041571.xml": b"<b/>",
            f"{BASE}/{CODE}/section_ta/LEGI/SCTA/00/00/06/08/96/LEGISCTA000006089696.xml": b"<s/>",
            f"{OTHER_CODE}/article/LEGI/ARTI/00/00/06/90/15/LEGIARTI000006901533.xml": b"<c/>",
        }
    )

    target = tmp_path / "articles"
    count = extract_articles(archive, target)

    assert count == 2
    assert sorted(p.name for p in target.iterdir()) == [
        "LEGIARTI000006419284.xml",
        "LEGIARTI000032041571.xml",
    ]


def test_extract_rejects_suspicious_names(tmp_path: Path) -> None:
    archive = _archive({f"{BASE}/{CODE}/article/../../../../evil.xml": b"<x/>"})

    assert extract_articles(archive, tmp_path / "out") == 0
    assert list((tmp_path / "out").iterdir()) == []


def test_extract_removes_files_from_a_previous_run(tmp_path: Path) -> None:
    target = tmp_path / "articles"
    target.mkdir()
    (target / "LEGIARTI000000000001.xml").write_bytes(b"<old/>")
    archive = _archive(
        {f"{BASE}/{CODE}/article/LEGI/ARTI/00/00/06/41/92/LEGIARTI000006419284.xml": b"<a/>"}
    )

    extract_articles(archive, target)

    assert [p.name for p in target.iterdir()] == ["LEGIARTI000006419284.xml"]
