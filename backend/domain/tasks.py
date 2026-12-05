"""Dispatch preceding-edition association discovery."""
from core.errors import DomainError
from domain.edition_comparison import build


def run(conn,kind,payload):
    if kind=="mine_word_associations":
        return build(conn,payload["code"])
    raise DomainError(422,"Unknown print compatibility worker task")
