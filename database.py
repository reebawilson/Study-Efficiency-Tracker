"""
database.py  -  SQLite Data Layer  (Django-inspired Models)
============================================================

All database models and CRUD operations for the Study Efficiency Tracker.

Models (Tables):
  admin_users     --- administrator accounts
  student_users   --- student accounts
  parent_users    --- parent accounts
  app_sessions    --- per-window tracking events (scoped per student)
  daily_summary   --- aggregated daily stats (scoped per student)
  email_config    --- Gmail SMTP credentials for sending emails
"""

import sqlite3, json, os, hashlib, time as _time
from datetime import datetime, date

_HERE       = os.path.dirname(os.path.abspath(__file__))
DB_PATH     = os.path.join(_HERE, "study_tracker.db")
STATUS_FILE = os.path.join(_HERE, "tracker_status.json")

_SCHEMA_VER = 6   # bumped to 6 to add email_config table

def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=60, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=60000")   # wait up to 60s before raising locked
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA wal_checkpoint(PASSIVE)")
    return conn

def _run_with_retry(fn, retries=15, delay=1.0):
    """Run fn(conn, cursor). Retries on OperationalError (database is locked)."""
    last_err = None
    for attempt in range(retries):
        try:
            conn = get_conn()
            c    = conn.cursor()
            fn(conn, c)
            conn.commit()
            conn.close()
            return
        except sqlite3.OperationalError as e:
            last_err = e
            if "locked" in str(e).lower():
                print(f"[db] DB locked, retrying in {delay}s... (attempt {attempt+1}/{retries})")
                _time.sleep(delay)
            else:
                raise
        except Exception:
            raise
    print(f"[db] WARNING: Could not acquire DB lock after {retries} attempts: {last_err}")

def initialize_database():

    def _init(conn, c):
        # ── Create tables ─────────────────────────────────────────────────────
        c.execute("""CREATE TABLE IF NOT EXISTS admin_users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            email         TEXT DEFAULT '',
            created_at    TEXT DEFAULT CURRENT_TIMESTAMP)""")

        c.execute("""CREATE TABLE IF NOT EXISTS student_users (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            username         TEXT UNIQUE NOT NULL,
            password_hash    TEXT NOT NULL,
            full_name        TEXT DEFAULT '',
            email            TEXT DEFAULT '',
            parent_username  TEXT DEFAULT '',
            created_at       TEXT DEFAULT CURRENT_TIMESTAMP)""")

        c.execute("""CREATE TABLE IF NOT EXISTS parent_users (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            username       TEXT UNIQUE NOT NULL,
            password_hash  TEXT NOT NULL,
            full_name      TEXT DEFAULT '',
            email          TEXT DEFAULT '',
            kid_username   TEXT DEFAULT '',
            kid_name       TEXT DEFAULT 'Student',
            notify_email   TEXT DEFAULT '',
            created_at     TEXT DEFAULT CURRENT_TIMESTAMP)""")

        c.execute("""CREATE TABLE IF NOT EXISTS app_sessions (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            student_username TEXT DEFAULT 'default',
            date             TEXT NOT NULL,
            timestamp        TEXT NOT NULL,
            app_name         TEXT NOT NULL,
            window_title     TEXT NOT NULL,
            category         TEXT NOT NULL,
            duration_seconds INTEGER DEFAULT 0)""")

        c.execute("""CREATE TABLE IF NOT EXISTS daily_summary (
            id                         INTEGER PRIMARY KEY AUTOINCREMENT,
            student_username           TEXT DEFAULT 'default',
            date                       TEXT NOT NULL,
            total_social_media_minutes REAL DEFAULT 0,
            total_study_minutes        REAL DEFAULT 0,
            total_other_minutes        REAL DEFAULT 0,
            focus_score                INTEGER DEFAULT 0,
            mood_score                 INTEGER DEFAULT 0,
            tasks_completed            INTEGER DEFAULT 0,
            notes                      TEXT DEFAULT '',
            efficiency_score           REAL DEFAULT 0,
            UNIQUE(student_username, date))""")

        # ── NEW: Email config table ──────────────────────────────────────────
        c.execute("""CREATE TABLE IF NOT EXISTS email_config (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            gmail_sender      TEXT DEFAULT '',
            gmail_app_password TEXT DEFAULT '',
            updated_at        TEXT DEFAULT CURRENT_TIMESTAMP)""")

        # ── Schema version table ─────────────────────────────────────────────
        c.execute("""CREATE TABLE IF NOT EXISTS _schema_version (
            version INTEGER PRIMARY KEY)""")

        c.execute("CREATE INDEX IF NOT EXISTS idx_date    ON app_sessions(date)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_student ON app_sessions(student_username)")

        # ── Check if migrations already ran ──────────────────────────────────
        row = c.execute("SELECT version FROM _schema_version").fetchone()
        current_ver = row["version"] if row else 0

        if current_ver < _SCHEMA_VER:
            print(f"[db] Running migrations (schema {current_ver} → {_SCHEMA_VER})...")

            def _add_col(table, col, coltype="TEXT DEFAULT ''"):
                existing = [r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()]
                if col not in existing:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {coltype}")
                    print(f"  + {table}.{col}")

            _add_col("student_users", "full_name")
            _add_col("student_users", "email")
            _add_col("student_users", "parent_username")
            _add_col("parent_users",  "full_name")
            _add_col("parent_users",  "email")
            _add_col("parent_users",  "kid_username")
            _add_col("parent_users",  "kid_name",    "TEXT DEFAULT 'Student'")
            _add_col("parent_users",  "notify_email")
            _add_col("admin_users",   "email")
            _add_col("app_sessions",  "student_username", "TEXT DEFAULT 'default'")
            _add_col("daily_summary", "student_username", "TEXT DEFAULT 'default'")

            # Fix daily_summary UNIQUE constraint if old schema
            try:
                c.execute("INSERT OR IGNORE INTO daily_summary (student_username, date) "
                          "VALUES ('__test__', '2000-01-01')")
                c.execute("DELETE FROM daily_summary WHERE date='2000-01-01' "
                          "AND student_username='__test__'")
            except Exception:
                print("  Rebuilding daily_summary table (UNIQUE constraint fix)...")
                c.execute("ALTER TABLE daily_summary RENAME TO daily_summary_old")
                c.execute("""CREATE TABLE daily_summary (
                    id                         INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_username           TEXT DEFAULT 'default',
                    date                       TEXT NOT NULL,
                    total_social_media_minutes REAL DEFAULT 0,
                    total_study_minutes        REAL DEFAULT 0,
                    total_other_minutes        REAL DEFAULT 0,
                    focus_score                INTEGER DEFAULT 0,
                    mood_score                 INTEGER DEFAULT 0,
                    tasks_completed            INTEGER DEFAULT 0,
                    notes                      TEXT DEFAULT '',
                    efficiency_score           REAL DEFAULT 0,
                    UNIQUE(student_username, date))""")
                c.execute("""INSERT INTO daily_summary
                    (student_username,date,total_social_media_minutes,
                     total_study_minutes,total_other_minutes,focus_score,
                     mood_score,tasks_completed,notes,efficiency_score)
                    SELECT COALESCE(student_username,'default'),date,
                    total_social_media_minutes,total_study_minutes,
                    total_other_minutes,focus_score,mood_score,
                    tasks_completed,notes,efficiency_score
                    FROM daily_summary_old""")
                c.execute("DROP TABLE daily_summary_old")
                print("  daily_summary rebuilt OK")

            # Ensure email_config has one default row
            c.execute("INSERT OR IGNORE INTO email_config (id, gmail_sender, gmail_app_password) VALUES (1, '', '')")

            # Mark migrations done
            c.execute("DELETE FROM _schema_version")
            c.execute("INSERT INTO _schema_version (version) VALUES (?)", (_SCHEMA_VER,))
            print(f"[db] Migrations complete. Schema version = {_SCHEMA_VER}")

        else:
            # Ensure email_config has at least one row even on existing installs
            existing = c.execute("SELECT COUNT(*) FROM email_config").fetchone()[0]
            if existing == 0:
                c.execute("INSERT INTO email_config (id, gmail_sender, gmail_app_password) VALUES (1, '', '')")

        # Default admin (always ensure it exists)
        c.execute("INSERT OR IGNORE INTO admin_users (username,password_hash,email) "
                  "VALUES (?,?,?)", ("admin", _hash("admin123"), "admin@tracker.com"))

    _run_with_retry(_init)

def _hash(pw): return hashlib.sha256(pw.strip().encode()).hexdigest()

# ═══════════════════════════════════════════════════════════════════════════════
# EMAIL CONFIG
# ═══════════════════════════════════════════════════════════════════════════════

def get_email_config():
    """Return {'gmail_sender': ..., 'gmail_app_password': ...} or empty dict."""
    try:
        conn = get_conn()
        row  = conn.execute("SELECT gmail_sender, gmail_app_password FROM email_config WHERE id=1").fetchone()
        conn.close()
        return dict(row) if row else {"gmail_sender": "", "gmail_app_password": ""}
    except Exception:
        return {"gmail_sender": "", "gmail_app_password": ""}

def save_email_config(gmail_sender, gmail_app_password):
    def _save(conn, c):
        c.execute("INSERT OR REPLACE INTO email_config (id, gmail_sender, gmail_app_password, updated_at) "
                  "VALUES (1, ?, ?, ?)",
                  (gmail_sender.strip(), gmail_app_password.strip(),
                   datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    _run_with_retry(_save)

# ═══════════════════════════════════════════════════════════════════════════════
# ADMIN
# ═══════════════════════════════════════════════════════════════════════════════

def login_admin(username, password):
    conn = get_conn()
    row  = conn.execute("SELECT * FROM admin_users WHERE username=? AND password_hash=?",
                        (username.strip(), _hash(password))).fetchone()
    conn.close(); return dict(row) if row else None

def register_admin(username, password, email=""):
    if not username.strip() or not password.strip():
        return False, "Username and password required."
    try:
        conn = get_conn()
        conn.execute("INSERT INTO admin_users (username,password_hash,email) VALUES (?,?,?)",
                     (username.strip(), _hash(password), email.strip()))
        conn.commit(); conn.close(); return True, "Admin account created!"
    except sqlite3.IntegrityError:
        return False, f"Username '{username}' already taken."
    except Exception as e:
        return False, str(e)

def change_admin_password(username, new_password):
    conn = get_conn()
    conn.execute("UPDATE admin_users SET password_hash=? WHERE username=?",
                 (_hash(new_password), username))
    conn.commit(); conn.close()

def get_all_students():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM student_users ORDER BY created_at DESC").fetchall()
    conn.close(); return [dict(r) for r in rows]

def get_all_parents():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM parent_users ORDER BY created_at DESC").fetchall()
    conn.close(); return [dict(r) for r in rows]

def delete_student(username):
    conn = get_conn()
    conn.execute("DELETE FROM student_users WHERE username=?", (username,))
    conn.execute("DELETE FROM app_sessions WHERE student_username=?", (username,))
    conn.execute("DELETE FROM daily_summary WHERE student_username=?", (username,))
    conn.commit(); conn.close()

def delete_parent(username):
    conn = get_conn()
    conn.execute("DELETE FROM parent_users WHERE username=?", (username,))
    conn.commit(); conn.close()

def admin_get_student_summary(student_username):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM daily_summary WHERE student_username=? ORDER BY date DESC LIMIT 30",
        (student_username,)).fetchall()
    conn.close(); return [dict(r) for r in rows]

def get_platform_stats():
    """Overall platform stats for admin dashboard."""
    conn = get_conn()
    students = conn.execute("SELECT COUNT(*) FROM student_users").fetchone()[0]
    parents  = conn.execute("SELECT COUNT(*) FROM parent_users").fetchone()[0]
    sessions = conn.execute("SELECT COUNT(*) FROM app_sessions").fetchone()[0]
    avg_eff  = conn.execute(
        "SELECT AVG(efficiency_score) FROM daily_summary WHERE date=?",
        (date.today().strftime("%Y-%m-%d"),)).fetchone()[0] or 0
    conn.close()
    return {"students": students, "parents": parents,
            "sessions": sessions, "avg_efficiency": round(avg_eff, 1)}

# ═══════════════════════════════════════════════════════════════════════════════
# STUDENT
# ═══════════════════════════════════════════════════════════════════════════════

def register_student(username, password, full_name, email, parent_username=""):
    if not username.strip() or not password.strip():
        return False, "Username and password required."
    try:
        conn = get_conn()
        conn.execute(
            "INSERT INTO student_users (username,password_hash,full_name,email,parent_username) VALUES (?,?,?,?,?)",
            (username.strip(), _hash(password), full_name.strip(),
             email.strip(), parent_username.strip()))
        conn.commit(); conn.close(); return True, "Account created!"
    except sqlite3.IntegrityError:
        return False, f"Username '{username}' already taken."
    except Exception as e:
        return False, str(e)

def login_student(username, password):
    conn = get_conn()
    row  = conn.execute("SELECT * FROM student_users WHERE username=? AND password_hash=?",
                        (username.strip(), _hash(password))).fetchone()
    conn.close(); return dict(row) if row else None

def get_student(username):
    conn = get_conn()
    row  = conn.execute("SELECT * FROM student_users WHERE username=?", (username,)).fetchone()
    conn.close(); return dict(row) if row else None

def update_student_profile(username, full_name, email):
    conn = get_conn()
    conn.execute("UPDATE student_users SET full_name=?,email=? WHERE username=?",
                 (full_name, email, username))
    conn.commit(); conn.close()

def change_student_password(username, new_password):
    conn = get_conn()
    conn.execute("UPDATE student_users SET password_hash=? WHERE username=?",
                 (_hash(new_password), username))
    conn.commit(); conn.close()

# ═══════════════════════════════════════════════════════════════════════════════
# PARENT
# ═══════════════════════════════════════════════════════════════════════════════

def register_parent(username, password, full_name, email,
                    kid_username, kid_name, notify_email=""):
    if not username.strip() or not password.strip():
        return False, "Username and password required."
    try:
        conn = get_conn()
        conn.execute(
            "INSERT INTO parent_users (username,password_hash,full_name,email,kid_username,kid_name,notify_email) VALUES (?,?,?,?,?,?,?)",
            (username.strip(), _hash(password), full_name.strip(),
             email.strip(), kid_username.strip(), kid_name.strip(),
             (notify_email or email).strip()))
        conn.commit(); conn.close(); return True, "Parent account created!"
    except sqlite3.IntegrityError:
        return False, f"Username '{username}' already taken."
    except Exception as e:
        return False, str(e)

def login_parent(username, password):
    conn = get_conn()
    row  = conn.execute("SELECT * FROM parent_users WHERE username=? AND password_hash=?",
                        (username.strip(), _hash(password))).fetchone()
    conn.close(); return dict(row) if row else None

def get_parent(username):
    conn = get_conn()
    row  = conn.execute("SELECT * FROM parent_users WHERE username=?", (username,)).fetchone()
    conn.close(); return dict(row) if row else None

def update_parent_profile(username, full_name, kid_username, kid_name, notify_email):
    conn = get_conn()
    conn.execute(
        "UPDATE parent_users SET full_name=?,kid_username=?,kid_name=?,notify_email=? WHERE username=?",
        (full_name, kid_username, kid_name, notify_email, username))
    conn.commit(); conn.close()

def change_parent_password(username, new_password):
    conn = get_conn()
    conn.execute("UPDATE parent_users SET password_hash=? WHERE username=?",
                 (_hash(new_password), username))
    conn.commit(); conn.close()

# ═══════════════════════════════════════════════════════════════════════════════
# TRACKING DATA  (student-scoped)
# ═══════════════════════════════════════════════════════════════════════════════

def insert_app_session(app_name, window_title, category, duration_seconds,
                       student_username="default"):
    """Insert a session record — uses retry to handle DB lock."""
    if duration_seconds < 2:
        return

    def _insert(conn, c):
        now = datetime.now()
        c.execute(
            "INSERT INTO app_sessions "
            "(student_username,date,timestamp,app_name,window_title,category,duration_seconds) "
            "VALUES (?,?,?,?,?,?,?)",
            (student_username,
             now.strftime("%Y-%m-%d"),
             now.strftime("%Y-%m-%d %H:%M:%S"),
             app_name, window_title, category, duration_seconds))

    _run_with_retry(_insert, retries=15, delay=0.8)

def update_daily_summary(target_date=None, student_username="default"):
    """Recalculate and save daily totals. Uses DELETE+INSERT to avoid UNIQUE constraint issues."""
    if not target_date:
        target_date = date.today().strftime("%Y-%m-%d")

    def _update(conn, c):
        # Read totals directly from app_sessions
        c.execute(
            "SELECT category, COALESCE(SUM(duration_seconds),0) AS secs "
            "FROM app_sessions WHERE date=? AND student_username=? GROUP BY category",
            (target_date, student_username))

        totals = {"social_media": 0.0, "study": 0.0, "other": 0.0}
        for row in c.fetchall():
            totals[row["category"]] = row["secs"] / 60.0

        sm    = round(totals["social_media"], 2)
        st    = round(totals["study"], 2)
        oth   = round(totals["other"], 2)
        score = round(max(0.0, min(100.0,
                50.0 + min(40.0, (st/120.0)*40.0) - min(40.0, (sm/120.0)*40.0))), 1)

        # Preserve manual fields
        existing = c.execute(
            "SELECT focus_score,mood_score,tasks_completed,notes "
            "FROM daily_summary WHERE student_username=? AND date=?",
            (student_username, target_date)).fetchone()

        focus = existing["focus_score"]    if existing else 0
        mood  = existing["mood_score"]     if existing else 0
        tasks = existing["tasks_completed"] if existing else 0
        notes = existing["notes"]          if existing else ""

        c.execute("DELETE FROM daily_summary WHERE student_username=? AND date=?",
                  (student_username, target_date))
        c.execute(
            "INSERT INTO daily_summary "
            "(student_username,date,total_social_media_minutes,total_study_minutes,"
            "total_other_minutes,efficiency_score,focus_score,mood_score,tasks_completed,notes) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (student_username, target_date, sm, st, oth, score, focus, mood, tasks, notes))

    _run_with_retry(_update, retries=15, delay=0.8)

    # Return the computed values for logging
    try:
        conn = get_conn()
        row  = conn.execute(
            "SELECT total_social_media_minutes, total_study_minutes, efficiency_score "
            "FROM daily_summary WHERE student_username=? AND date=?",
            (student_username, target_date)).fetchone()
        conn.close()
        if row:
            return row["total_social_media_minutes"], row["total_study_minutes"], row["efficiency_score"]
    except Exception:
        pass
    return 0.0, 0.0, 0.0

def get_today_totals(student_username="default"):
    """
    Read today's totals DIRECTLY from app_sessions --- bypasses daily_summary entirely.
    Used by the dashboard so metrics always reflect real-time data.
    """
    today = date.today().strftime("%Y-%m-%d")
    conn  = get_conn()
    rows  = conn.execute(
        "SELECT category, COALESCE(SUM(duration_seconds),0) AS secs "
        "FROM app_sessions WHERE date=? AND student_username=? GROUP BY category",
        (today, student_username)).fetchall()
    conn.close()

    totals = {"social_media": 0.0, "study": 0.0, "other": 0.0}
    for r in rows:
        totals[r["category"]] = r["secs"] / 60.0

    sm    = round(totals["social_media"], 2)
    st    = round(totals["study"], 2)
    oth   = round(totals["other"], 2)
    score = round(max(0.0, min(100.0,
            50.0 + min(40.0, (st/120.0)*40.0) - min(40.0, (sm/120.0)*40.0))), 1)

    return sm, st, oth, score

def get_all_summaries_computed(student_username="default"):
    """Build per-day summaries DIRECTLY from app_sessions."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT date, category, COALESCE(SUM(duration_seconds),0) AS secs "
        "FROM app_sessions WHERE student_username=? "
        "GROUP BY date, category ORDER BY date ASC",
        (student_username,)).fetchall()
    conn.close()

    if not rows:
        return []

    from collections import defaultdict
    days = defaultdict(lambda: {"social_media": 0.0, "study": 0.0, "other": 0.0})
    for r in rows:
        days[r["date"]][r["category"]] = r["secs"] / 60.0

    result = []
    for d in sorted(days.keys()):
        sm  = round(days[d]["social_media"], 2)
        st  = round(days[d]["study"], 2)
        oth = round(days[d]["other"], 2)
        eff = round(max(0.0, min(100.0,
              50.0 + min(40.0,(st/120.0)*40.0) - min(40.0,(sm/120.0)*40.0))), 1)
        result.append({
            "date": d,
            "total_social_media_minutes": sm,
            "total_study_minutes": st,
            "total_other_minutes": oth,
            "efficiency_score": eff,
            "focus_score": 0, "mood_score": 0,
            "tasks_completed": 0, "notes": "",
        })
    return result

def save_manual_entry(target_date, focus, mood, tasks, notes,
                      student_username="default"):
    def _save(conn, c):
        c.execute(
            "INSERT OR IGNORE INTO daily_summary (student_username,date) VALUES (?,?)",
            (student_username, target_date))
        c.execute(
            "UPDATE daily_summary SET focus_score=?,mood_score=?,tasks_completed=?,notes=? "
            "WHERE student_username=? AND date=?",
            (focus, mood, tasks, notes, student_username, target_date))
    _run_with_retry(_save)

def get_daily_summary(target_date=None, student_username="default"):
    if not target_date:
        target_date = date.today().strftime("%Y-%m-%d")
    conn = get_conn()
    row  = conn.execute(
        "SELECT * FROM daily_summary WHERE student_username=? AND date=?",
        (student_username, target_date)).fetchone()
    conn.close(); return dict(row) if row else {}

def get_all_summaries(student_username="default"):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM daily_summary WHERE student_username=? ORDER BY date ASC",
        (student_username,)).fetchall()
    conn.close(); return [dict(r) for r in rows]

def get_today_app_breakdown(student_username="default"):
    today = date.today().strftime("%Y-%m-%d"); conn = get_conn()
    rows  = conn.execute(
        "SELECT app_name,category,SUM(duration_seconds)/60.0 AS minutes "
        "FROM app_sessions WHERE date=? AND student_username=? "
        "GROUP BY app_name,category ORDER BY minutes DESC",
        (today, student_username)).fetchall()
    conn.close(); return [dict(r) for r in rows]

def get_recent_sessions(limit=200, student_username="default"):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM app_sessions WHERE student_username=? ORDER BY timestamp DESC LIMIT ?",
        (student_username, limit)).fetchall()
    conn.close(); return [dict(r) for r in rows]

def get_sessions_since(since_ts, limit=200, student_username="default"):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM app_sessions WHERE student_username=? AND timestamp>=? ORDER BY timestamp DESC LIMIT ?",
        (student_username, since_ts, limit)).fetchall()
    conn.close(); return [dict(r) for r in rows]

# ═══════════════════════════════════════════════════════════════════════════════
# TRACKER STATUS
# ═══════════════════════════════════════════════════════════════════════════════

def write_tracker_status(current_app, category, session_secs,
                         daily_totals, session_started=None,
                         student_username="default"):
    data = {
        "running":         True,
        "pid":             os.getpid(),
        "student":         student_username,
        "last_updated":    datetime.now().strftime("%H:%M:%S"),
        "current_app":     current_app,
        "category":        category,
        "session_secs":    int(session_secs),
        "session_started": session_started or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "daily": {
            "study_mins":  round(daily_totals.get("study",        0) / 60, 1),
            "social_mins": round(daily_totals.get("social_media", 0) / 60, 1),
            "other_mins":  round(daily_totals.get("other",        0) / 60, 1),
        }
    }
    try:
        with open(STATUS_FILE, "w") as f: json.dump(data, f, indent=2)
    except: pass

def read_tracker_status():
    if not os.path.exists(STATUS_FILE): return {"running": False}
    try:
        with open(STATUS_FILE) as f: return json.load(f)
    except: return {"running": False}

def clear_tracker_status():
    try:
        with open(STATUS_FILE, "w") as f:
            json.dump({"running": False,
                       "last_updated": datetime.now().strftime("%H:%M:%S")}, f)
    except: pass

if __name__ == "__main__":
    initialize_database()