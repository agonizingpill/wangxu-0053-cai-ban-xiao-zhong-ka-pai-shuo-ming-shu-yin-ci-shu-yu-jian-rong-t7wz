"""Apply an authored glossary to numbered rule passages."""
from pydantic import BaseModel,Field
from core.errors import DomainError
from domain import booklet_registry as book


class ParagraphInput(BaseModel):
    ref:book.Code
    printed_page:int=Field(ge=1,le=200,strict=True)
    words:list[book.Code]=Field(min_length=1,max_length=18)


def add(conn,edition,data):
    book.edition(conn,edition)
    keys=sorted(set(data.words))
    available=conn.execute("SELECT word FROM edition_terms WHERE edition=%s AND word=ANY(%s)",
                           (edition,keys)).fetchall()
    if {r["word"] for r in available}!=set(keys):
        raise DomainError(409,"Every passage token must be defined in its own edition glossary")
    row=conn.execute(
        "INSERT INTO rule_paragraphs(edition,ref,printed_page) VALUES (%s,%s,%s) RETURNING *",
        (edition,data.ref,data.printed_page),
    ).fetchone()
    for word in keys:
        conn.execute("INSERT INTO paragraph_words(edition,paragraph,word) VALUES (%s,%s,%s)",(edition,data.ref,word))
    return row


def transactions(conn,edition):
    return conn.execute(
        "SELECT p.ref,p.printed_page,array_agg(w.word ORDER BY w.word) AS words "
        "FROM rule_paragraphs p JOIN paragraph_words w ON (p.edition,p.ref)=(w.edition,w.paragraph) "
        "WHERE p.edition=%s GROUP BY p.ref,p.printed_page ORDER BY p.ref",(edition,),
    ).fetchall()
