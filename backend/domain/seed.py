"""Two wholly fictional print editions for a local experimental tabletop booklet."""
def seed(conn):
    conn.execute("INSERT INTO glossary_editions(code,booklet,revision_no) VALUES "
                 "('FENNEL-R1','FENNEL',1),('FENNEL-R2','FENNEL',2) ON CONFLICT DO NOTHING")
    for revision in ("FENNEL-R1","FENNEL-R2"):
        for word,meaning in (("LOCK","ROUND-CLAIM" if revision=="FENNEL-R1" else "TURN-FREEZE"),
                             ("BRIDGE","SHARED-ROUND"),("LATCH","TURN-FREEZE"),
                             ("PASS","SKIP-ACTION"),("STONE","ROUND-MARK"),("RECALL","RETURN-MARK")):
            conn.execute(
                "INSERT INTO edition_terms(edition,word,display_label,meaning_code) VALUES (%s,%s,%s,%s) "
                "ON CONFLICT DO NOTHING",(revision,word,word.title(),meaning),
            )
        cards=[("LOCK","BRIDGE","STONE"),("LOCK","BRIDGE","STONE"),("LOCK","BRIDGE","PASS"),
               ("LOCK","STONE"),("PASS","RECALL"),("BRIDGE","STONE","RECALL")]
        if revision=="FENNEL-R2":
            cards=[("LOCK","BRIDGE","STONE"),("LOCK","PASS"),("RECALL","PASS")]
        for i,words in enumerate(cards,1):
            ref=f"PARA-{i:02}"
            conn.execute("INSERT INTO rule_paragraphs(edition,ref,printed_page) VALUES (%s,%s,%s) "
                         "ON CONFLICT DO NOTHING",(revision,ref,i+3))
            for word in words:
                conn.execute(
                    "INSERT INTO paragraph_words(edition,paragraph,word) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                    (revision,ref,word),
                )
    conn.execute("INSERT INTO press_runs(code,edition,press_ticket) VALUES ('RUN-F02','FENNEL-R2','PRESS-447') "
                 "ON CONFLICT DO NOTHING")
