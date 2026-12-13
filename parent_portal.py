"""
pages/parent_portal.py  -  Parent Dashboard
"""

import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
from datetime import date, timedelta, datetime
from database import (
    get_parent, update_parent_profile, change_parent_password,
    get_daily_summary, get_all_summaries, get_today_app_breakdown,
    get_recent_sessions, update_daily_summary, read_tracker_status,
)
from notify import send_weekly_report, build_weekly_stats, send_social_media_alert

# ── Safe wrappers so old DB (without email_config table) never crash ──────────

def _get_cfg():
    try:
        from database import get_email_config
        return get_email_config()
    except Exception:
        pass
    try:
        import sqlite3, os
        db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "study_tracker.db")
        c  = sqlite3.connect(db, timeout=30)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("""CREATE TABLE IF NOT EXISTS email_config (
            id INTEGER PRIMARY KEY, gmail_sender TEXT DEFAULT '',
            gmail_app_password TEXT DEFAULT '', updated_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        c.execute("INSERT OR IGNORE INTO email_config(id,gmail_sender,gmail_app_password) VALUES(1,'','')")
        c.commit()
        row = c.execute("SELECT gmail_sender,gmail_app_password FROM email_config WHERE id=1").fetchone()
        c.close()
        return {"gmail_sender": row[0] if row else "", "gmail_app_password": row[1] if row else ""}
    except Exception as e:
        return {"gmail_sender": "", "gmail_app_password": ""}

def _save_cfg(sender, password):
    try:
        from database import save_email_config
        save_email_config(sender.strip(), password.strip())
        return True
    except Exception:
        pass
    try:
        import sqlite3, os
        db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "study_tracker.db")
        c  = sqlite3.connect(db, timeout=30)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("""CREATE TABLE IF NOT EXISTS email_config (
            id INTEGER PRIMARY KEY, gmail_sender TEXT DEFAULT '',
            gmail_app_password TEXT DEFAULT '', updated_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        c.execute("INSERT OR REPLACE INTO email_config(id,gmail_sender,gmail_app_password,updated_at) VALUES(1,?,?,?)",
                  (sender.strip(), password.strip(), datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        c.commit(); c.close()
        return True
    except Exception as e:
        return False

# ── Helpers ───────────────────────────────────────────────────────────────────

def fmt(m):
    m = m or 0; h = int(m)//60; mins = int(m)%60
    return f"{h}h {mins}m" if h else f"{mins}m"

def eff_color(s):
    return "green" if s >= 70 else "orange" if s >= 40 else "red"

def make_trend(df):
    fig, ax = plt.subplots(figsize=(10, 3))
    ax.fill_between(df["date"], df["total_study_minutes"],       alpha=0.35, color="#2ecc71")
    ax.fill_between(df["date"], df["total_social_media_minutes"],alpha=0.35, color="#e74c3c")
    ax.plot(df["date"], df["total_study_minutes"],       color="#2ecc71", lw=2, label="Study")
    ax.plot(df["date"], df["total_social_media_minutes"],color="#e74c3c", lw=2, label="Social")
    ax.set_ylabel("Minutes"); ax.legend(); ax.set_title("Study vs Social Media")
    plt.xticks(rotation=30, fontsize=7); plt.tight_layout(); return fig

def make_eff_bars(df):
    fig, ax = plt.subplots(figsize=(10, 2.8))
    clrs = [("#2ecc71" if v>=70 else "#f39c12" if v>=40 else "#e74c3c") for v in df["efficiency_score"]]
    ax.bar(df["date"], df["efficiency_score"], color=clrs, edgecolor="white")
    ax.axhline(70, color="green", linestyle="--", lw=0.8, alpha=0.6)
    ax.set_ylim(0, 105); ax.set_ylabel("Score"); ax.set_title("Efficiency Score per Day")
    plt.xticks(rotation=30, fontsize=7); plt.tight_layout(); return fig

# =============================================================================
#  MAIN RENDER
# =============================================================================

def render(load_template):
    parent   = st.session_state.get("parent_user", {})
    username = parent.get("username", "")
    fresh    = get_parent(username)
    if fresh: parent = fresh

    kid_username = parent.get("kid_username", "")
    kid_name     = parent.get("kid_name", "Student")
    notify_email = parent.get("notify_email", "")

    with st.sidebar:
        st.markdown("### Parent Panel")
        st.caption(f"Monitoring: **{kid_name}**")
        section = st.radio("Navigate", [
            "📊 Overview", "📈 Weekly Report", "🕒 Activity Log", "⚙️ Settings",
        ], label_visibility="collapsed")
        st.markdown("---")
        if st.button("Logout", use_container_width=True):
            st.session_state.clear(); st.rerun()

    if not kid_username:
        st.warning("No child linked. Go to **Settings → Profile** and enter your child's username.")

    # =========================================================================
    # OVERVIEW
    # =========================================================================
    if section == "📊 Overview":
        st.markdown(f"# 📊 {kid_name}'s Overview")

        if not kid_username:
            st.info("Link your child's account in Settings to begin monitoring."); return

        # ── Email Setup Box ───────────────────────────────────────────────────
        cfg      = _get_cfg()
        email_ok = bool(cfg.get("gmail_sender") and cfg.get("gmail_app_password"))

        if not email_ok:
            st.markdown("""
<div style="background:#2d1b00;border:1px solid #f39c12;border-radius:10px;padding:16px 20px;margin-bottom:6px;">
  <b style="color:#f39c12;font-size:1.05rem;">⚠️ Gmail not configured — email alerts are disabled</b><br>
  <span style="color:#ddd;font-size:.9rem;">Expand the box below, enter your Gmail details, and click <b>Save</b>.</span>
</div>""", unsafe_allow_html=True)

        with st.expander(
            "✅ Gmail configured — click to change" if email_ok else "📧 Set up Gmail to enable email alerts  ▼",
            expanded=not email_ok
        ):
            if not email_ok:
                st.markdown("""
**Steps to get a Gmail App Password:**
1. Go to **[myaccount.google.com](https://myaccount.google.com)** → Security
2. Enable **2-Step Verification** (if not already on)
3. Search **"App Passwords"** → Select app: **Mail** → click **Generate**
4. Copy the **16-character password** (e.g. `abcd efgh ijkl mnop`)
5. Paste it below and click **Save Email Config**
""")
            g1, g2 = st.columns(2)
            with g1:
                new_sender = st.text_input("Gmail Sender Address",
                    value=cfg.get("gmail_sender",""), placeholder="yourname@gmail.com", key="ov_gs")
            with g2:
                new_pw = st.text_input("Gmail App Password",
                    value=cfg.get("gmail_app_password",""), type="password",
                    placeholder="abcd efgh ijkl mnop", key="ov_gp")

            b1, b2 = st.columns(2)
            with b1:
                if st.button("💾 Save Email Config", type="primary",
                             use_container_width=True, key="ov_save"):
                    if not new_sender or not new_pw:
                        st.error("Both fields are required.")
                    elif _save_cfg(new_sender, new_pw):
                        st.success("✅ Gmail config saved!")
                        st.rerun()
                    else:
                        st.error("Save failed — restart app and try again.")
            with b2:
                if st.button("🧪 Send Test Email", use_container_width=True, key="ov_test"):
                    te = (get_parent(username) or {}).get("notify_email","")
                    if not te:
                        st.warning("Set Notification Email in Settings → Profile first.")
                    elif not new_sender or not new_pw:
                        st.warning("Enter Gmail details above first.")
                    else:
                        _save_cfg(new_sender, new_pw)
                        from notify import _send
                        ok = _send(te, "Study Tracker - Test Email",
                                   "Test email from Study Tracker.\n\nEmail is working!\n\n- Study Tracker")
                        st.success(f"✅ Test sent to {te}!") if ok else \
                        st.error("Failed — check Gmail address and App Password.")

        # Refresh after possible save
        cfg      = _get_cfg()
        email_ok = bool(cfg.get("gmail_sender") and cfg.get("gmail_app_password"))
        notify_email = (get_parent(username) or {}).get("notify_email", notify_email)

        st.markdown("---")

        # ── Metrics ───────────────────────────────────────────────────────────
        update_daily_summary(student_username=kid_username)
        day  = get_daily_summary(student_username=kid_username)
        sm   = day.get("total_social_media_minutes", 0) or 0
        st_m = day.get("total_study_minutes", 0) or 0
        eff  = day.get("efficiency_score", 0) or 0

        status  = read_tracker_status()
        is_live = status.get("running", False) and status.get("student","") == kid_username

        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(load_template("metric_card", label="Efficiency Today",
            value=f"{eff:.0f}", color=eff_color(eff), sub="score/100"), unsafe_allow_html=True)
        c2.markdown(load_template("metric_card", label="Study Today",
            value=fmt(st_m), color="green", sub="productive"), unsafe_allow_html=True)
        c3.markdown(load_template("metric_card", label="Social Media",
            value=fmt(sm), color="red", sub="distracting"), unsafe_allow_html=True)
        c4.markdown(load_template("metric_card", label="Tracker",
            value="LIVE" if is_live else "Offline",
            color="green" if is_live else "red", sub="tracking status"), unsafe_allow_html=True)

        if is_live:
            cur = status.get("current_app","Unknown")[:70]
            cat = status.get("category","other")
            ss  = int(status.get("session_secs",0))
            labels = {"social_media":"📱 Social Media","study":"📚 Studying","other":"⬜ Other"}
            st.markdown(f"""
<div style="background:#1a1a2e;border-radius:10px;padding:14px 20px;margin:8px 0;">
  <span style="color:#2ecc71;font-weight:700;">LIVE NOW</span>&nbsp;&nbsp;
  <span style="color:#fff;font-weight:600;">{cur}</span>&nbsp;&nbsp;
  <span style="color:#aaa;font-size:.85rem;">[{labels.get(cat,cat)}] &nbsp; {ss//60}m {ss%60}s</span>
</div>""", unsafe_allow_html=True)

        if sm > 15:
            st.markdown(f'<div class="box-warn">⚠️ <b>{kid_name}</b> used social media for <b>{fmt(sm)}</b> today.</div>',
                        unsafe_allow_html=True)
        elif eff >= 70:
            st.markdown(f'<div class="box-good">✅ <b>{kid_name}</b> is doing great! Efficiency: <b>{eff:.0f}/100</b></div>',
                        unsafe_allow_html=True)

        # ── App usage chart ───────────────────────────────────────────────────
        bd = get_today_app_breakdown(kid_username)
        if bd:
            st.markdown(load_template("section_header", icon="📱", title="Today's App Usage"),
                        unsafe_allow_html=True)
            df_bd = pd.DataFrame(bd)
            df_bd["minutes"] = df_bd["minutes"].round(1)
            df_bd = df_bd.sort_values("minutes", ascending=False).head(8)
            bclrs = [{"social_media":"#e74c3c","study":"#2ecc71"}.get(c,"#95a5a6") for c in df_bd["category"]]
            fig, ax = plt.subplots(figsize=(9,3))
            bars = ax.barh(df_bd["app_name"], df_bd["minutes"], color=bclrs, edgecolor="white")
            for b, v in zip(bars, df_bd["minutes"]):
                ax.text(b.get_width()+.2, b.get_y()+b.get_height()/2, f"{v:.0f}m", va="center", fontsize=9)
            ax.set_xlabel("Minutes"); ax.set_title(f"{kid_name}'s Top Apps Today", fontweight="bold")
            plt.tight_layout(); st.pyplot(fig, use_container_width=True); plt.close()

        # ── Alert / Report buttons ────────────────────────────────────────────
        st.markdown("---")
        col_a, col_b = st.columns(2)

        with col_a:
            if st.button("📧 Send Alert Email to Myself Now",
                         use_container_width=True, key="btn_alert"):
                if not email_ok:
                    st.error("⚙️ Gmail not configured. Use the setup box above.")
                elif not notify_email:
                    st.error("Set your Notification Email in Settings → Profile first.")
                else:
                    with st.spinner("Sending alert..."):
                        ok = send_social_media_alert(notify_email, kid_name)
                    if ok:
                        st.success(f"✅ Alert sent to **{notify_email}**!")
                    else:
                        st.error("Send failed. Re-check your Gmail App Password in the setup box above.")

        with col_b:
            if st.button("📊 Send Weekly Report Now",
                         use_container_width=True, key="btn_report"):
                if not email_ok:
                    st.error("⚙️ Gmail not configured. Use the setup box above.")
                elif not notify_email:
                    st.error("Set your Notification Email in Settings → Profile first.")
                else:
                    with st.spinner("Building and sending report..."):
                        stats = build_weekly_stats(kid_username)
                    if not stats:
                        st.info("No tracking data yet for a weekly report.")
                    else:
                        with st.spinner("Sending..."):
                            ok = send_weekly_report(notify_email, stats, kid_name)
                        if ok:
                            st.success(f"✅ Weekly report sent to **{notify_email}**!")
                        else:
                            st.error("Send failed. Re-check your Gmail App Password in the setup box above.")

    # =========================================================================
    # WEEKLY REPORT
    # =========================================================================
    elif section == "📈 Weekly Report":
        st.markdown(f"# 📈 {kid_name}'s Weekly Report")
        if not kid_username:
            st.info("Link child account in Settings."); return
        all_s = get_all_summaries(kid_username)
        if not all_s:
            st.warning("No tracking data yet."); return
        df = pd.DataFrame(all_s)
        c1, c2 = st.columns(2)
        with c1:
            days_back = st.selectbox("Show last:", [7,14,30,"All time"], index=0)
        with c2:
            st.metric("Days Tracked", len(df))
        if days_back != "All time":
            cutoff = (date.today()-timedelta(days=int(days_back))).strftime("%Y-%m-%d")
            df = df[df["date"] >= cutoff]
        if df.empty:
            st.warning("No data in selected range."); return
        st.pyplot(make_trend(df),    use_container_width=True); plt.close()
        st.pyplot(make_eff_bars(df), use_container_width=True); plt.close()
        r1,r2,r3 = st.columns(3)
        r1.metric("Avg Efficiency",f"{df['efficiency_score'].mean():.0f}/100")
        r2.metric("Avg Study/Day",  fmt(df["total_study_minutes"].mean()))
        r3.metric("Avg Social/Day", fmt(df["total_social_media_minutes"].mean()))
        disp = df[["date","total_study_minutes","total_social_media_minutes","efficiency_score"]].copy()
        disp.columns = ["Date","Study(m)","Social(m)","Efficiency"]
        st.dataframe(disp.sort_values("Date",ascending=False), use_container_width=True, hide_index=True)

    # =========================================================================
    # ACTIVITY LOG
    # =========================================================================
    elif section == "🕒 Activity Log":
        st.markdown(f"# 🕒 {kid_name}'s Activity Log")
        if not kid_username:
            st.info("Link child account in Settings."); return
        sessions = get_recent_sessions(limit=500, student_username=kid_username)
        if sessions:
            df_raw = pd.DataFrame(sessions)
            df_agg = (df_raw.groupby(["window_title","category"])
                       .agg(total_seconds=("duration_seconds","sum"), last_seen=("timestamp","max"))
                       .reset_index()
                       .sort_values("last_seen", ascending=False).head(30))
            df_agg["Duration(m)"] = (df_agg["total_seconds"]/60).round(1)
            df_agg["App/Window"]  = df_agg["window_title"].str[:65]
            df_agg["Category"]    = df_agg["category"].map(
                {"social_media":"📱 Social","study":"📚 Study","other":"⬜ Other"})
            df_agg["Last Seen"]   = df_agg["last_seen"].str[11:19]
            st.dataframe(df_agg[["Last Seen","Category","App/Window","Duration(m)"]],
                         use_container_width=True, hide_index=True)
            social = df_agg[df_agg["Category"]=="📱 Social"]
            if not social.empty and social["Duration(m)"].sum() > 15:
                st.warning(f"Total social media: {social['Duration(m)'].sum():.0f} min (above 15 min limit)")
        else:
            st.info("No activity recorded yet for this child.")

    # =========================================================================
    # SETTINGS
    # =========================================================================
    elif section == "⚙️ Settings":
        st.markdown("# Settings")
        tab1, tab2, tab3 = st.tabs(["👤 Profile & Notifications","📧 Email Configuration","🔑 Change Password"])

        with tab1:
            fresh = get_parent(username) or {}
            new_name  = st.text_input("Your Full Name",       value=fresh.get("full_name",""),    key="s_name")
            new_kid_u = st.text_input("Child's Username",     value=fresh.get("kid_username",""), key="s_kidu",
                                       help="Must match the student's login username exactly")
            new_kid_n = st.text_input("Child's Name",         value=fresh.get("kid_name",""),     key="s_kidn")
            st.markdown("### Notification Email")
            st.caption("Alert emails and weekly reports are sent here.")
            new_email = st.text_input("Notification Email",   value=fresh.get("notify_email",""),
                                       placeholder="your_email@gmail.com", key="s_email")
            if st.button("Save Settings", type="primary", use_container_width=True, key="s_save"):
                update_parent_profile(username, new_name, new_kid_u, new_kid_n, new_email)
                st.success("Settings saved!"); st.rerun()

        with tab2:
            st.markdown("### Gmail Email Configuration")
            cfg = _get_cfg()
            if cfg.get("gmail_sender"):
                st.success(f"✅ Configured: **{cfg['gmail_sender']}**")
            else:
                st.error("⚠️ Not configured yet.")
            st.markdown("""
**Steps to get a Gmail App Password:**
1. Go to **[myaccount.google.com](https://myaccount.google.com)** → Security
2. Enable **2-Step Verification**
3. Search **"App Passwords"** → Select app: **Mail** → Generate
4. Copy the 16-character password and paste below
""")
            new_gmail = st.text_input("Gmail Sender Address",
                value=cfg.get("gmail_sender",""), placeholder="yourname@gmail.com", key="ec_gmail")
            new_pass  = st.text_input("Gmail App Password",
                value=cfg.get("gmail_app_password",""), type="password",
                placeholder="abcd efgh ijkl mnop", key="ec_pass")
            c1, c2 = st.columns(2)
            with c1:
                if st.button("💾 Save Email Config", type="primary",
                             use_container_width=True, key="ec_save"):
                    if not new_gmail or not new_pass:
                        st.error("Both fields required.")
                    elif _save_cfg(new_gmail, new_pass):
                        st.success("✅ Saved!"); st.rerun()
                    else:
                        st.error("Save failed — restart app and retry.")
            with c2:
                if st.button("🧪 Send Test Email", use_container_width=True, key="ec_test"):
                    te = (get_parent(username) or {}).get("notify_email","")
                    if not te:
                        st.warning("Set Notification Email in Profile tab first.")
                    elif not new_gmail or not new_pass:
                        st.warning("Enter Gmail details first.")
                    else:
                        _save_cfg(new_gmail, new_pass)
                        from notify import _send
                        ok = _send(te, "Study Tracker - Test Email",
                                   "Test email from Study Tracker.\nEmail is working!\n- Study Tracker")
                        st.success(f"✅ Test sent to {te}!") if ok else \
                        st.error("Failed — verify Gmail address and App Password.")

        with tab3:
            st.markdown("### Change Password")
            p1 = st.text_input("New Password",     type="password", key="pw1")
            p2 = st.text_input("Confirm Password", type="password", key="pw2")
            if st.button("Update Password", use_container_width=True, key="pw_btn"):
                if p1 and p1 == p2:
                    change_parent_password(username, p1); st.success("Password changed!")
                else:
                    st.error("Passwords do not match.")