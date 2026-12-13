"""
diagnose.py — Run this to test if window detection works on your PC.
Usage:  python diagnose.py
"""

import platform
import sys

print("=" * 55)
print("  Study Tracker — Window Detection Diagnostics")
print("=" * 55)
print(f"\nOS: {platform.system()} {platform.release()}")
print(f"Python: {sys.version}\n")

# ── Test 1: pygetwindow ───────────────────────────────────
print("TEST 1 — pygetwindow")
try:
    import pygetwindow as gw
    win = gw.getActiveWindow()
    if win and win.title:
        print(f"  ✅ Works!  Active window: '{win.title}'")
    else:
        print("  ⚠️  Installed but returned empty title.")
        print("     Try clicking on a browser window first, then re-run.")
except ImportError:
    print("  ❌ NOT installed.  Fix: pip install pygetwindow")
except Exception as e:
    print(f"  ❌ Error: {e}")

# ── Test 2: ctypes (built-in fallback for Windows) ────────
print("\nTEST 2 — ctypes (Windows built-in)")
try:
    import ctypes
    hwnd   = ctypes.windll.user32.GetForegroundWindow()
    length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
    buf    = ctypes.create_unicode_buffer(length + 1)
    ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
    title  = buf.value
    if title:
        print(f"  ✅ Works!  Active window: '{title}'")
    else:
        print("  ⚠️  ctypes worked but title is empty.")
        print("     Make sure a window is focused when you run this.")
except Exception as e:
    print(f"  ❌ Error: {e}")

# ── Test 3: Database ──────────────────────────────────────
print("\nTEST 3 — Database")
try:
    import sqlite3, os
    from database import DB_PATH, initialize_database, get_recent_sessions
    initialize_database()
    sessions = get_recent_sessions(5)
    print(f"  ✅ DB found: {DB_PATH}")
    print(f"     Rows in app_sessions: {len(sessions)}")
    if sessions:
        print(f"     Latest: [{sessions[0]['category']}] {sessions[0]['window_title'][:50]}")
    else:
        print("     No sessions saved yet.")
except Exception as e:
    print(f"  ❌ DB error: {e}")

print("\n" + "=" * 55)
print("  Share the output above with your teacher/helper.")
print("=" * 55)