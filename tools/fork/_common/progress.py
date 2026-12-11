"""Shot dependencies and auditable take selection, separate from stage checkpoints."""
import json
import sqlite3
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path


class FilmProgress:
    def __init__(self, project_dir: Path):
        self.directory = project_dir
        self.directory.mkdir(parents=True, exist_ok=True)
        self.database = project_dir / "film-progress.sqlite3"
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS shots (
                    shot_id TEXT PRIMARY KEY, sequence_id TEXT NOT NULL, scene_id TEXT NOT NULL,
                    dependencies TEXT NOT NULL, revision TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS takes (
                    take_id TEXT PRIMARY KEY, shot_id TEXT NOT NULL REFERENCES shots,
                    revision TEXT NOT NULL, route TEXT NOT NULL, operation TEXT NOT NULL,
                    entry_id TEXT NOT NULL, task_id TEXT, path TEXT, cost REAL);
                CREATE TABLE IF NOT EXISTS approvals (
                    number INTEGER PRIMARY KEY, shot_id TEXT NOT NULL REFERENCES shots,
                    take_id TEXT NOT NULL REFERENCES takes, revision TEXT NOT NULL, reason TEXT NOT NULL);
            """)

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.database, isolation_level=None, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def update_shot(self, sequence_id, scene_id, shot_id, dependencies):
        """Dependencies are the stable artifact IDs and versions consumed by this shot."""
        encoded = json.dumps(dependencies, ensure_ascii=False, sort_keys=True, allow_nan=False)
        revision = sha256(encoded.encode()).hexdigest()
        with self.transaction() as db:
            row = db.execute("SELECT * FROM shots WHERE shot_id=?", (shot_id,)).fetchone()
            if row and (row["sequence_id"], row["scene_id"]) != (sequence_id, scene_id):
                raise ValueError("Shot ID already belongs to another scene or sequence")
            db.execute("""INSERT INTO shots VALUES (?,?,?,?,?)
                       ON CONFLICT(shot_id) DO UPDATE SET dependencies=excluded.dependencies,
                       revision=excluded.revision""", (shot_id, sequence_id, scene_id, encoded, revision))
        return revision

    def approve_take(self, take_id, reason):
        if not reason.strip():
            raise ValueError("Take approval requires a reason")
        with self.transaction() as db:
            take = db.execute("""SELECT t.* FROM takes t JOIN shots s USING (shot_id)
                                WHERE t.take_id=? AND t.revision=s.revision AND t.path IS NOT NULL""",
                              (take_id,)).fetchone()
            if not take:
                raise ValueError("Take is unavailable or its inputs changed")
            db.execute("INSERT INTO approvals(shot_id,take_id,revision,reason) VALUES (?,?,?,?)",
                       (take["shot_id"], take_id, take["revision"], reason))

    def selected_takes(self):
        with self.transaction() as db:
            rows = db.execute("""SELECT s.sequence_id,s.scene_id,t.*,a.number,a.reason
                FROM shots s JOIN approvals a ON a.shot_id=s.shot_id JOIN takes t USING(take_id)
                WHERE a.number=(SELECT MAX(number) FROM approvals WHERE shot_id=s.shot_id)
                AND a.revision=s.revision ORDER BY s.rowid""")
            return [dict(row) for row in rows]
