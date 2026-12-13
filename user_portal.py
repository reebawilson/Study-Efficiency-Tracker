"""
user_portal.py  ---  Student Dashboard  (complete rewrite)
"""

import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import os, sys, subprocess, json, time
from datetime import date, timedelta, datetime
from database import (
    get_today_app_breakdown, get_recent_sessions,
    save_manual_entry, read_tracker_status, get_student,
    update_student_profile, change_student_password,
    get_today_totals, get_all_summaries_computed, get_daily_summary,
)

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
PID_FILE     = os.path.join(BASE_DIR, "tracker.pid")
SESSION_FILE = os.path.join(BASE_DIR, "active_session.json")
MODAL_FILE   = os.path.join(BASE_DIR, "modal_state.json")

# =============================================================================
#  TRACKER  PROCESS  MANAGEMENT
# =============================================================================

def is_tracker_running():
    if not os.path.exists(PID_FILE):
        return False
    try:
        pid = int(open(PID_FILE).read().strip())
    except Exception:
        return False
    try:
        import psutil
        p = psutil.Process(pid)
        return p.is_running() and p.status() != psutil.STATUS_ZOMBIE
    except Exception:
        pass
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False

def start_tracker():
    username = st.session_state.get("student_user", {}).get("username", "default")
    try:
        with open(SESSION_FILE, "w") as f:
            json.dump({"username": username}, f)
    except Exception:
        pass

    _modal_reset()
    st.session_state["_tracker_start_ts"] = time.time()

    path = os.path.join(BASE_DIR, "tracker.py")
    try:
        if sys.platform == "win32":
            proc = subprocess.Popen(
                [sys.executable, path],
                creationflags=subprocess.CREATE_NEW_CONSOLE,
                cwd=BASE_DIR,
            )
        else:
            proc = subprocess.Popen(
                [sys.executable, path],
                cwd=BASE_DIR,
            )
        with open(PID_FILE, "w") as f:
            f.write(str(proc.pid))
    except Exception as e:
        st.error(f"Could not start tracker: {e}")

def stop_tracker():
    if not os.path.exists(PID_FILE):
        return
    try:
        pid = int(open(PID_FILE).read().strip())
        import signal as _sig
        os.kill(pid, _sig.SIGTERM)
    except Exception:
        pass
    try:
        os.remove(PID_FILE)
    except Exception:
        pass
    _modal_reset()

# =============================================================================
#  MODAL  SYSTEM
# =============================================================================

def _modal_reset():
    st.session_state.pop("_modal_data", None)
    try:
        with open(MODAL_FILE, "w") as f:
            json.dump({"type": "none"}, f)
    except Exception:
        pass

def _modal_poll():
    try:
        with open(MODAL_FILE) as f:
            data = json.load(f)
        mtype = data.get("type", "none")
        if mtype in ("social_warning", "cooldown", "study_break"):
            st.session_state["_modal_data"] = data
    except Exception:
        pass

_MODAL_CSS = """
<style>
.mo-overlay{
    position:fixed;top:0;left:0;width:100vw;height:100vh;
    background:rgba(0,0,0,0.82);z-index:2147483647;
    display:flex;align-items:center;justify-content:center;
}
.mo-box{
    background:#161b22;border-radius:16px;
    padding:38px 44px 30px;max-width:490px;width:91%;
    text-align:center;box-shadow:0 8px 48px rgba(0,0,0,.75);
    border-top:5px solid var(--mc);
}
.mo-icon {font-size:2.8rem;margin-bottom:8px;}
.mo-title{font-size:1.4rem;font-weight:800;margin-bottom:10px;}
.mo-body{font-size:.95rem;color:#8b949e;line-height:1.8;margin-bottom:20px;}
.mo-timer{font-size:1.45rem;font-weight:800;color:var(--mc);margin:10px 0 16px;}
</style>
"""

def _show_modal():
    data  = st.session_state.get("_modal_data")
    if not data:
        return False

    mtype = data.get("type", "none")
    if mtype not in ("social_warning", "cooldown", "study_break"):
        st.session_state.pop("_modal_data", None)
        return False

    st.markdown(_MODAL_CSS, unsafe_allow_html=True)

    # ── Social Media Warning ──────────────────────────────────────────────────
    if mtype == "social_warning":
        mins = int(data.get("minutes", 10))
        st.markdown(f"""
        <div class="mo-overlay">
          <div class="mo-box" style="--mc:#e74c3c">
            <div class="mo-icon">⚠️</div>
            <div class="mo-title" style="color:#e74c3c">Social Media Warning</div>
            <div class="mo-body">
              You are using social media for
              <strong style="color:#fff">{mins} minutes</strong>.<br><br>
              Please switch back to studying!<br>
              Your focus and future depend on it. 📚
            </div>
          </div>
        </div>""", unsafe_allow_html=True)

        _, c, _ = st.columns([1, 2, 1])
        with c:
            if st.button("✅  I Understand", use_container_width=True,
                         type="primary", key="mo_warn"):
                try:
                    with open(MODAL_FILE, "w") as f:
                        json.dump({"type": "warning_dismissed",
                                   "dismissed_at": time.time()}, f)
                except Exception:
                    pass
                st.session_state.pop("_modal_data", None)
                st.rerun()
        return True

    # ── Cooldown ──────────────────────────────────────────────────────────────
    if mtype == "cooldown":
        until     = float(data.get("cooldown_until", time.time() + 300))
        remaining = max(0.0, until - time.time())
        m_r, s_r  = divmod(int(remaining), 60)
        done      = remaining <= 0
        timer_html = "" if done else (
            f'<div class="mo-timer">⏳ {m_r}m {s_r:02d}s</div>')

        st.markdown(f"""
        <div class="mo-overlay">
          <div class="mo-box" style="--mc:#f39c12">
            <div class="mo-icon">🔒</div>
            <div class="mo-title" style="color:#f39c12">Cooldown Period Active</div>
            <div class="mo-body">
              You returned to social media right after a warning.<br>
              <strong style="color:#fff">A message has been sent to your parent.</strong><br>
              Please step away from the screen.
            </div>
            {timer_html}
          </div>
        </div>""", unsafe_allow_html=True)

        _, c, _ = st.columns([1, 2, 1])
        with c:
            if done:
                if st.button("✅  Close", use_container_width=True,
                             type="primary", key="mo_cd_close"):
                    _modal_reset()
                    st.rerun()
            else:
                st.button("🔒  Locked — Please Wait",
                          use_container_width=True, disabled=True,
                          key="mo_cd_wait")
                time.sleep(1)
                st.rerun()
        return True

    # ── Study Break ───────────────────────────────────────────────────────────
    if mtype == "study_break":
        hrs  = float(data.get("hours", 1.0))
        htxt = f"{int(hrs)} hour{'s' if int(hrs) != 1 else ''}"
        st.markdown(f"""
        <div class="mo-overlay">
          <div class="mo-box" style="--mc:#2ecc71">
            <div class="mo-icon">🎉</div>
            <div class="mo-title" style="color:#2ecc71">You Are Doing a Great Job!</div>
            <div class="mo-body">
              You have been studying for
              <strong style="color:#fff">{htxt}</strong> straight!<br><br>
              But you need to take a small break now. 😊<br>
              Rest your eyes, stretch, and drink some water.
            </div>
          </div>
        </div>""", unsafe_allow_html=True)

        _, c, _ = st.columns([1, 2, 1])
        with c:
            if st.button("✅  OK, I'll Take a Break", use_container_width=True,
                         type="primary", key="mo_break"):
                _modal_reset()
                st.rerun()
        return True

    st.session_state.pop("_modal_data", None)
    return False

# =============================================================================
#  CHART  HELPERS
# =============================================================================

def _fmt(m):
    m = m or 0
    h = int(m) // 60
    mins = int(m) % 60
    return f"{h}h {mins}m" if h else f"{mins}m"

def _eff_color(s):
    return "green" if s >= 70 else ("orange" if s >= 40 else "red")

def _cat_pill(cat):
    st_map = {"social_media": "pill-social", "study": "pill-study", "other": "pill-other"}
    lb     = {"social_media": "📱 Social",   "study": "📚 Study",   "other": "⬜ Other"}
    return f'<span class="{st_map.get(cat,"pill-other")}">{lb.get(cat,"Other")}</span>'

def _make_donut(sm, st_m, oth):
    fig, ax = plt.subplots(figsize=(3.5, 3.5))
    vals = [max(sm, 0.01), max(st_m, 0.01), max(oth, 0.01)]
    clrs = ["#e74c3c", "#2ecc71", "#95a5a6"]
    ax.pie(vals, colors=clrs, startangle=90,
           wedgeprops={"width": 0.5, "edgecolor": "white"})
    total = sm + st_m + oth
    pct = f"{st_m/total*100:.0f}%" if total > 0 else "0%"
    ax.text(0, 0, pct, ha="center", va="center",
            fontsize=16, fontweight="bold", color="#2ecc71")
    handles = [mpatches.Patch(color=c) for c in clrs]
    ax.legend(handles, ["Social", "Study", "Other"],
              loc="lower center", ncol=3, fontsize=8, frameon=False)
    ax.set_title("Time Distribution", fontweight="bold", pad=14)
    plt.tight_layout()
    return fig

def _make_trend(df):
    fig, ax = plt.subplots(figsize=(10, 3.2))
    ax.fill_between(df["date"], df["total_study_minutes"], alpha=0.3, color="#2ecc71")
    ax.fill_between(df["date"], df["total_social_media_minutes"], alpha=0.3, color="#e74c3c")
    ax.plot(df["date"], df["total_study_minutes"], color="#2ecc71", lw=2, label="Study")
    ax.plot(df["date"], df["total_social_media_minutes"], color="#e74c3c", lw=2, label="Social")
    ax.set_ylabel("Minutes")
    ax.legend()
    ax.set_title("Daily Study vs Social Media")
    plt.xticks(rotation=30, fontsize=7)
    plt.tight_layout()
    return fig

def _make_eff_bars(df):
    fig, ax = plt.subplots(figsize=(10, 3))
    clrs = ["#2ecc71" if v >= 70 else "#f39c12" if v >= 40 else "#e74c3c"
            for v in df["efficiency_score"]]
    ax.bar(df["date"], df["efficiency_score"], color=clrs, edgecolor="white")
    ax.axhline(70, color="green", linestyle="--", lw=0.8, alpha=0.6)
    ax.axhline(40, color="red",   linestyle="--", lw=0.8, alpha=0.6)
    ax.set_ylim(0, 105)
    ax.set_ylabel("Score")
    ax.set_title("Efficiency Score per Day")
    plt.xticks(rotation=30, fontsize=7)
    plt.tight_layout()
    return fig

# =============================================================================
#  RECENT ACTIVITY  —  AGGREGATED VIEW
# =============================================================================

def _build_recent_activity(sessions):
    """
    Aggregate raw tracker rows (many short entries per window) into
    a de-duplicated list showing TOTAL time per unique window.
    Returns a list of dicts sorted by most-recently-seen first.
    """
    # OrderedDict to preserve first-seen order while accumulating totals
    agg = {}
    order = []

    for s in sessions:
        key = (s.get("app_name", ""), s.get("window_title", ""))
        if key not in agg:
            agg[key] = {
                "Time":     s.get("timestamp", "")[-8:],   # last-seen time
                "App":      str(s.get("app_name", ""))[:30],
                "Window":   str(s.get("window_title", ""))[:55],
                "Category": s.get("category", ""),
                "total_secs": 0,
            }
            order.append(key)
        else:
            # Update the "Time" to the most recent occurrence
            agg[key]["Time"] = s.get("timestamp", "")[-8:]

        agg[key]["total_secs"] += s.get("duration_seconds", 0) or 0

    rows = []
    for key in order[:20]:       # show top 20 unique windows
        entry = agg[key]
        total = entry["total_secs"]
        if total < 60:
            dur_str = f"{total}s"
        else:
            dur_str = _fmt(total / 60)
        rows.append({
            "Last Seen": entry["Time"],
            "App":       entry["App"],
            "Window":    entry["Window"],
            "Category":  entry["Category"],
            "Total Time": dur_str,
        })
    return rows

# =============================================================================
#  MAIN  RENDER
# =============================================================================

def render(load_template, load_js):
    student  = st.session_state.get("student_user", {})
    username = student.get("username", "default")

    # ── One-time setup per login session ──────────────────────────────────────
    if st.session_state.get("_portal_user") != username:
        st.session_state["_portal_user"]      = username
        st.session_state["_tracker_start_ts"] = 0

    running = is_tracker_running()

    # ── Sidebar ───────────────────────────────────────────────────────────────
    with st.sidebar:
        display_name = student.get("full_name") or username
        st.markdown(f"### Hi, {display_name}!")
        st.markdown(f"Tracker: {'🟢 Running' if running else '🔴 Stopped'}")

        if not running:
            if st.button("▶ Start Tracker", use_container_width=True,
                         type="primary", key="btn_start"):
                start_tracker()
                st.rerun()
        else:
            if st.button("⏹ Stop Tracker", use_container_width=True,
                         key="btn_stop"):
                stop_tracker()
                st.rerun()

        page = st.radio("Navigate", [
            "🏠 Live Dashboard", "📈 Analytics",
            "📝 Daily Log",      "⚙️ Settings",
        ], label_visibility="collapsed")

        st.markdown("---")
        if st.button("Logout", use_container_width=True, key="btn_logout"):
            stop_tracker()
            st.session_state.clear()
            st.rerun()

    # ── Re-read running status after sidebar ──────────────────────────────────
    running = is_tracker_running()
    status  = read_tracker_status()

    # =========================================================================
    #  PAGE: LIVE DASHBOARD
    # =========================================================================

    if page == "🏠 Live Dashboard":
        st.markdown("# 🏠 Live Dashboard")
        load_js()
        auto = st.checkbox("Auto-refresh (5s)", value=running)

        if running and status.get("running"):
            ss = int(status.get("session_secs", 0))
            try:
                st.markdown(load_template(
                    "live_bar",
                    cur_app=str(status.get("current_app", "Unknown"))[:80],
                    pill=_cat_pill(status.get("category", "other")),
                    mins=ss // 60, secs=ss % 60,
                    upd=status.get("last_updated", ""),
                ), unsafe_allow_html=True)
            except Exception:
                st.info(f"🟢 Tracking: {status.get('current_app','Unknown')[:60]}")
        else:
            st.warning("Tracker not running. Click **▶ Start Tracker** in the sidebar.")

        sm, st_m, oth, eff = get_today_totals(username)
        ratio = round(st_m / sm, 1) if sm > 0 else ("INF" if st_m > 0 else "N/A")
        rc = ("green" if isinstance(ratio, str) or ratio >= 2
              else "orange" if ratio >= 0.5 else "red")

        st.markdown("---")
        st.markdown("#### 📋 Today's Summary")
        c1, c2, c3, c4 = st.columns(4)
        try:
            for col, val, label, sub, color in [
                (c1, f"{eff:.0f}",  "Efficiency",   "out of 100",  _eff_color(eff)),
                (c2, _fmt(st_m),    "Study Time",   "productive",  "green"),
                (c3, _fmt(sm),      "Social Media", "distracting", "red"),
                (c4, str(ratio),    "Study:Social", "target >= 2x", rc),
            ]:
                col.markdown(
                    load_template("metric_card", label=label,
                                  value=val, color=color, sub=sub),
                    unsafe_allow_html=True)
        except Exception:
            c1.metric("Efficiency",   f"{eff:.0f}/100")
            c2.metric("Study Time",   _fmt(st_m))
            c3.metric("Social Media", _fmt(sm))
            c4.metric("Study:Social", str(ratio))

        st.markdown("---")
        st.markdown("#### 📊 Visuals")
        breakdown = get_today_app_breakdown(username)
        ch1, ch2  = st.columns(2)

        with ch1:
            try:
                fig = _make_donut(sm, st_m, oth)
                st.pyplot(fig, use_container_width=True)
                plt.close()
            except Exception as e:
                st.caption(f"Chart error: {e}")

        with ch2:
            if breakdown:
                df_b = pd.DataFrame(breakdown)
                df_b.columns = [c.lower().replace(" ", "_") for c in df_b.columns]
                try:
                    fig2, ax2 = plt.subplots(figsize=(5, max(3, len(df_b)*0.5)))
                    colors_b = ["#2ecc71" if r.get("category") == "study"
                                else "#e74c3c" if r.get("category") == "social_media"
                                else "#95a5a6"
                                for _, r in df_b.iterrows()]
                    apps_col = next((c for c in df_b.columns if "app" in c), df_b.columns[0])
                    mins_col = next((c for c in df_b.columns
                                     if "min" in c or "sec" in c or "dur" in c), df_b.columns[-1])
                    mins_vals = df_b[mins_col] / 60 if df_b[mins_col].max() > 200 \
                        else df_b[mins_col]
                    ax2.barh(df_b[apps_col], mins_vals, color=colors_b)
                    ax2.set_title("Top Apps Today")
                    ax2.set_xlabel("Minutes")
                    for i, v in enumerate(mins_vals):
                        ax2.text(v + 0.1, i, f"{v:.0f}m", va="center", fontsize=8)
                    plt.tight_layout()
                    st.pyplot(fig2, use_container_width=True)
                    plt.close()
                except Exception as e:
                    st.caption(f"Chart error: {e}")
            else:
                st.caption("No app data yet today.")

        # Insights
        all_s = get_all_summaries_computed(username)
        if len(all_s) >= 1:
            df_ins  = pd.DataFrame(all_s)
            avg_eff = df_ins["efficiency_score"].mean()
            avg_st  = df_ins["total_study_minutes"].mean()
            st.markdown("---")
            st.markdown("#### 💡 Insights")
            i1, i2, i3 = st.columns(3)
            i1.metric("Avg Efficiency", f"{avg_eff:.0f}/100")
            i2.metric("Avg Study/Day",  _fmt(avg_st))
            i3.metric("Days Tracked",   str(len(df_ins)))

        # ── Recent Activity — aggregated ─────────────────────────────────────
        st.markdown("---")
        st.markdown("#### 🕐 Recent Activity")

        raw_sessions = get_recent_sessions(student_username=username, limit=300)
        if raw_sessions:
            rows = _build_recent_activity(raw_sessions)
            if rows:
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            else:
                st.caption("No activity recorded yet.")
        else:
            if running:
                st.caption("⏳ Tracker just started — activity appears here in ~15 seconds.")
            else:
                st.caption("No activity recorded yet. Start the tracker to begin.")

        if auto and running:
            time.sleep(5)
            st.rerun()

    # =========================================================================
    #  PAGE: ANALYTICS
    # =========================================================================

    elif page == "📈 Analytics":
        st.markdown("# 📈 Analytics & Trends")
        all_s = get_all_summaries_computed(username)
        if not all_s:
            st.warning("No data yet. Start the tracker and let it run for a few minutes.")
            return

        df = pd.DataFrame(all_s)
        c1, c2 = st.columns(2)
        with c1:
            days_back = st.selectbox("Show last:", [7, 14, 30, "All time"], index=0)
        with c2:
            st.metric("Days Tracked", len(df))

        if days_back != "All time":
            cutoff = (date.today() - timedelta(days=int(days_back))).strftime("%Y-%m-%d")
            df = df[df["date"] >= cutoff]

        if df.empty:
            st.warning("No data in selected range.")
            return

        st.markdown("---")
        st.markdown("#### 📉 Daily Trend")
        fig = _make_trend(df)
        st.pyplot(fig, use_container_width=True)
        plt.close()

        st.markdown("#### ⚡ Efficiency Score")
        fig = _make_eff_bars(df)
        st.pyplot(fig, use_container_width=True)
        plt.close()

        st.markdown("#### 📋 Raw Data")
        disp = df[["date", "total_study_minutes",
                   "total_social_media_minutes", "efficiency_score"]].copy()
        disp.columns = ["Date", "Study(m)", "Social(m)", "Efficiency"]
        disp["Study(m)"]  = disp["Study(m)"].round(1)
        disp["Social(m)"] = disp["Social(m)"].round(1)
        st.dataframe(disp.sort_values("Date", ascending=False),
                     use_container_width=True, hide_index=True)

    # =========================================================================
    #  PAGE: DAILY LOG
    # =========================================================================

    elif page == "📝 Daily Log":
        st.markdown("# 📝 Daily Reflection")
        sel_date = st.date_input("Date", value=date.today(), max_value=date.today())
        date_str = sel_date.strftime("%Y-%m-%d")
        existing = get_daily_summary(date_str, username)

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("### Self-Assessment")
            focus = st.slider("Focus (1-10)", 1, 10,
                              value=int(existing.get("focus_score") or 5))
            mood  = st.slider("Mood (1-10)",  1, 10,
                              value=int(existing.get("mood_score") or 5))
            tasks = st.number_input("Tasks Completed", 0, 50,
                                    value=int(existing.get("tasks_completed") or 0))
        with c2:
            st.markdown("### Notes")
            notes = st.text_area("", value=existing.get("notes", ""),
                                 height=160,
                                 placeholder="What did you study today?")
            day = get_daily_summary(date_str, username)
            st.metric("Tracker Score", f"{day.get('efficiency_score', 0):.0f}/100")

        if st.button("Save", type="primary", use_container_width=True):
            save_manual_entry(date_str, focus, mood, tasks, notes, username)
            st.success(f"Saved for {date_str}!")

    # =========================================================================
    #  PAGE: SETTINGS
    # =========================================================================

    elif page == "⚙️ Settings":
        st.markdown("# Settings & Export")
        tab1, tab2, tab3 = st.tabs(["👤 Profile", "🔑 Password", "📄 Export PDF"])

        with tab1:
            st.markdown("### Update Profile")
            s = get_student(username) or {}
            new_name  = st.text_input("Full Name", value=s.get("full_name", ""))
            new_email = st.text_input("Email",     value=s.get("email", ""))
            if st.button("Save Profile", use_container_width=True):
                update_student_profile(username, new_name, new_email)
                st.success("Profile updated!")

        with tab2:
            st.markdown("### Change Password")
            p1 = st.text_input("New Password",     type="password")
            p2 = st.text_input("Confirm Password", type="password")
            if st.button("Update Password", use_container_width=True):
                if p1 and p1 == p2:
                    change_student_password(username, p1)
                    st.success("Password changed!")
                elif p1 != p2:
                    st.error("Passwords do not match.")

        with tab3:
            st.markdown("### Download PDF Report")
            all_s = get_all_summaries_computed(username)
            if not all_s:
                st.info("No tracking data found yet. Run the tracker for a few minutes first.")
            else:
                df_exp = pd.DataFrame(all_s)
                st.success(f"✅ {len(df_exp)} day(s) of data ready to export.")

                try:
                    from fpdf import FPDF

                    class R(FPDF):
                        def header(self):
                            self.set_font("Helvetica", "B", 14)
                            self.set_fill_color(26, 26, 46)
                            self.set_text_color(255, 255, 255)
                            self.cell(0, 11,
                                f"  Study Efficiency Report - {username}",
                                ln=True, fill=True)
                            self.set_font("Helvetica", "", 8)
                            self.set_text_color(120, 120, 120)
                            self.cell(0, 6,
                                f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
                                f"  |  Days: {len(df_exp)}", ln=True)
                            self.ln(2)

                        def footer(self):
                            self.set_y(-11)
                            self.set_font("Helvetica", "I", 8)
                            self.set_text_color(160, 160, 160)
                            self.cell(0, 10,
                                f"Study Tracker  |  Page {self.page_no()}",
                                align="C")

                    pdf = R(orientation="L", unit="mm", format="A4")
                    pdf.set_auto_page_break(auto=True, margin=14)
                    pdf.add_page()

                    avg_eff = df_exp["efficiency_score"].mean()
                    avg_st  = df_exp["total_study_minutes"].mean()
                    best    = df_exp.loc[df_exp["efficiency_score"].idxmax()]

                    pdf.set_font("Helvetica", "B", 10)
                    pdf.set_fill_color(232, 244, 253)
                    pdf.cell(0, 7, "  Summary", ln=True, fill=True)
                    pdf.ln(1)
                    pdf.set_font("Helvetica", "", 9)
                    pdf.cell(90, 6, f"  Avg Efficiency: {avg_eff:.1f}/100")
                    pdf.cell(0,  6, f"Avg Study/Day: {int(avg_st)}m", ln=True)
                    pdf.cell(0,  6,
                        f"  Best Day: {best['date']} "
                        f"(Score {best['efficiency_score']:.0f})", ln=True)
                    pdf.ln(3)

                    cols = ["Date", "Study(m)", "Social(m)", "Other(m)", "Efficiency"]
                    cw   = [30, 25, 25, 22, 25]
                    pw   = pdf.w - pdf.l_margin - pdf.r_margin

                    pdf.set_font("Helvetica", "B", 8)
                    pdf.set_fill_color(52, 152, 219)
                    pdf.set_text_color(255, 255, 255)
                    for h, w in zip(cols, cw):
                        pdf.cell(w, 7, f" {h}", fill=True)
                    pdf.ln()
                    pdf.set_text_color(0, 0, 0)
                    pdf.set_font("Helvetica", "", 8)

                    for _, row in df_exp.sort_values("date", ascending=False).iterrows():
                        eff = float(row.get("efficiency_score", 0) or 0)
                        if eff >= 70:   pdf.set_fill_color(213, 245, 227)
                        elif eff >= 40: pdf.set_fill_color(254, 249, 231)
                        else:           pdf.set_fill_color(253, 236, 234)

                        vals = [
                            str(row.get("date", "")),
                            f"{float(row.get('total_study_minutes', 0) or 0):.1f}",
                            f"{float(row.get('total_social_media_minutes', 0) or 0):.1f}",
                            f"{float(row.get('total_other_minutes', 0) or 0):.1f}",
                            f"{eff:.1f}",
                        ]
                        for v, w in zip(vals, cw):
                            pdf.cell(w, 6, f" {v}", fill=True)
                        pdf.ln()
                        pdf.set_draw_color(220, 220, 220)
                        pdf.line(pdf.l_margin, pdf.get_y(),
                                 pdf.l_margin + pw, pdf.get_y())

                    st.download_button(
                        "⬇️ Download PDF Report",
                        bytes(pdf.output()),
                        file_name=f"study_report_{username}_{date.today()}.pdf",
                        mime="application/pdf")

                except ImportError:
                    st.warning("fpdf2 not installed. Run:  pip install fpdf2")
                    st.download_button(
                        "⬇️ Download CSV",
                        df_exp.to_csv(index=False),
                        file_name=f"study_report_{username}_{date.today()}.csv",
                        mime="text/csv")
                except Exception as e:
                    st.error(f"PDF error: {e}")
                    st.download_button(
                        "⬇️ Download CSV",
                        df_exp.to_csv(index=False),
                        file_name=f"study_report_{username}_{date.today()}.csv",
                        mime="text/csv")