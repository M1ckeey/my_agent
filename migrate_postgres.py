"""Offline import. SQLite sources are opened read-only."""
import argparse
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3

from psycopg import sql
from project_schema import database

NOTEBOOK = """projects experiments feishu_links papers project_papers notes hypotheses
hypothesis_experiments memories conversations research_runs findings reports""".split()


def rename(db, prefix):
    old = prefix + "_"
    tables = [old + name for name in ("chat_runs", "chat_checkpoints", "run_events",
                                      "run_checkpoints", "memories")]
    for table, name in db.execute("""
        SELECT r.relname,c.conname FROM pg_constraint c JOIN pg_class r ON r.oid=c.conrelid
        WHERE r.relnamespace=current_schema()::regnamespace AND r.relname=ANY(%s)
        AND starts_with(c.conname::text,%s)""", (tables,old)).fetchall():
        db.execute(sql.SQL("ALTER TABLE {} RENAME CONSTRAINT {} TO {}").format(
            sql.Identifier(table),sql.Identifier(name),sql.Identifier("loom_"+name[len(old):])))
    for kind,name in db.execute("""
        SELECT r.relkind,r.relname FROM pg_class r
        WHERE r.relnamespace=current_schema()::regnamespace AND starts_with(r.relname::text,%s)
        AND (r.relname=ANY(%s) OR EXISTS (
            SELECT 1 FROM pg_depend d JOIN pg_class parent ON parent.oid=d.refobjid
            WHERE d.classid='pg_class'::regclass AND d.refclassid='pg_class'::regclass
            AND d.objid=r.oid AND parent.relnamespace=r.relnamespace AND parent.relname=ANY(%s)))
        """,(old,tables+[old+"runs"],tables)).fetchall():
        if name not in tables+[old+"runs"] and kind not in ("i","S"):
            continue
        obj = {"i":"INDEX","S":"SEQUENCE","r":"TABLE","v":"VIEW"}[kind]
        db.execute(sql.SQL("ALTER "+obj+" {} RENAME TO {}").format(
            sql.Identifier(name),sql.Identifier("loom_"+name[len(old):])))


def transfer(db, path, digest=False):
    source = "digest" if digest else "notebook"
    if db.execute("SELECT 1 FROM imports WHERE source=%s",(source,)).fetchone():
        return
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as src:
        src.execute("BEGIN")
        available = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not set(["settings","reports"] if digest else ["experiments"]) <= available:
            raise ValueError("Unexpected source schema")
        for name in (["settings","reports"] if digest else NOTEBOOK):
            if name not in available:
                continue
            target = sql.Identifier(("digest_" if digest else "")+name)
            cur = src.execute("SELECT * FROM "+name)
            fields = [c[0] for c in cur.description]
            rows = cur.fetchall()
            if name=="experiments" and "project_id" not in fields:
                projects = [json.loads(r[fields.index("body")])["project"].strip() for r in rows]
                ids = {p: db.execute("INSERT INTO projects(name) VALUES(%s) RETURNING id",
                                     (p,)).fetchone()[0] for p in sorted(set(projects))}
                fields.append("project_id")
                rows = [r+(ids[p],) for r,p in zip(rows,projects)]
            if db.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(target)).fetchone():
                raise ValueError("Destination already populated: "+name)
            cols = sql.SQL(",").join(map(sql.Identifier,fields))
            db.cursor().executemany(sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                target,cols,sql.SQL(",").join([sql.Placeholder()]*len(fields))),rows)
            if Counter(db.execute(sql.SQL("SELECT {} FROM {}").format(cols,target))) != Counter(rows):
                raise ValueError("Verification failed: "+name)
            if "id" in fields and name!="settings":
                high = max((r[fields.index("id")] for r in rows),default=0)
                if "sqlite_sequence" in available:
                    seq = src.execute("SELECT seq FROM sqlite_sequence WHERE name=?",(name,)).fetchone()
                    high = max(high,seq[0] if seq else 0)
                db.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN id RESTART WITH {}").format(
                    target,sql.Literal(high+1)))
            print(source,name,len(rows))
        db.execute("INSERT INTO imports(source) VALUES(%s)",(source,))


def migrate(root, previous=None):
    with database() as db:
        db.execute("SELECT pg_advisory_xact_lock(1279872845)")
        if previous and previous!="loom":
            db.execute("RESET search_path")
            rename(db,previous)
            db.execute("SET search_path TO loom_workspace")
        for path,digest in [(root/"experiments.sqlite3",False),(root/"arxiv/papers.sqlite3",True)]:
            if path.is_file():
                transfer(db,path,digest)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-prefix")
    parser.add_argument("--root",type=Path,default=Path(os.getenv("LOCALAPPDATA") or
                        Path.home()/".local/share")/"Zhiyan")
    args = parser.parse_args()
    migrate(args.root,args.previous_prefix)
