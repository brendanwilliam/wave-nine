"""Saves reps in SQLite, plus a small raw log per rep so a count can be re-checked."""

import csv
import gzip
import io
import json
import sqlite3
import threading
import time
from pathlib import Path

KEEP_LOGS = 60


class Store:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.logs = self.folder / "logs"
        self.logs.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(str(self.folder / "reps.db"), check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS reps (
            id INTEGER PRIMARY KEY, started_at REAL NOT NULL, style TEXT NOT NULL,
            style_fixed INTEGER NOT NULL DEFAULT 0, data TEXT NOT NULL)""")
        self.db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
        self.db.commit()

    def add(self, result, samples):
        with self.lock:
            cur = self.db.execute("INSERT INTO reps (started_at, style, data) VALUES (?,?,?)",
                                  (result["started_at"], result["style"], json.dumps(result)))
            self.db.commit()
            rep_id = cur.lastrowid
        if samples:
            with gzip.open(self.logs / f"rep-{rep_id}.jsonl.gz", "wt") as out:
                for row in samples:
                    out.write(json.dumps(row) + "\n")
            old = sorted(self.logs.glob("rep-*.gz"), key=lambda p: p.stat().st_mtime)
            for path in old[:-KEEP_LOGS]:
                path.unlink()
        return rep_id

    def reps(self):
        with self.lock:
            rows = self.db.execute(
                "SELECT id, style, style_fixed, data FROM reps ORDER BY started_at, id").fetchall()
        out = []
        for rep_id, style, fixed, data in rows:
            rep = json.loads(data)
            rep.update(id=rep_id, style=style, style_fixed=bool(fixed))
            out.append(rep)
        return out

    def update(self, rep_id, result):
        """Replace a rep's counts after a recount. A style you set by hand stays."""
        with self.lock:
            row = self.db.execute("SELECT data, style, style_fixed FROM reps WHERE id=?", (rep_id,)).fetchone()
            if row is None:
                return False
            result = dict(result, started_at=json.loads(row[0])["started_at"])
            style = row[1] if row[2] else result["style"]
            self.db.execute("UPDATE reps SET data=?, style=? WHERE id=?", (json.dumps(result), style, rep_id))
            self.db.commit()
        return True

    def set_style(self, rep_id, style):
        with self.lock:
            self.db.execute("UPDATE reps SET style=?, style_fixed=1 WHERE id=?", (style, rep_id))
            self.db.commit()

    def delete(self, rep_id):
        with self.lock:
            self.db.execute("DELETE FROM reps WHERE id=?", (rep_id,))
            self.db.commit()
        path = self.logs / f"rep-{int(rep_id)}.jsonl.gz"
        if path.exists():
            path.unlink()

    def get(self, key, default):
        with self.lock:
            row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, key, value):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, json.dumps(value)))
            self.db.commit()

    def csv(self):
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["date", "champion", "style", "finished", "ends", "level_6_at_s", "cs", "cs_available",
                    "melee", "caster", "cannon", "missed_melee", "missed_caster", "missed_cannon",
                    "gold", "gold_missed", "ability_casts", "notes"])
        for r in self.reps():
            t = r["totals"]
            w.writerow([time.strftime("%Y-%m-%d %H:%M", time.localtime(r["started_at"])), r["champion"],
                        r["style"], r["complete"], "after wave 9" if r["include_six_wave"] else "at level 6",
                        r["six_at"], t["cs"], t["of"],
                        *(t["got"][k] for k in ("melee", "caster", "cannon")),
                        *(t["missed"][k] for k in ("melee", "caster", "cannon")),
                        t["gold"], t["gold_missed"], r["casts"], "; ".join(r["notes"])])
        return out.getvalue()
