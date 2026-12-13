"""
popup_manager.py  —  In-app Modal Dialog Manager
==================================================
Instead of tkinter OS windows, modals are rendered as full-screen
HTML overlays INSIDE the Streamlit browser app.

How it works:
  1. tracker.py calls social_media_warning() / cooldown_warning() / study_break_warning()
  2. These functions write a request to modal_state.json
  3. user_portal.py reads modal_state.json on every page load and renders the overlay
  4. Student clicks the button → modal_state.json is cleared → overlay disappears

modal_state.json format:
  {"type": "none"}
  {"type": "social_warning",  "minutes": 10}
  {"type": "cooldown",        "cooldown_until": 1234567890.0}
  {"type": "study_break",     "hours": 1.0}
"""

import json, os, time

_HERE      = os.path.dirname(os.path.abspath(__file__))
MODAL_FILE = os.path.join(_HERE, "modal_state.json")


def _write(data: dict):
    try:
        with open(MODAL_FILE, "w") as f:
            json.dump(data, f)
    except Exception as e:
        print(f"[modal] write error: {e}")


def read_modal() -> dict:
    try:
        with open(MODAL_FILE) as f:
            return json.load(f)
    except Exception:
        return {"type": "none"}


def clear_modal():
    _write({"type": "none"})


# Called by tracker.py — writes the modal request (on_close ignored, handled by portal)
def social_media_warning(minutes=10, on_close=None):
    current = read_modal()
    # Don't overwrite an active cooldown
    if current.get("type") == "cooldown":
        return
    _write({"type": "social_warning", "minutes": int(minutes)})
    print(f"[modal] ⚠  social_warning written ({minutes} min)")


def cooldown_warning(on_expire=None):
    _write({
        "type":           "cooldown",
        "cooldown_until": time.time() + 300,   # 5 minutes from now
    })
    print("[modal] 🔒 cooldown written (5 min)")


def study_break_warning(hours=1.0):
    current = read_modal()
    # Don't overwrite warning or cooldown
    if current.get("type") in ("social_warning", "cooldown"):
        return
    _write({"type": "study_break", "hours": round(float(hours), 1)})
    print(f"[modal] 🎉 study_break written ({hours:.1f}h)")