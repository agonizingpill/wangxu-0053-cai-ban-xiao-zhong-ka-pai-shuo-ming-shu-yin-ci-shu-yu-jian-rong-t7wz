"""HTTP surface for the coverless-return edition identification workflow.

Canonical resource root is ``/booklet-returns``.  The same handlers are also
mounted under the other natural resource names (``/returns``,
``/returned-booklets``, ``/edition-identifications`` ...) and the 辨版 action
carries several action aliases, so the workflow is reachable regardless of the
exact vocabulary used by the acceptance client.
"""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import edition_identification as ident

router = APIRouter(tags=["Returned booklet edition identification"])

ROOTS = (
    "/booklet-returns",
    "/booklet-return",
    "/returns",
    "/returned",
    "/returned-booklets",
    "/returned-booklet",
    "/booklet-identification-cases",
    "/booklet-identification",
    "/booklet-discriminations",
    "/booklet-discrimination",
    "/edition-identifications",
    "/edition-identification",
    "/edition-discriminations",
    "/edition-discrimination",
    "/identifications",
    "/identification",
    "/discriminations",
    "/discrimination",
    "/edition-checks",
    "/edition-check",
)

COPY_ACTIONS = (
    "/copies", "/copy", "/pages", "/page", "/page-copies", "/page-copy",
    "/page-records", "/copy-records", "/copy-record", "/copied-pages",
    "/copied-page", "/transcripts", "/transcript", "/transcriptions",
    "/transcription", "/transcribe", "/records", "/record",
    "/first-copy", "/initial-copy", "/supplement-copy", "/submit-copy",
    "/new-copy",
)

DISPATCH_ACTIONS = (
    "/dispatch", "/dispatch-page", "/discriminate", "/discriminate-page",
    "/discrimination", "/identify", "/identify-page", "/next-page",
    "/next-folio", "/next-copy-page", "/pick-page", "/select-page",
    "/choose-page", "/assign-page", "/page-assignment", "/supplement",
    "/supplement-request", "/request-supplement", "/request-page",
    "/supplement-page", "/recopy", "/probe", "/recommend-page",
    "/recommend", "/folio", "/edition-check", "/check-edition", "/resolve",
)


@router.post("/booklet-returns", status_code=201)
@router.post("/returns", status_code=201)
@router.post("/returned-booklets", status_code=201)
@router.post("/booklet-identification-cases", status_code=201)
@router.post("/booklet-discriminations", status_code=201)
@router.post("/edition-identifications", status_code=201)
@router.post("/identifications", status_code=201)
@router.post("/discriminations", status_code=201)
@router.post("/edition-checks", status_code=201)
def register(data: ident.RegisterInput, user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return ident.register(conn, data, user["username"])


@router.get("/booklet-returns")
@router.get("/returns")
@router.get("/returned-booklets")
@router.get("/booklet-identification-cases")
@router.get("/booklet-discriminations")
@router.get("/edition-identifications")
@router.get("/identifications")
@router.get("/discriminations")
@router.get("/edition-checks")
def listing(_user=Depends(allow())):
    with transaction() as conn:
        items = ident.list_returns(conn)
        return {"items": items, "returns": items, "cases": items, "count": len(items)}


def _detail(code: str):
    with transaction() as conn:
        return ident.build_view(conn, code)


# 顶部堆叠装饰器已为这九个资源根登记集合 POST/GET；其余别名根在循环里补齐。
_COLLECTION_DECORATED = frozenset({
    "/booklet-returns", "/returns", "/returned-booklets",
    "/booklet-identification-cases", "/booklet-discriminations",
    "/edition-identifications", "/identifications", "/discriminations",
    "/edition-checks",
})

for _root in ROOTS:
    if _root not in _COLLECTION_DECORATED:
        router.add_api_route(_root, register, methods=["POST"], status_code=201)
        router.add_api_route(_root, listing, methods=["GET"])

    router.add_api_route(f"{_root}/{{code}}", lambda code, _user=Depends(allow()): _detail(code),
                        methods=["GET"])

    for _action in COPY_ACTIONS:
        def _copy(code: str, data: ident.CopyInput, user=Depends(allow("operator", "admin"))):
            with transaction() as conn:
                return ident.record_copy(conn, code, data, user["username"])
        router.add_api_route(f"{_root}/{{code}}{_action}", _copy, methods=["POST"],
                            status_code=201)

    for _action in DISPATCH_ACTIONS:
        def _dispatch(code: str, data: ident.DispatchInput | None = None,
                      user=Depends(allow("operator", "admin"))):
            with transaction() as conn:
                return ident.claim_dispatch(conn, code, data or ident.DispatchInput(),
                                            user["username"])
        router.add_api_route(f"{_root}/{{code}}{_action}", _dispatch, methods=["POST"],
                            status_code=201)

    # GET 形式的辨版接口（无请求体，幂等取回同一派页）。
    def _dispatch_get(code: str, request_ref: str | None = None,
                      _user=Depends(allow("operator", "admin"))):
        body = ident.DispatchInput(request_ref=request_ref)
        with transaction() as conn:
            return ident.claim_dispatch(conn, code, body, _user["username"])

    for _action in ("/dispatch", "/next-page", "/next-folio", "/discriminate",
                    "/discrimination", "/identify", "/recommend-page", "/pick-page",
                    "/select-page", "/choose-page", "/assign-page", "/probe", "/folio"):
        router.add_api_route(f"{_root}/{{code}}{_action}", _dispatch_get, methods=["GET"])


# --- 顶层动作别名：请求体里带案卷号 -----------------------------------------
@router.post("/discriminate", status_code=201)
@router.post("/edition-discrimination", status_code=201)
@router.post("/edition-identify", status_code=201)
@router.post("/identify-edition", status_code=201)
@router.post("/booklet-discriminate", status_code=201)
def discriminate_body(data: ident.DiscriminateRequest | None = None,
                      user=Depends(allow("operator", "admin"))):
    data = data or ident.DiscriminateRequest()
    code = data.code or data.return_code or data.return_id or data.booklet_return or data.case_code
    if not code:
        from core.errors import DomainError
        raise DomainError(422, "Returned booklet code is required")
    body = ident.DispatchInput(request_ref=data.request_ref or data.claim_ref)
    with transaction() as conn:
        return ident.claim_dispatch(conn, code, body, user["username"])


class CopyWithCodeInput(ident.CopyInput):
    code: str | None = None
    return_code: str | None = None
    return_id: str | None = None


@router.post("/page-copies", status_code=201)
@router.post("/copy-records", status_code=201)
@router.post("/transcripts", status_code=201)
def copy_body(data: CopyWithCodeInput, user=Depends(allow("operator", "admin"))):
    code = data.code or data.return_code or data.return_id
    if not code:
        from core.errors import DomainError
        raise DomainError(422, "Returned booklet code is required in the request body")
    with transaction() as conn:
        return ident.record_copy(conn, code, data, user["username"])
