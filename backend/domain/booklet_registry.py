"""Author-controlled editions, term definitions and existing print lots."""
from typing import Annotated
from pydantic import BaseModel,Field,StringConstraints
from core.errors import DomainError

Code=Annotated[str,StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9-]{2,35}$")]
Label=Annotated[str,StringConstraints(strip_whitespace=True,min_length=3,max_length=140)]


class EditionInput(BaseModel):
    code:Code
    booklet:Code
    revision_no:int=Field(ge=1,le=100,strict=True)


class GlossaryInput(BaseModel):
    word:Code
    display_label:Label
    meaning_code:Code


class RunInput(BaseModel):
    code:Code
    edition:Code
    press_ticket:Code


def edition(conn,code):
    row=conn.execute("SELECT * FROM glossary_editions WHERE code=%s",(code,)).fetchone()
    if row is None:
        raise DomainError(404,"Rulebook edition not in print archive")
    return row


def run(conn,code):
    row=conn.execute("SELECT * FROM press_runs WHERE code=%s",(code,)).fetchone()
    if row is None:
        raise DomainError(404,"Press lot not in print archive")
    return row


def add_edition(conn,data):
    return conn.execute(
        "INSERT INTO glossary_editions(code,booklet,revision_no) VALUES (%s,%s,%s) RETURNING *",
        (data.code,data.booklet,data.revision_no),
    ).fetchone()


def term(conn,code,data):
    return conn.execute(
        "INSERT INTO edition_terms(edition,word,display_label,meaning_code) VALUES (%s,%s,%s,%s) RETURNING *",
        (code,data.word,data.display_label,data.meaning_code),
    ).fetchone()


def print_run(conn,data):
    edition(conn,data.edition)
    return conn.execute("INSERT INTO press_runs(code,edition,press_ticket) VALUES (%s,%s,%s) RETURNING *",
                        (data.code,data.edition,data.press_ticket)).fetchone()
