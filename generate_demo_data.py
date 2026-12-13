"""
generate_demo_data.py
=====================
Run this ONCE to insert 7 days of realistic sample data
so you can show charts during demos or presentations.

Usage:
    python generate_demo_data.py
"""

import sqlite3
import random
from datetime import date, timedelta, datetime
from database import initialize_database, DB_PATH, update_daily_summary

initialize_database()

# ── 7-day sample schedule ─────────────────────────────────────────────────────
# (social_media_mins, study_mins, focus, mood, tasks, notes)
DAYS = [
    (90,  30,  4, 5, 1, "Wasted morning on Instagram. Barely opened textbook."),
    (60,  90,  6, 6, 2, "Better day. Finished OS assignment."),
    (45, 120,  8, 8, 4, "Great focus. Covered 3 DBMS chapters."),
    (120, 20,  3, 4, 0, "YouTube rabbit hole. Very unproductive."),
    (30, 150,  9, 9, 5, "Best day! Completed mini project backend."),
    (75,  75,  6, 7, 2, "Balanced but can do better."),
    (40, 110,  7, 8, 3, "Studied Networks. Short social breaks only."),
]

APPS_SOCIAL = [
    ("Chrome", "Instagram - Google Chrome"),
    ("Chrome", "YouTube - Google Chrome"),
    ("Chrome", "Reddit - Google Chrome"),
    ("WhatsApp", "WhatsApp"),
    ("Chrome", "Twitter / X - Google Chrome"),
]
APPS_STUDY = [
    ("Code", "app.py - Visual Studio Code"),
    ("Code", "database.py - Visual Studio Code"),
    ("Chrome", "Python Documentation - Google Chrome"),
    ("Chrome", "Coursera - Machine Learning Course"),
    ("Chrome", "GeeksforGeeks - Stack Tutorial"),
    ("Acrobat", "DBMS_Unit3.pdf - Adobe Acrobat"),
]
APPS_OTHER = [
    ("Explorer", "This PC - File Explorer"),
    ("Notepad",  "notes.txt - Notepad"),
    ("Settings", "Settings"),
]

conn = sqlite3.connect(DB_PATH, timeout=10)
conn.execute("PRAGMA journal_mode=WAL")
c = conn.cursor()

today = date.today()

for i, (sm_mins, st_mins, focus, mood, tasks, notes) in enumerate(DAYS):
    target_date = (today - timedelta(days=len(DAYS) - i)).strftime("%Y-%m-%d")
    print(f"  Inserting {target_date}  (study={st_mins}m  social={sm_mins}m)")

    def insert_sessions(app_list, category, total_minutes):
        remaining = total_minutes * 60  # convert to seconds
        hour = random.randint(8, 20)
        minute = 0
        while remaining > 30:
            duration = random.randint(60, min(int(remaining), 900))
            app, title = random.choice(app_list)
            ts = f"{target_date} {hour:02d}:{minute:02d}:00"
            c.execute("""
                INSERT INTO app_sessions (date, timestamp, app_name, window_title, category, duration_seconds)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (target_date, ts, app, title, category, duration))
            remaining -= duration
            minute += duration // 60
            if minute >= 60:
                hour += minute // 60
                minute = minute % 60
            if hour >= 23:
                break

    insert_sessions(APPS_SOCIAL, "social_media", sm_mins)
    insert_sessions(APPS_STUDY,  "study",         st_mins)
    insert_sessions(APPS_OTHER,  "other",         random.randint(20, 60))

    conn.commit()

    # Upsert daily_summary with manual fields
    c.execute("INSERT OR IGNORE INTO daily_summary (date) VALUES (?)", (target_date,))
    c.execute("""
        UPDATE daily_summary
        SET focus_score=?, mood_score=?, tasks_completed=?, notes=?
        WHERE date=?
    """, (focus, mood, tasks, notes, target_date))
    conn.commit()

    update_daily_summary(target_date)   # recalculate efficiency

conn.close()
print("\n✅ Demo data inserted for", len(DAYS), "days.")
print("   Refresh the Streamlit dashboard to see the charts!")