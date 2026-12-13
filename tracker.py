"""
tracker.py  -  Background Screen-Time Monitor
==============================================
Tracker runs FOREVER until Stop Tracker is clicked.
Uses ALL notification methods simultaneously - at least one WILL work.
"""

import time, os, platform, signal, json, subprocess, sys, threading
from datetime import datetime, date
from database import (insert_app_session, update_daily_summary,
                      write_tracker_status, clear_tracker_status, get_parent)
from notify   import send_social_media_alert, send_weekly_report, build_weekly_stats

# ─────────────────────────────────────────────────────────────────────────────
#  THRESHOLDS  (change these to test faster)
# ─────────────────────────────────────────────────────────────────────────────
CHECK_INTERVAL   = 3     # seconds between each window check
FORCE_SAVE_EVERY = 30
DB_UPDATE_EVERY  = 60
MIN_SAVE_SECONDS = 1

SOCIAL_WARN_SECS     = 600   # 10 minutes → first warning notification
AUTO_EMAIL_SECS      = 900   # 15 minutes → auto email to parent
COOLDOWN_WINDOW_SECS = 180   # 3 minutes  → repeat offence window
STUDY_BREAK_SECS     = 3600  # 60 minutes → study break reminder

_HERE        = os.path.dirname(os.path.abspath(__file__))
SESSION_FILE = os.path.join(_HERE, "active_session.json")

# ─────────────────────────────────────────────────────────────────────────────
#  NOTIFICATION  —  fires ALL methods, runs in background thread
# ─────────────────────────────────────────────────────────────────────────────

def _notify(title, body, color="#e74c3c"):
    """
    Fire notification — win10toast confirmed working on this machine.
    Runs in a daemon thread so tracker loop is NEVER blocked.
    """
    def _fire():
        print(f"\n{'*'*55}")
        print(f"  ALERT: {title}")
        print(f"  {body}")
        print(f"{'*'*55}\n")

        # ── Primary: win10toast (confirmed working) ────────────────────────
        try:
            from win10toast import ToastNotifier
            tn = ToastNotifier()
            tn.show_toast(
                title,
                body,
                duration=10,
                threaded=True
            )
        except Exception as e:
            print(f"[notify] win10toast error: {e}")

        # ── Backup: tkinter popup window (also confirmed working) ──────────
        try:
            safe_title = title.replace('"',"'").replace('\n',' ')
            safe_body  = body.replace('"',"'").replace('\n',' ')
            code = (
                "import tkinter as tk\n"
                "r=tk.Tk()\n"
                "r.title('Study Tracker')\n"
                "r.configure(bg='#1a1a2e')\n"
                "r.attributes('-topmost',True)\n"
                "r.resizable(False,False)\n"
                "sw=r.winfo_screenwidth()\n"
                "sh=r.winfo_screenheight()\n"
                "r.geometry('460x230+'+str((sw-460)//2)+'+'+str((sh-230)//2))\n"
                f"tk.Label(r,text=\"{safe_title}\",font=('Segoe UI',13,'bold'),"
                f"bg='#1a1a2e',fg='{color}',wraplength=420,justify='center').pack(pady=(18,6))\n"
                f"tk.Label(r,text=\"{safe_body}\",font=('Segoe UI',10),"
                "bg='#1a1a2e',fg='#ffffff',wraplength=420,justify='center').pack(pady=(0,14))\n"
                f"tk.Button(r,text='OK - I Understand',command=r.destroy,"
                f"font=('Segoe UI',10,'bold'),bg='{color}',fg='white',"
                "relief='flat',cursor='hand2',padx=10,pady=8).pack(pady=10,padx=40,fill='x')\n"
                "r.after(25000,r.destroy)\n"
                "r.protocol('WM_DELETE_WINDOW',r.destroy)\n"
                "r.mainloop()\n"
            )
            subprocess.Popen(
                [sys.executable, "-c", code],
                creationflags=subprocess.CREATE_NO_WINDOW
                    if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            )
        except Exception as e:
            print(f"[notify] tkinter error: {e}")

    threading.Thread(target=_fire, daemon=True).start()

# ─────────────────────────────────────────────────────────────────────────────
#  HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _get_student():
    try:
        with open(SESSION_FILE) as f:
            return json.load(f).get("username", "default")
    except Exception:
        return "default"

def _get_parent_email(student_username):
    """
    Find the parent's notification email for a given student.
    Tries two lookup methods so it works regardless of how accounts were linked.
    """
    try:
        from database import get_student, get_parent, get_all_parents

        kid_name = "Student"

        # Method 1: student record has parent_username field
        s = get_student(student_username)
        if s:
            kid_name = s.get("full_name", student_username)
            pu = s.get("parent_username", "").strip()
            if pu:
                p = get_parent(pu)
                if p:
                    email = (p.get("notify_email","") or p.get("email","")).strip()
                    if email:
                        print(f"[tracker] Found parent via student.parent_username: {pu} → {email}")
                        return email, kid_name

        # Method 2: search all parents whose kid_username matches this student
        all_parents = get_all_parents()
        for p in all_parents:
            if p.get("kid_username","").strip() == student_username:
                email = (p.get("notify_email","") or p.get("email","")).strip()
                if email:
                    print(f"[tracker] Found parent via parent.kid_username match: {p['username']} → {email}")
                    return email, kid_name

        print(f"[tracker] ❌ No parent email found for student '{student_username}'")
        print(f"[tracker]    → Make sure parent account has 'kid_username' = '{student_username}'")
        print(f"[tracker]    → And parent has 'Notification Email' set in Settings")

    except Exception as e:
        print(f"[tracker] _get_parent_email error: {e}")
        import traceback; traceback.print_exc()

    return None, "Student"

# ─────────────────────────────────────────────────────────────────────────────
#  KEYWORDS
# ─────────────────────────────────────────────────────────────────────────────

SOCIAL_KEYWORDS = [
    "instagram","facebook","twitter","tiktok","snapchat","whatsapp","telegram",
    "discord","reddit","pinterest","linkedin","messenger","sharechat",
    "netflix","hotstar","disney+","prime video","zee5","mx player","jiocinema",
    "sonyliv","voot","spotify","gaana","wynk","jiosaavn",
    "steam","pubg","freefire","bgmi","valorant","minecraft","roblox",
]

STUDY_KEYWORDS = [
    "coursera","udemy","khan academy","edx","unacademy","byju","vedantu",
    "nptel","google classroom","moodle","visual studio code","vs code",
    "pycharm","jupyter","anaconda","terminal","command prompt","powershell",
    "microsoft word","excel","powerpoint","google docs","notion","obsidian",
    "anki","github","stackoverflow","leetcode","hackerrank","geeksforgeeks",
    "pdf","lecture","study","notes","assignment","homework","exam",
    "tutorial","programming","coding","full course","crash course","learn",
]

YOUTUBE_STUDY_KW = [
    "tutorial","lecture","course","explained","crash course","how to",
    "programming","coding","education","python","java","javascript","c++",
    "html","css","sql","data structures","algorithms","machine learning",
    "web development","mathematics","maths","physics","chemistry","biology",
    "engineering","computer science","gate","upsc","neet","jee",
    "interview","placement","revision","learn","beginners","masterclass",
]

# ─────────────────────────────────────────────────────────────────────────────
#  WINDOW DETECTION
# ─────────────────────────────────────────────────────────────────────────────

def get_active_window():
    if platform.system() == "Windows": return _win()
    if platform.system() == "Darwin":  return _mac()
    return _linux()

def _win():
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        n    = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if n > 0:
            b = ctypes.create_unicode_buffer(n+1)
            ctypes.windll.user32.GetWindowTextW(hwnd, b, n+1)
            t = b.value.strip()
            if t:
                pid = ctypes.c_ulong()
                ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                try:
                    import psutil
                    name = psutil.Process(pid.value).name().replace(".exe","")
                except Exception:
                    parts = t.split(" - ")
                    name  = parts[-1].strip() if len(parts)>1 else t[:40]
                return name, t
    except Exception:
        pass
    try:
        import pygetwindow as gw
        w = gw.getActiveWindow()
        if w and w.title:
            t = w.title.strip()
            p = t.split(" - ")
            return (p[-1].strip() if len(p)>1 else t[:40]), t
    except Exception:
        pass
    return "Unknown","Unknown"

def _mac():
    try:
        r = subprocess.run(['osascript','-e',
            'tell application "System Events" to get name of '
            '(first application process whose frontmost is true)'],
            capture_output=True, text=True, timeout=2)
        a = r.stdout.strip() or "Unknown"
        r2= subprocess.run(['osascript','-e',
            f'tell application "System Events" to get name of '
            f'front window of application process "{a}"'],
            capture_output=True, text=True, timeout=2)
        return a, r2.stdout.strip() or a
    except Exception:
        return "Unknown","Unknown"

def _linux():
    try:
        r = subprocess.run(['xdotool','getactivewindow','getwindowname'],
                           capture_output=True, text=True, timeout=2)
        if r.returncode==0 and r.stdout.strip():
            t = r.stdout.strip(); p = t.split(" - ")
            return (p[-1].strip() if len(p)>1 else t[:40]), t
    except Exception:
        pass
    return "Unknown","Unknown"

def categorise(app, title):
    text = (app+" "+title).lower(); tl = title.lower()
    if "youtube" in text:
        return "study" if any(k in tl for k in YOUTUBE_STUDY_KW) else "social_media"
    if any(k in text for k in SOCIAL_KEYWORDS): return "social_media"
    if any(k in text for k in STUDY_KEYWORDS):  return "study"
    return "other"

# ─────────────────────────────────────────────────────────────────────────────
#  TRACKER CLASS
# ─────────────────────────────────────────────────────────────────────────────

class ScreenTimeTracker:

    def __init__(self, student_username):
        self.student       = student_username
        self.running       = False
        self.cur_app       = None
        self.cur_title     = None
        self.cur_cat       = "other"
        self.session_start = time.time()
        self.last_force    = time.time()
        self.last_db_upd   = time.time()
        self.daily_secs    = {"study":0,"social_media":0,"other":0}
        self.total_saved   = 0
        self.started_at    = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        self.social_streak     = 0
        self.study_streak      = 0

        # Alert flags
        self.warned_10min      = False
        self.warn_time         = None
        self.emailed_15min     = False
        self.second_email_sent = False
        self.break_shown       = False
        self.last_weekly       = date.today()

    def _save(self, force=False):
        el = int(time.time()-self.session_start)
        if el < MIN_SAVE_SECONDS: return
        if self.cur_app and self.cur_title and self.cur_app!="Unknown":
            try:
                insert_app_session(self.cur_app,self.cur_title,
                                   self.cur_cat,el,self.student)
                self.daily_secs[self.cur_cat]=self.daily_secs.get(self.cur_cat,0)+el
                self.total_saved+=el
            except Exception as e:
                print(f"[tracker] DB save error: {e}")
        if force:
            self.session_start=time.time()

    def _email_parent(self, reason=""):
        email,kid = _get_parent_email(self.student)
        if email:
            try:
                send_social_media_alert(email,kid)
                print(f"[tracker] EMAIL SENT to {email}  [{reason}]")
                return True, kid, email
            except Exception as e:
                print(f"[tracker] Email error: {e}")
        else:
            print("[tracker] No parent email configured — skipping email")
        return False, "Student", ""

    def _check_alerts(self, cat):
        now = time.time()

        # ── SOCIAL MEDIA ──────────────────────────────────────────────────────
        if cat == "social_media":
            self.social_streak += CHECK_INTERVAL
            self.study_streak   = 0

            # 10 MINUTES → warning notification
            if not self.warned_10min and self.social_streak >= SOCIAL_WARN_SECS:
                mins = int(self.social_streak // 60)
                print(f"\n[ALERT] 10-min social warning! streak={mins}m\n")
                _notify(
                    "⚠️ Social Media Warning!",
                    f"You have been watching social media for {mins} minutes! "
                    "Please switch back to studying now.",
                    color="#e74c3c"
                )
                self.warned_10min  = True
                self.warn_time     = now
                self.social_streak = 0

            # 15 MINUTES → auto email to parent
            # Check: 5 more minutes after 10-min warning streak reset
            if (self.warned_10min
                    and not self.emailed_15min
                    and self.social_streak >= (AUTO_EMAIL_SECS - SOCIAL_WARN_SECS)):
                print(f"\n[ALERT] 15-min threshold — sending auto email to parent\n")
                ok, kid, email = self._email_parent("15-min auto")
                _notify(
                    "📧 Parent Has Been Notified!",
                    f"You used social media for 15 minutes. "
                    f"An alert email was sent to your parent automatically.",
                    color="#f39c12"
                )
                self.emailed_15min = True

            # BACK ON SOCIAL within 3 min of dismissing warning → second email
            if (self.warned_10min
                    and not self.second_email_sent
                    and self.warn_time is not None
                    and (now - self.warn_time) <= COOLDOWN_WINDOW_SECS
                    and self.social_streak >= CHECK_INTERVAL * 3):
                print(f"\n[ALERT] Repeat social offence — sending second email\n")
                ok, kid, email = self._email_parent("repeat within 3 min")
                _notify(
                    "🔒 Parent Notified Again!",
                    "You returned to social media after the warning. "
                    "A second alert has been sent to your parent.",
                    color="#e67e22"
                )
                self.second_email_sent = True

            # Log progress every 30s
            if int(self.social_streak) % 30 == 3 and self.social_streak > 0:
                left = max(0, SOCIAL_WARN_SECS - self.social_streak)
                if not self.warned_10min:
                    print(f"[tracker] Social: {int(self.social_streak)//60}m "
                          f"{int(self.social_streak)%60:02d}s | "
                          f"warning in {int(left)//60}m {int(left)%60:02d}s")
                else:
                    left2 = max(0, AUTO_EMAIL_SECS - SOCIAL_WARN_SECS - self.social_streak)
                    print(f"[tracker] Social (post-warning): {int(self.social_streak)//60}m | "
                          f"auto-email in {int(left2)//60}m {int(left2)%60:02d}s")

        # ── LEFT SOCIAL ───────────────────────────────────────────────────────
        else:
            if self.social_streak > 0:
                print(f"[tracker] Left social after "
                      f"{int(self.social_streak)//60}m {int(self.social_streak)%60:02d}s")
            self.social_streak = 0

            # Reset flags after 3+ min off social
            if (self.warn_time is not None
                    and (now - self.warn_time) >= COOLDOWN_WINDOW_SECS):
                self.warned_10min      = False
                self.warn_time         = None
                self.emailed_15min     = False
                self.second_email_sent = False
                print("[tracker] Alert flags reset — 3 min off social")

        # ── STUDY BREAK ───────────────────────────────────────────────────────
        if cat == "study":
            self.study_streak  += CHECK_INTERVAL
            self.social_streak  = 0
            if not self.break_shown and self.study_streak >= STUDY_BREAK_SECS:
                h = int(self.study_streak // 3600)
                _notify(
                    "🎉 Great Work! Take a Break!",
                    f"You have been studying for {h} hour(s)! "
                    "Rest your eyes, stretch, and drink some water.",
                    color="#2ecc71"
                )
                self.break_shown  = True
                self.study_streak = 0
                print(f"[tracker] Study break notification fired ({h}h)")
        else:
            if cat != "social_media":
                self.study_streak = 0
                self.break_shown  = False

    def _weekly_email(self):
        today = date.today()
        if today == self.last_weekly: return
        self.last_weekly = today
        if today.weekday() == 0:
            email, kid = _get_parent_email(self.student)
            if email:
                try:
                    stats = build_weekly_stats(self.student)
                    if stats:
                        send_weekly_report(email, stats, kid)
                        print(f"[tracker] Weekly report sent to {email}")
                except Exception as e:
                    print(f"[tracker] Weekly email error: {e}")

    def run(self):
        self.running = True
        print(f"\n{'='*60}")
        print(f"  TRACKER STARTED  —  Student: {self.student}")
        print(f"  10 min social  → popup window + balloon notification")
        print(f"  15 min social  → auto email to parent")
        print(f"  Back on social within 3 min → second parent email")
        print(f"  60 min study   → break notification")
        print(f"  Tracker stays live until you click Stop Tracker")
        print(f"{'='*60}\n")

        EM = {"social_media":"📱","study":"📚","other":"⬜"}

        while self.running:
            try:
                app, title = get_active_window()
                cat        = categorise(app, title)
                ns         = datetime.now().strftime("%H:%M:%S")

                changed = (app != self.cur_app or title != self.cur_title)

                if changed:
                    self._save()
                    self.session_start = time.time()
                    self.last_force    = time.time()
                    if cat != self.cur_cat:
                        print(f"[{ns}] {EM.get(cat,'⬜')} [{cat}]  {title[:70]}")
                    else:
                        print(f"[{ns}]   ↻ {title[:68]}")
                    self.cur_app   = app
                    self.cur_title = title
                    self.cur_cat   = cat

                elif time.time()-self.last_force >= FORCE_SAVE_EVERY:
                    self._save(force=True)
                    self.last_force = time.time()

                self._check_alerts(cat)
                self._weekly_email()

                write_tracker_status(
                    self.cur_title or self.cur_app or "Unknown",
                    self.cur_cat,
                    int(time.time()-self.session_start),
                    self.daily_secs,
                    self.started_at,
                    self.student,
                )

                if time.time()-self.last_db_upd >= DB_UPDATE_EVERY:
                    try:
                        update_daily_summary(student_username=self.student)
                        print(f"[{ns}] DB updated")
                    except Exception as e:
                        print(f"[{ns}] DB update skipped: {e}")
                    self.last_db_upd = time.time()

            except Exception as e:
                print(f"[tracker] ERROR: {e}")
                import traceback; traceback.print_exc()

            time.sleep(CHECK_INTERVAL)

        self._save()
        try: update_daily_summary(student_username=self.student)
        except Exception: pass
        clear_tracker_status()
        sm = self.daily_secs.get('social_media',0)//60
        st = self.daily_secs.get('study',0)//60
        print(f"\nTracker stopped. Study:{st}m  Social:{sm}m\n")


def main():
    student = _get_student()
    print(f"Tracker starting for student: {student}")
    app, title = get_active_window()
    print(f"Window detection: {'OK' if app!='Unknown' else 'WARNING'} — {title[:60]}\n")

    tracker = ScreenTimeTracker(student)

    def _stop(sig, frame):
        print("\nStopping tracker...")
        tracker.running = False

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT,  _stop)
    tracker.run()


if __name__ == "__main__":
    main()