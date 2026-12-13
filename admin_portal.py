"""
pages/admin_portal.py  -  Admin Dashboard
==========================================
Admin can:
  - View all registered students and parents
  - View study efficiency reports for any student
  - Delete accounts
  - See platform-wide statistics
"""
import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
from datetime import date, timedelta

from database import (
    get_all_students, get_all_parents, get_platform_stats,
    admin_get_student_summary, delete_student, delete_parent,
)


def eff_color(s):
    if s >= 70: return "green"
    if s >= 40: return "orange"
    return "red"


def render(load_template):
    """Main entry point called from app.py."""
    admin = st.session_state.get("admin_user", {})

    # ── Sidebar ───────────────────────────────────────────────────────────────
    with st.sidebar:
        st.markdown(f"### Admin Panel")
        st.caption(f"Logged in as **{admin.get('username','admin')}**")
        section = st.radio("Navigate", [
            "📊 Dashboard",
            "👩‍🎓 Students",
            "👨‍👩‍👧 Parents",
            "📈 Student Reports",
        ], label_visibility="collapsed")
        st.markdown("---")
        if st.button("Logout", use_container_width=True):
            st.session_state.clear()
            st.rerun()

    # ═════════════════════════════════════════════════════════════════════════
    # SECTION: DASHBOARD
    # ═════════════════════════════════════════════════════════════════════════
    if section == "📊 Dashboard":
        st.markdown("# 📊 Admin Dashboard")
        stats = get_platform_stats()

        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(load_template("metric_card", label="Total Students",
            value=str(stats["students"]), color="blue", sub="registered"),
            unsafe_allow_html=True)
        c2.markdown(load_template("metric_card", label="Total Parents",
            value=str(stats["parents"]), color="blue", sub="registered"),
            unsafe_allow_html=True)
        c3.markdown(load_template("metric_card", label="Total Sessions",
            value=str(stats["sessions"]), color="green", sub="tracked"),
            unsafe_allow_html=True)
        c4.markdown(load_template("metric_card", label="Avg Score Today",
            value=f"{stats['avg_efficiency']:.0f}",
            color=eff_color(stats["avg_efficiency"]), sub="efficiency"),
            unsafe_allow_html=True)

        st.markdown("---")
        st.markdown("### Platform Overview")
        students = get_all_students()
        parents  = get_all_parents()

        col_l, col_r = st.columns(2)
        with col_l:
            st.markdown("**Recent Students**")
            if students:
                df = pd.DataFrame(students)[["username","full_name","email","created_at"]].head(5)
                df.columns = ["Username","Name","Email","Joined"]
                st.dataframe(df, use_container_width=True, hide_index=True)
            else:
                st.info("No students registered yet.")
        with col_r:
            st.markdown("**Recent Parents**")
            if parents:
                df = pd.DataFrame(parents)[["username","full_name","kid_name","created_at"]].head(5)
                df.columns = ["Username","Name","Child","Joined"]
                st.dataframe(df, use_container_width=True, hide_index=True)
            else:
                st.info("No parents registered yet.")

        # Efficiency distribution chart
        all_data = []
        for s in students:
            rows = admin_get_student_summary(s["username"])
            for r in rows:
                r["student"] = s.get("full_name") or s["username"]
                all_data.append(r)
        if all_data:
            st.markdown("---")
            st.markdown("### Efficiency Score Distribution (All Students)")
            df_all = pd.DataFrame(all_data)
            fig, ax = plt.subplots(figsize=(10, 3))
            for sname, grp in df_all.groupby("student"):
                ax.plot(grp["date"], grp["efficiency_score"],
                        marker="o", linewidth=1.5, markersize=3, label=sname)
            ax.set_xlabel("Date"); ax.set_ylabel("Score")
            ax.set_ylim(0, 100); ax.legend(fontsize=7)
            ax.axhline(70, color="green", linestyle="--", linewidth=0.8, alpha=0.5)
            ax.axhline(40, color="red",   linestyle="--", linewidth=0.8, alpha=0.5)
            plt.xticks(rotation=30, fontsize=7); plt.tight_layout()
            st.pyplot(fig, use_container_width=True); plt.close()

    # ═════════════════════════════════════════════════════════════════════════
    # SECTION: STUDENTS
    # ═════════════════════════════════════════════════════════════════════════
    elif section == "👩‍🎓 Students":
        st.markdown("# 👩‍🎓 All Students")
        students = get_all_students()
        if not students:
            st.info("No students registered yet.")
            return

        df = pd.DataFrame(students)
        df["joined"] = df["created_at"].str[:10]
        display = df[["username","full_name","email","parent_username","joined"]].copy()
        display.columns = ["Username","Full Name","Email","Linked Parent","Joined"]
        st.dataframe(display, use_container_width=True, hide_index=True)

        st.markdown("---")
        st.markdown("### Delete Student Account")
        st.warning("Deleting a student also removes all their tracking data.")
        usernames = [s["username"] for s in students]
        to_del = st.selectbox("Select student to delete", usernames)
        if st.button("Delete Student", type="primary"):
            delete_student(to_del)
            st.success(f"Student '{to_del}' deleted.")
            st.rerun()

    # ═════════════════════════════════════════════════════════════════════════
    # SECTION: PARENTS
    # ═════════════════════════════════════════════════════════════════════════
    elif section == "👨‍👩‍👧 Parents":
        st.markdown("# 👨‍👩‍👧 All Parents")
        parents = get_all_parents()
        if not parents:
            st.info("No parents registered yet.")
            return

        df = pd.DataFrame(parents)
        df["joined"] = df["created_at"].str[:10]
        display = df[["username","full_name","email","kid_name","kid_username",
                      "notify_email","joined"]].copy()
        display.columns = ["Username","Full Name","Email","Child Name",
                           "Child Username","Alert Email","Joined"]
        st.dataframe(display, use_container_width=True, hide_index=True)

        st.markdown("---")
        st.markdown("### Delete Parent Account")
        pnames = [p["username"] for p in parents]
        to_del = st.selectbox("Select parent to delete", pnames)
        if st.button("Delete Parent", type="primary"):
            delete_parent(to_del)
            st.success(f"Parent '{to_del}' deleted.")
            st.rerun()

    # ═════════════════════════════════════════════════════════════════════════
    # SECTION: STUDENT REPORTS
    # ═════════════════════════════════════════════════════════════════════════
    elif section == "📈 Student Reports":
        st.markdown("# 📈 Student Efficiency Reports")
        students = get_all_students()
        if not students:
            st.info("No students registered yet.")
            return

        options = {(s.get("full_name") or s["username"]) + f" (@{s['username']})":
                   s["username"] for s in students}
        chosen_label = st.selectbox("Select Student", list(options.keys()))
        chosen_user  = options[chosen_label]

        rows = admin_get_student_summary(chosen_user)
        if not rows:
            st.info("No tracking data for this student yet.")
            return

        df = pd.DataFrame(rows)

        # KPI cards
        c1,c2,c3,c4 = st.columns(4)
        avg_eff  = df["efficiency_score"].mean()
        avg_st   = df["total_study_minutes"].mean()
        avg_sm   = df["total_social_media_minutes"].mean()
        best_day = df.loc[df["efficiency_score"].idxmax()]

        c1.markdown(load_template("metric_card", label="Avg Efficiency",
            value=f"{avg_eff:.0f}", color=eff_color(avg_eff), sub="score/100"),
            unsafe_allow_html=True)
        c2.markdown(load_template("metric_card", label="Avg Study/Day",
            value=f"{int(avg_st)}m", color="green", sub="minutes"),
            unsafe_allow_html=True)
        c3.markdown(load_template("metric_card", label="Avg Social/Day",
            value=f"{int(avg_sm)}m", color="red", sub="minutes"),
            unsafe_allow_html=True)
        c4.markdown(load_template("metric_card", label="Best Day",
            value=best_day["date"][-5:],
            color=eff_color(best_day["efficiency_score"]),
            sub=f"score {best_day['efficiency_score']:.0f}"),
            unsafe_allow_html=True)

        # Charts
        fig, axes = plt.subplots(1, 2, figsize=(12, 3.5))
        # Study vs Social trend
        ax = axes[0]
        ax.fill_between(df["date"], df["total_study_minutes"],
                        alpha=0.4, color="#2ecc71", label="Study")
        ax.fill_between(df["date"], df["total_social_media_minutes"],
                        alpha=0.4, color="#e74c3c", label="Social")
        ax.plot(df["date"], df["total_study_minutes"], color="#2ecc71", lw=2)
        ax.plot(df["date"], df["total_social_media_minutes"], color="#e74c3c", lw=2)
        ax.set_title("Study vs Social Media (minutes)")
        ax.set_ylabel("Minutes"); ax.legend()
        plt.setp(ax.xaxis.get_majorticklabels(), rotation=30, fontsize=7)
        # Efficiency bar
        ax2 = axes[1]
        colors = [("#2ecc71" if v>=70 else "#f39c12" if v>=40 else "#e74c3c")
                  for v in df["efficiency_score"]]
        ax2.bar(df["date"], df["efficiency_score"], color=colors, edgecolor="white")
        ax2.axhline(70, color="green", linestyle="--", linewidth=0.8, alpha=0.6)
        ax2.axhline(40, color="red",   linestyle="--", linewidth=0.8, alpha=0.6)
        ax2.set_ylim(0, 105); ax2.set_title("Efficiency Score per Day")
        ax2.set_ylabel("Score")
        plt.setp(ax2.xaxis.get_majorticklabels(), rotation=30, fontsize=7)
        plt.tight_layout()
        st.pyplot(fig, use_container_width=True); plt.close()

        # Raw table
        st.markdown("### Raw Data")
        disp = df[["date","total_study_minutes","total_social_media_minutes",
                   "efficiency_score","focus_score","mood_score","tasks_completed"]].copy()
        disp.columns = ["Date","Study(m)","Social(m)","Efficiency","Focus","Mood","Tasks"]
        disp = disp.sort_values("Date", ascending=False)
        st.dataframe(disp, use_container_width=True, hide_index=True)