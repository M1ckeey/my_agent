"""Transactional upgrade of the existing notebook, shared by CLI and web."""
import sqlite3


def migrate(db: sqlite3.Connection):
    db.execute("PRAGMA foreign_keys=ON")
    if db.execute("PRAGMA user_version").fetchone()[0] >= 1:
        return
    db.execute("BEGIN IMMEDIATE")
    if db.execute("PRAGMA user_version").fetchone()[0] >= 1:
        db.commit()
        return
    db.execute("""CREATE TABLE projects(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE CHECK(length(trim(name))>0),
        goal TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 1,
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("""INSERT INTO projects(name)
        SELECT DISTINCT trim(json_extract(body,'$.project')) FROM experiments ORDER BY 1""")
    db.execute("ALTER TABLE experiments ADD COLUMN project_id INTEGER REFERENCES projects")
    db.execute("""UPDATE experiments AS e SET project_id=(
        SELECT id FROM projects WHERE name=trim(json_extract(e.body,'$.project')))""")
    db.execute("CREATE UNIQUE INDEX experiment_project ON experiments(project_id,id)")
    for event in ("INSERT","UPDATE"):
        db.execute(f"""CREATE TRIGGER check_project_{event} BEFORE {event} ON experiments
            WHEN NOT EXISTS (SELECT 1 FROM projects WHERE id=NEW.project_id
                AND name=trim(json_extract(NEW.body,'$.project')))
            BEGIN SELECT RAISE(ABORT,'Experiment must belong to its named project'); END""")
    statements = [
        """CREATE TABLE papers(
           id INTEGER PRIMARY KEY, arxiv TEXT NOT NULL, version INTEGER NOT NULL,
           title TEXT NOT NULL, abstract TEXT NOT NULL, UNIQUE(arxiv,version))""",
        """CREATE TABLE project_papers(
           project_id INTEGER NOT NULL REFERENCES projects, paper_id INTEGER NOT NULL REFERENCES papers,
           PRIMARY KEY(project_id,paper_id))""",
        """CREATE TABLE notes(
           id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects,
           paper_id INTEGER, content TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
           FOREIGN KEY(project_id,paper_id) REFERENCES project_papers)""",
        """CREATE TABLE hypotheses(
           id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects,
           content TEXT NOT NULL, UNIQUE(project_id,id))""",
        """CREATE TABLE hypothesis_experiments(
           project_id INTEGER NOT NULL, hypothesis_id INTEGER NOT NULL, experiment_id INTEGER NOT NULL,
           PRIMARY KEY(project_id,hypothesis_id,experiment_id),
           FOREIGN KEY(project_id,hypothesis_id) REFERENCES hypotheses(project_id,id),
           FOREIGN KEY(project_id,experiment_id) REFERENCES experiments(project_id,id) ON DELETE CASCADE)""",
        """CREATE TABLE memories(
           id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects,
           content TEXT NOT NULL, source TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP)""",
        """CREATE TABLE conversations(
           id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects,
           title TEXT NOT NULL, turns TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
           UNIQUE(project_id,turns))""",
        """CREATE TABLE research_runs(
           run_id TEXT PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects,
           thread_id TEXT NOT NULL, topic TEXT NOT NULL, status TEXT NOT NULL,
           created TEXT DEFAULT CURRENT_TIMESTAMP)""",
        """CREATE TABLE findings(
           id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES research_runs,
           content TEXT NOT NULL, source TEXT NOT NULL, source_type TEXT NOT NULL)""",
        """CREATE TABLE reports(
           run_id TEXT PRIMARY KEY REFERENCES research_runs, content TEXT NOT NULL)""",
        "CREATE INDEX by_run ON findings(run_id)",
        "CREATE INDEX by_project ON research_runs(project_id)",
    ]
    for statement in statements:
        db.execute(statement)
    db.execute("PRAGMA user_version=1")
    db.commit()


def resolve_project(db, name):
    db.execute("INSERT INTO projects(name) VALUES(?) ON CONFLICT(name) DO NOTHING", (name,))
    return db.execute("SELECT id FROM projects WHERE name=?", (name,)).fetchone()[0]
