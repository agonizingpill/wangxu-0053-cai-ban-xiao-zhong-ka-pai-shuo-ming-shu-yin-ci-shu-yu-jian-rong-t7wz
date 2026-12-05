"""Open a specific print run comparison with a preexisting editorial edition."""
from pydantic import BaseModel
from core.errors import DomainError
from core.jobs import enqueue
from domain import booklet_registry as book,paragraph_index


class CaseInput(BaseModel):
    code:book.Code
    run:book.Code
    evidence_edition:book.Code
    old_word:book.Code
    replacement:book.Code


def fetch(conn,code,*,lock=False,state=None):
    suffix=" FOR UPDATE" if lock else " FOR SHARE"
    row=conn.execute("SELECT * FROM insert_cases WHERE code=%s"+suffix,(code,)).fetchone()
    if row is None:
        raise DomainError(404,"Press insert case not opened")
    if state is not None and row["state"]!=state:
        raise DomainError(409,f"Erratum case needs status {state}")
    return row


def open_case(conn,data):
    run=book.run(conn,data.run)
    output=book.edition(conn,run["edition"])
    reference=book.edition(conn,data.evidence_edition)
    if output["booklet"]!=reference["booklet"] or reference["revision_no"]>=output["revision_no"]:
        raise DomainError(409,"Choose an earlier edition of the same original booklet")
    if data.old_word==data.replacement:
        raise DomainError(409,"Replacement term must be a different glossary entry")
    exists=conn.execute("SELECT word FROM edition_terms WHERE edition=%s AND word=ANY(%s)",
                        (output["code"],[data.old_word,data.replacement])).fetchall()
    if len(exists)!=2:
        raise DomainError(409,"Define both expressions in the current print edition")
    if not any(data.old_word in p["words"] for p in paragraph_index.transactions(conn,output["code"])):
        raise DomainError(409,"The proposed obsolete term must appear on a printed page")
    if len(paragraph_index.transactions(conn,reference["code"]))<4:
        raise DomainError(409,"The predecessor edition needs at least four indexed passages")
    row=conn.execute(
        "INSERT INTO insert_cases(code,run,evidence_edition,old_word,replacement) "
        "VALUES (%(code)s,%(run)s,%(evidence_edition)s,%(old_word)s,%(replacement)s) "
        "RETURNING *",data.model_dump(),
    ).fetchone()
    return {"case":row,"job":enqueue(conn,"mine_word_associations",{"code":data.code})}
