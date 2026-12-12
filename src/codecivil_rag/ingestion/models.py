import hashlib
from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class Section:
    id: str
    title: str


@dataclass(frozen=True)
class Link:
    target_id: str
    target_text_id: str
    target_num: str
    link_type: str
    direction: str
    label: str


@dataclass(frozen=True)
class ArticleVersion:
    id: str
    num: str
    status: str
    start_date: date
    end_date: date | None
    text: str
    hierarchy: tuple[Section, ...]
    links: tuple[Link, ...] = field(default=())

    @property
    def in_force(self) -> bool:
        return self.status == "VIGUEUR"

    @property
    def breadcrumb(self) -> str:
        return " > ".join(section.title for section in self.hierarchy)

    @property
    def indexed_text(self) -> str:
        header = f"Code civil, article {self.num}."
        if self.hierarchy:
            header += f" {self.breadcrumb}."
        return f"{header}\n{self.text}"

    @property
    def content_hash(self) -> str:
        content = "\x1f".join(
            [
                self.num,
                self.status,
                self.start_date.isoformat(),
                self.end_date.isoformat() if self.end_date else "",
                self.breadcrumb,
                self.text,
                *(
                    "\x1e".join(
                        [
                            link.target_id,
                            link.target_text_id,
                            link.target_num,
                            link.link_type,
                            link.direction,
                            link.label,
                        ]
                    )
                    for link in self.links
                ),
            ]
        )
        return hashlib.sha256(content.encode()).hexdigest()
