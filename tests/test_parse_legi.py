from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from codecivil_rag.ingestion.parse_legi import (
    LegiParseError,
    ParseFailure,
    iter_articles,
    parse_article,
)

FIXTURES = Path(__file__).parent / "fixtures" / "legi"


def test_in_force_article_has_no_end_date() -> None:
    article = parse_article(FIXTURES / "LEGIARTI000006419284.xml")

    assert article.id == "LEGIARTI000006419284"
    assert article.num == "5"
    assert article.status == "VIGUEUR"
    assert article.in_force
    assert article.start_date == date(1804, 3, 21)
    assert article.end_date is None
    assert article.text.startswith("Il est défendu aux juges")
    assert article.breadcrumb.startswith("Titre préliminaire")


def test_repealed_article_keeps_its_end_date() -> None:
    article = parse_article(FIXTURES / "LEGIARTI000006421626.xml")

    assert article.status == "ABROGE"
    assert not article.in_force
    assert article.end_date == date(2002, 7, 1)
    assert [s.title for s in article.hierarchy] == [
        "Livre Ier : Des personnes",
        "Titre III : Du domicile",
    ]


def test_hierarchy_uses_the_title_in_force_when_the_version_started() -> None:
    article = parse_article(FIXTURES / "LEGIARTI000032041571.xml")

    assert article.num == "1240"
    titles = [s.title for s in article.hierarchy]
    assert titles[1] == "Titre III : Des sources d'obligations"
    assert titles[-1] == "Chapitre Ier : La responsabilité extracontractuelle en général"
    assert len(titles) == 4


def test_links_are_extracted() -> None:
    article = parse_article(FIXTURES / "LEGIARTI000006419284.xml")

    assert len(article.links) == 6
    first = article.links[0]
    assert first.target_id == "LEGIARTI000006659655"
    assert first.link_type == "CITATION"
    assert first.direction == "cible"
    assert any(link.link_type == "CREATION" for link in article.links)


def test_indexed_text_starts_with_number_and_hierarchy() -> None:
    article = parse_article(FIXTURES / "LEGIARTI000032041571.xml")

    assert article.indexed_text.startswith("Code civil, article 1240. Livre III")
    assert article.indexed_text.endswith("à le réparer.")


def test_iter_articles_reads_the_whole_directory() -> None:
    articles = list(iter_articles(FIXTURES))

    assert {a.num for a in articles} == {"5", "110", "1240"}


def test_iter_articles_skips_other_codes() -> None:
    assert list(iter_articles(FIXTURES, code_id="LEGITEXT000006072050")) == []


def _article_xml(content: str, num: str = "1") -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<ARTICLE>
<META><META_COMMUN><ID>LEGIARTI000000000001</ID></META_COMMUN>
<META_SPEC><META_ARTICLE><NUM>{num}</NUM><ETAT>VIGUEUR</ETAT>
<DATE_DEBUT>2020-01-01</DATE_DEBUT><DATE_FIN>2999-01-01</DATE_FIN></META_ARTICLE></META_SPEC></META>
<CONTEXTE><TEXTE cid="LEGITEXT000006070721"/></CONTEXTE>
<BLOC_TEXTUEL><CONTENU>{content}</CONTENU></BLOC_TEXTUEL>
</ARTICLE>""".encode()


def test_text_keeps_one_paragraph_per_line() -> None:
    xml = _article_xml("<p>Premier   alinéa.</p><p>Second <i>alinéa</i>.</p>Fin<br/>du texte.")

    article = parse_article(xml)

    assert article.text == "Premier alinéa.\nSecond alinéa.\nFin\ndu texte."
    assert article.hierarchy == ()


def test_content_hash_changes_with_the_text() -> None:
    before = parse_article(_article_xml("<p>Texte initial.</p>"))
    after = parse_article(_article_xml("<p>Texte modifié.</p>"))

    assert before.content_hash != after.content_hash
    assert before.content_hash == parse_article(_article_xml("<p>Texte initial.</p>")).content_hash


def test_invalid_xml_raises_a_clear_error() -> None:
    with pytest.raises(LegiParseError):
        parse_article(b"<ARTICLE><META>")


def test_missing_required_block() -> None:
    xml = (
        b"<ARTICLE><META><META_COMMUN><ID>LEGIARTI000000000001</ID></META_COMMUN></META></ARTICLE>"
    )
    with pytest.raises(LegiParseError, match="META_ARTICLE"):
        parse_article(xml)


def test_content_hash_changes_with_the_links() -> None:
    article = parse_article(FIXTURES / "LEGIARTI000006419284.xml")

    assert replace(article, links=article.links[1:]).content_hash != article.content_hash


def test_errors_name_the_file(tmp_path: Path) -> None:
    bad = tmp_path / "LEGIARTI000000000002.xml"
    bad.write_bytes(b"<ARTICLE><META>")

    with pytest.raises(LegiParseError, match=r"LEGIARTI000000000002\.xml"):
        list(iter_articles(tmp_path))


def test_bad_files_can_be_collected_and_skipped(tmp_path: Path) -> None:
    (tmp_path / "LEGIARTI000000000001.xml").write_bytes(_article_xml("<p>Valide.</p>"))
    (tmp_path / "LEGIARTI000000000002.xml").write_bytes(b"<ARTICLE><META>")
    failures: list[ParseFailure] = []

    articles = list(iter_articles(tmp_path, failures=failures))

    assert [a.text for a in articles] == ["Valide."]
    assert [f.path.name for f in failures] == ["LEGIARTI000000000002.xml"]
