"""Verify actual printed folios and independently resolve a changed word sense."""
from pydantic import BaseModel,Field
from core.errors import DomainError
from domain import booklet_registry as book


class SenseInput(BaseModel):
    earlier_meaning:book.Code
    printed_meaning:book.Code
    explicit_wording:book.Label


class FolioInput(BaseModel):
    actual_page:int=Field(ge=1,le=200,strict=True)
    proof_ticket:book.Code


def check_sense(conn,code,word,data,actor):
    record=conn.execute("SELECT * FROM sense_conflicts WHERE case_code=%s AND word=%s",(code,word)).fetchone()
    if record is None:
        raise DomainError(404,"No changed meaning for this term across those versions")
    if (record["earlier_meaning"],record["printed_meaning"])!=(data.earlier_meaning,data.printed_meaning):
        raise DomainError(409,"Reconcile the old sense and current printed sense separately")
    return conn.execute(
        "UPDATE sense_conflicts SET explicit_wording=%s,verified_by=%s WHERE case_code=%s AND word=%s RETURNING *",
        (data.explicit_wording,actor,code,word),
    ).fetchone()


def check_page(conn,code,paragraph,data,actor):
    row=conn.execute("SELECT * FROM affected_passages WHERE case_code=%s AND paragraph=%s",(code,paragraph)).fetchone()
    if row is None:
        raise DomainError(404,"Paragraph is outside the printed correction")
    if row["expected_page"]!=data.actual_page:
        raise DomainError(409,"Actual print proof page differs from this edition's paragraph index")
    return conn.execute(
        "UPDATE affected_passages SET proof_ticket=%s,checked_page=%s,checked_by=%s "
        "WHERE case_code=%s AND paragraph=%s RETURNING *",(data.proof_ticket,data.actual_page,actor,code,paragraph),
    ).fetchone()
