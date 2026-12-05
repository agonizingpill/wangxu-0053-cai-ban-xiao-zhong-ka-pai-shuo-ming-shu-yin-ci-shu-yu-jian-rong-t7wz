"""Sign and retrieve a fixed print instruction set."""
from fastapi import APIRouter,Depends
from core.access import allow
from core.db import transaction
from domain import booklet_registry as book,erratum_cases,printing_release

router=APIRouter(prefix="/errata/{code}/insert",tags=["Press insert instructions"])


@router.post("",status_code=201)
def sign(code:book.Code,data:printing_release.InsertInput,user=Depends(allow("admin"))):
    with transaction() as conn:
        case=erratum_cases.fetch(conn,code,lock=True,state="review")
        return printing_release.issue(conn,case,data,user["username"])


@router.get("")
def issued(code:book.Code,_user=Depends(allow())):
    with transaction() as conn:
        erratum_cases.fetch(conn,code)
        return printing_release.read(conn,code)
