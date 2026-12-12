import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from lxml import etree

from codecivil_rag.config import CODE_CIVIL_ID
from codecivil_rag.ingestion.models import ArticleVersion, Link, Section

# LEGI encodes "no end date" as 2999-01-01.
NO_END_DATE = date(2999, 1, 1)

_BLOCK_TAGS = {"p", "br", "div", "table", "tr", "li", "blockquote"}


class LegiParseError(ValueError):
    pass


@dataclass(frozen=True)
class ParseFailure:
    path: Path
    message: str


def parse_article(source: Path | bytes) -> ArticleVersion:
    try:
        return _article_from_root(_read(source))
    except LegiParseError as exc:
        if isinstance(source, Path):
            raise LegiParseError(f"{source}: {exc}") from exc
        raise


def iter_articles(
    directory: Path,
    code_id: str = CODE_CIVIL_ID,
    failures: list[ParseFailure] | None = None,
) -> Iterator[ArticleVersion]:
    """Yield the articles of one code. Without `failures`, the first bad file raises;
    with it, bad files are recorded there and skipped."""
    for path in sorted(directory.rglob("LEGIARTI*.xml")):
        try:
            root = _read(path)
            if _code_id(root) != code_id:
                continue
            article = _article_from_root(root)
        except LegiParseError as exc:
            if failures is None:
                raise LegiParseError(f"{path}: {exc}") from exc
            failures.append(ParseFailure(path, str(exc)))
            continue
        yield article


def _read(source: Path | bytes) -> etree._Element:
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    try:
        if isinstance(source, Path):
            return etree.parse(str(source), parser).getroot()
        return etree.fromstring(source, parser)
    except etree.XMLSyntaxError as exc:
        raise LegiParseError(f"invalid XML: {exc}") from exc


def _code_id(root: etree._Element) -> str | None:
    text = root.find("CONTEXTE/TEXTE")
    return text.get("cid") if text is not None else None


def _article_from_root(root: etree._Element) -> ArticleVersion:
    article_id = _required_text(root, "META/META_COMMUN/ID")
    meta = root.find("META/META_SPEC/META_ARTICLE")
    if meta is None:
        raise LegiParseError(f"{article_id}: missing META_ARTICLE block")

    start_date = _parse_date(_required_text(meta, "DATE_DEBUT"))
    end_date = _parse_date(_required_text(meta, "DATE_FIN"))

    return ArticleVersion(
        id=article_id,
        num=(meta.findtext("NUM") or "").strip(),
        status=(meta.findtext("ETAT") or "").strip(),
        start_date=start_date,
        end_date=None if end_date >= NO_END_DATE else end_date,
        text=_article_text(root.find("BLOC_TEXTUEL/CONTENU")),
        hierarchy=_hierarchy(root.find("CONTEXTE/TEXTE"), start_date),
        links=tuple(_links(root.iterfind("LIENS/LIEN"))),
    )


def _required_text(element: etree._Element, path: str) -> str:
    value = element.findtext(path)
    if value is None or not value.strip():
        raise LegiParseError(f"missing required field: {path}")
    return value.strip()


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise LegiParseError(f"invalid date: {value!r}") from exc


def _hierarchy(text: etree._Element | None, at: date) -> tuple[Section, ...]:
    sections: list[Section] = []
    level = text.find("TM") if text is not None else None
    while level is not None:
        title = _title_at(level.findall("TITRE_TM"), at)
        if title is not None:
            sections.append(Section(id=title.get("id", ""), title=_squash(title.text or "")))
        level = level.find("TM")
    return tuple(sections)


def _title_at(titles: list[etree._Element], at: date) -> etree._Element | None:
    # A level renamed by a reform carries several dated TITRE_TM: keep the one in force
    # when this article version started, otherwise fall back to the most recent.
    if not titles:
        return None
    for title in titles:
        start = _parse_date(title.get("debut", "0001-01-01"))
        end = _parse_date(title.get("fin", "2999-01-01"))
        if start <= at < end:
            return title
    return max(titles, key=lambda t: t.get("debut", ""))


def _article_text(content: etree._Element | None) -> str:
    if content is None:
        return ""
    parts: list[str] = []

    def visit(element: etree._Element) -> None:
        tag = element.tag.lower() if isinstance(element.tag, str) else ""
        if tag in _BLOCK_TAGS:
            parts.append("\n")
        if element.text:
            parts.append(element.text)
        for child in element:
            visit(child)
            if child.tail:
                parts.append(child.tail)
        if tag in _BLOCK_TAGS:
            parts.append("\n")

    visit(content)
    lines = (_squash(line) for line in "".join(parts).split("\n"))
    return "\n".join(line for line in lines if line)


def _links(elements: Iterable[etree._Element]) -> Iterator[Link]:
    for element in elements:
        yield Link(
            target_id=element.get("id", ""),
            target_text_id=element.get("cidtexte", ""),
            target_num=element.get("num", ""),
            link_type=element.get("typelien", ""),
            direction=element.get("sens", ""),
            label=_squash(element.text or ""),
        )


def _squash(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()
