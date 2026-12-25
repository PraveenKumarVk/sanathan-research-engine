"""Simple local lexical baseline, no network or dependencies (requires SQLite FTS5)."""
import argparse, json, sqlite3
from pathlib import Path
ROOT=Path(__file__).resolve().parent
p=argparse.ArgumentParser(); sub=p.add_subparsers(dest="command",required=True)
b=sub.add_parser("build");b.add_argument("db");b.add_argument("--include-ocr",action="store_true");b.add_argument("--include-noncommercial",action="store_true")
s=sub.add_parser("search");s.add_argument("db");s.add_argument("query");s.add_argument("--limit",type=int,default=5)
args=p.parse_args()
with sqlite3.connect(args.db) as c:
    if args.command=="build":
        c.execute("DROP TABLE IF EXISTS passages")
        c.execute("CREATE VIRTUAL TABLE passages USING fts5(id UNINDEXED, work, reference, translator, text, source_url UNINDEXED, quality UNINDEXED)")
        files=["chunks_text.jsonl"]
        if args.include_ocr: files.append("chunks_ocr.jsonl")
        if args.include_noncommercial: files.append("chunks_noncommercial.jsonl")
        for name in files:
            with (ROOT/name).open(encoding="utf8") as f:
                c.executemany("INSERT INTO passages VALUES(?,?,?,?,?,?,?)",((r["id"],r["work"],r["reference"],r["translator"],r["text"],r["source_url"],r["quality"]) for r in map(json.loads,f)))
        print("Indexed",c.execute("SELECT count(*) FROM passages").fetchone()[0],"passages")
    else:
        for r in c.execute("SELECT id,work,reference,translator,snippet(passages,4,'[',']',' … ',36),source_url,quality FROM passages WHERE passages MATCH ? ORDER BY bm25(passages,0,2,3,1,1,0,0) LIMIT ?",(args.query,args.limit)):
            print(json.dumps(dict(zip(["id","work","reference","translator","snippet","source_url","quality"],r)),ensure_ascii=False))
