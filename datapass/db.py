"""SQLite storage: content, learners, evidence, reviews, agent decisions and study data.

Rule kept from LinguaPass: an answer is stored as evidence BEFORE any decision is
computed from it, so no learner activity is lost if a later step fails.

The database file comes from config.json, or from the DATAPASS_DB environment
variable when it is set (the demo uses its own file, local-data/demo.db).
"""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Optional

from .config import ROOT, path
from .content import Content, get_content

SCHEMA = """
CREATE TABLE IF NOT EXISTS sections (id TEXT PRIMARY KEY, comp TEXT, level INTEGER, course TEXT, title TEXT,
  objective TEXT, body TEXT, example TEXT, keywords TEXT);
CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, section TEXT REFERENCES sections(id), role TEXT, type TEXT,
  stem TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS misconceptions (id TEXT PRIMARY KEY, label TEXT, section TEXT REFERENCES sections(id));
CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, comp TEXT, level INTEGER, title TEXT, data TEXT);

CREATE TABLE IF NOT EXISTS learners (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, course TEXT,
  target_level INTEGER, minutes INTEGER, created INTEGER, demo INTEGER DEFAULT 0,
  study_code TEXT, study_arm TEXT, consent_day INTEGER);
CREATE TABLE IF NOT EXISTS evidence (id INTEGER PRIMARY KEY AUTOINCREMENT, learner INTEGER REFERENCES learners(id),
  ts TEXT DEFAULT CURRENT_TIMESTAMP, day INTEGER, item TEXT, section TEXT, comp TEXT, answer TEXT, ok INTEGER,
  hint INTEGER, transfer INTEGER, misconception TEXT, ctx TEXT);
CREATE TABLE IF NOT EXISTS reviews (learner INTEGER, section TEXT, ef REAL, interval INTEGER, reps INTEGER, due INTEGER,
  PRIMARY KEY (learner, section));
CREATE TABLE IF NOT EXISTS diagnostics (learner INTEGER PRIMARY KEY, state TEXT, current_item TEXT, done INTEGER);
CREATE TABLE IF NOT EXISTS interpretations (id INTEGER PRIMARY KEY AUTOINCREMENT, learner INTEGER,
  ts TEXT DEFAULT CURRENT_TIMESTAMP, day INTEGER, task TEXT, text TEXT, score INTEGER, details TEXT);
CREATE TABLE IF NOT EXISTS tutor_log (id INTEGER PRIMARY KEY AUTOINCREMENT, learner INTEGER,
  ts TEXT DEFAULT CURRENT_TIMESTAMP, question TEXT, pref_level INTEGER, retrieved TEXT, abstain INTEGER,
  confidence REAL, llm_provider TEXT, llm_model TEXT, llm_prompt_hash TEXT, llm_answer TEXT, llm_cited TEXT,
  llm_outside TEXT, preference TEXT);

CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, learner INTEGER,
  ts TEXT DEFAULT CURRENT_TIMESTAMP, day INTEGER, kind TEXT, trigger TEXT, chain TEXT, summary TEXT);
CREATE TABLE IF NOT EXISTS agent_log (id INTEGER PRIMARY KEY AUTOINCREMENT, event INTEGER REFERENCES events(id),
  learner INTEGER, step INTEGER, agent TEXT, summary TEXT, decision TEXT);

CREATE TABLE IF NOT EXISTS nudges (id INTEGER PRIMARY KEY AUTOINCREMENT, learner INTEGER, day INTEGER,
  message TEXT, response TEXT);
CREATE TABLE IF NOT EXISTS groups (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS group_members (grp INTEGER REFERENCES groups(id), learner INTEGER, consent INTEGER,
  joined INTEGER, PRIMARY KEY (grp, learner));
CREATE TABLE IF NOT EXISTS help_requests (id INTEGER PRIMARY KEY AUTOINCREMENT, requester INTEGER, helper INTEGER,
  comp TEXT, minutes INTEGER, task TEXT, status TEXT, created INTEGER, responded INTEGER);
CREATE TABLE IF NOT EXISTS study_scores (learner INTEGER, test TEXT, score REAL, day INTEGER,
  PRIMARY KEY (learner, test));
"""


def today() -> int:
    """Day number used for reviews and evidence. Tests and the demo seed replace it to control time."""
    return date.today().toordinal()


def db_path() -> Path:
    env = os.environ.get("DATAPASS_DB")
    return (ROOT / env if not Path(env).is_absolute() else Path(env)) if env else path("database_file")


def connect(db_file: Optional[Path] = None) -> sqlite3.Connection:
    f = Path(db_file) if db_file else db_path()
    f.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(f, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    return con


@contextmanager
def transaction(con: sqlite3.Connection):
    """Commit on success, roll back on error. Nested use joins the outer transaction."""
    if con.in_transaction:
        yield con
        return
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise


def load_content(con: sqlite3.Connection, content: Optional[Content] = None) -> dict:
    """Empty the four content tables and fill them from the JSON bank. Safe to run twice."""
    c = content or get_content()
    b = c.bank
    with transaction(con):
        for t in ("items", "misconceptions", "tasks", "sections"):
            con.execute(f"DELETE FROM {t}")
        con.executemany("INSERT INTO sections VALUES (?,?,?,?,?,?,?,?,?)",
                        [(s.id, s.comp, s.level, s.course, s.title, s.objective, s.body, s.example,
                          json.dumps(s.keywords)) for s in b.SECTIONS])
        con.executemany("INSERT INTO items VALUES (?,?,?,?,?,?)",
                        [(i.id, i.section, i.role, i.type, i.stem, i.model_dump_json()) for i in b.ITEMS])
        con.executemany("INSERT INTO misconceptions VALUES (?,?,?)",
                        [(k, m.label, m.section) for k, m in b.MISCONCEPTIONS.items()])
        con.executemany("INSERT INTO tasks VALUES (?,?,?,?,?)",
                        [(t.id, t.comp, t.level, t.title, t.model_dump_json()) for t in b.TASKS])
    return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("sections", "items", "misconceptions", "tasks")}


LEARNER_TABLES = ("agent_log", "events", "evidence", "reviews", "diagnostics", "interpretations", "tutor_log",
                  "nudges", "group_members", "groups", "help_requests", "study_scores", "learners")


def clear_learner_data(con: sqlite3.Connection):
    """Delete every learner and everything about them (used by the demo reset). Content is kept."""
    with transaction(con):
        for t in LEARNER_TABLES:
            con.execute(f"DELETE FROM {t}")
        con.execute("DELETE FROM sqlite_sequence")
