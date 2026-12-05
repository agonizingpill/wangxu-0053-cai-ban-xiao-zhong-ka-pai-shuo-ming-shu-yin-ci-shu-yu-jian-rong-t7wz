"""Separate association clues from actual printed passages and same-word semantic changes."""
from hashlib import sha256
import json
from psycopg.types.json import Jsonb
from domain import apriori_words,booklet_registry as book,erratum_cases,paragraph_index


def build(conn,code):
    case=erratum_cases.fetch(conn,code,lock=True,state="mining")
    output=book.run(conn,case["run"])["edition"]
    input_sections=paragraph_index.transactions(conn,case["evidence_edition"])
    clues=apriori_words.rules(input_sections,case["old_word"])
    digest=sha256(json.dumps(input_sections,separators=(",",":"),sort_keys=True).encode()).hexdigest()
    conn.execute(
        "INSERT INTO mined_rules(case_code,scanned_sections,associations,input_digest) VALUES (%s,%s,%s,%s)",
        (code,len(input_sections),Jsonb(clues),digest),
    )
    touched=set()
    for section in paragraph_index.transactions(conn,output):
        if case["old_word"] in section["words"]:
            conn.execute(
                "INSERT INTO affected_passages(case_code,edition,paragraph,expected_page) VALUES (%s,%s,%s,%s)",
                (code,output,section["ref"],section["printed_page"]),
            )
            touched.update(section["words"])
    touched.add(case["replacement"])
    changes=conn.execute(
        "SELECT p.word,p.meaning_code AS printed,h.meaning_code AS historic FROM edition_terms p "
        "JOIN edition_terms h USING(word) WHERE p.edition=%s AND h.edition=%s AND p.word=ANY(%s) "
        "AND p.meaning_code<>h.meaning_code ORDER BY p.word",(output,case["evidence_edition"],sorted(touched)),
    ).fetchall()
    for row in changes:
        conn.execute("INSERT INTO sense_conflicts(case_code,word,earlier_meaning,printed_meaning) VALUES (%s,%s,%s,%s)",
                     (code,row["word"],row["historic"],row["printed"]))
    conn.execute("UPDATE insert_cases SET state='review' WHERE code=%s",(code,))
    return findings(conn,code)


def findings(conn,code):
    mining=conn.execute("SELECT * FROM mined_rules WHERE case_code=%s",(code,)).fetchone()
    sections=conn.execute("SELECT * FROM affected_passages WHERE case_code=%s ORDER BY expected_page,paragraph",
                          (code,)).fetchall()
    conflicts=conn.execute("SELECT * FROM sense_conflicts WHERE case_code=%s ORDER BY word",(code,)).fetchall()
    return {"mining":mining,"proof_pages":sections,"meaning_changes":conflicts}
