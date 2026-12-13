"""
app.py  -  Study Efficiency Tracker
Run:  streamlit run app.py
"""

import streamlit as st
import streamlit.components.v1 as components
import importlib.util
import os

st.set_page_config(
    page_title="Study Efficiency Tracker",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded",
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ── Helpers ───────────────────────────────────────────────────────────────────

def load_css():
    path = os.path.join(BASE_DIR, "frontend", "css", "style.css")
    with open(path) as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

def load_js():
    path = os.path.join(BASE_DIR, "frontend", "js", "dashboard.js")
    with open(path) as f:
        components.html(f"<script>{f.read()}</script>", height=0)

def load_template(name, **kwargs):
    path = os.path.join(BASE_DIR, "frontend", "templates", f"{name}.html")
    with open(path) as f:
        return f.read().format(**kwargs)

def load_portal(filename):
    path = os.path.join(BASE_DIR, filename)
    spec = importlib.util.spec_from_file_location(filename[:-3], path)
    mod  = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

# ── DB init ───────────────────────────────────────────────────────────────────

from database import (
    initialize_database,
    login_admin,   register_admin,
    login_student, register_student,
    login_parent,  register_parent,
)

initialize_database()
load_css()

# ── Clear stale modal on every startup ───────────────────────────────────────
_modal_file = os.path.join(BASE_DIR, "modal_state.json")
if not st.session_state.get("_app_initialized"):
    try:
        import json as _json
        with open(_modal_file, "w") as _mf:
            _json.dump({"type": "none"}, _mf)
    except Exception:
        pass
    st.session_state["_app_initialized"] = True

for _k in ("role", "admin_user", "student_user", "parent_user"):
    if _k not in st.session_state:
        st.session_state[_k] = None

# =============================================================================
# PAGE FUNCTIONS
# =============================================================================

def show_welcome():
    st.markdown("""
    <style>
    .welcome-hero{
        background:linear-gradient(135deg,#1a1a2e 0%,#16213e 50%,#0f3460 100%);
        border-radius:20px;padding:52px 40px 44px;text-align:center;margin-bottom:30px;
    }
    .welcome-title{font-size:2.8rem;font-weight:800;color:#fff;margin-bottom:8px;letter-spacing:-1px}
    .welcome-sub{font-size:1.1rem;color:#a0b4c8;margin-bottom:0}

    /* ── Role cards: all same height, button always at the bottom ── */
    .role-col-wrap{
        display:flex;flex-direction:column;height:100%;
    }
    .role-card{
        background:#fff;border-radius:16px;padding:30px 20px;text-align:center;
        box-shadow:0 4px 20px rgba(0,0,0,.08);border-top:5px solid;
        flex:1;min-height:200px;
        display:flex;flex-direction:column;align-items:center;justify-content:center;
    }
    .role-icon{font-size:2.8rem;margin-bottom:12px}
    .role-title{font-size:1.2rem;font-weight:700;color:#2c3e50;margin-bottom:6px}
    .role-desc{font-size:.88rem;color:#7f8c8d;line-height:1.5}
    .admin-card{border-top-color:#e74c3c}
    .student-card{border-top-color:#2ecc71}
    .parent-card{border-top-color:#3498db}
    .feature-strip{
        background:#f8f9fa;border-radius:12px;padding:20px 28px;margin-top:16px
    }
    .feature-item{display:inline-block;margin:4px 12px;font-size:.9rem;color:#555}

    /* Force all 3 columns to the same height */
    [data-testid="column"] > div {
        height: 100%;
    }
    </style>

    <div class="welcome-hero">
        <div class="welcome-title">📚 Study Efficiency Tracker</div>
        <div class="welcome-sub">Monitor study habits, track screen time, and keep parents informed.</div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("### Select your role to continue")

    col1, col2, col3 = st.columns(3, gap="large")

    with col1:
        st.markdown("""
        <div class="role-card admin-card">
            <div class="role-icon">🛡️</div>
            <div class="role-title">Admin</div>
            <div class="role-desc">Manage all students and parents. View platform-wide reports and efficiency statistics.</div>
        </div><br>""", unsafe_allow_html=True)
        if st.button("Login as Admin", use_container_width=True, key="btn_admin"):
            st.session_state.role = "admin"; st.rerun()

    with col2:
        st.markdown("""
        <div class="role-card student-card">
            <div class="role-icon">👩‍🎓</div>
            <div class="role-title">Student</div>
            <div class="role-desc">Track your screen time, measure study efficiency, log daily reflections and download reports.</div>
        </div><br>""", unsafe_allow_html=True)
        if st.button("Login as Student", use_container_width=True, key="btn_student"):
            st.session_state.role = "student"; st.rerun()

    with col3:
        st.markdown("""
        <div class="role-card parent-card">
            <div class="role-icon">👨‍👩‍👧</div>
            <div class="role-title">Parent</div>
            <div class="role-desc">Monitor your child's study activity, receive email alerts and weekly reports.</div>
        </div><br>""", unsafe_allow_html=True)
        if st.button("Login as Parent", use_container_width=True, key="btn_parent"):
            st.session_state.role = "parent"; st.rerun()

    st.markdown("""<div class="feature-strip">
        <span class="feature-item">📊 Live Screen Tracking</span>
        <span class="feature-item">📈 Efficiency Analytics</span>
        <span class="feature-item">📧 Parent Email Alerts</span>
        <span class="feature-item">🔔 Social Media Warnings</span>
        <span class="feature-item">📄 PDF Reports</span>
        <span class="feature-item">💡 Daily Insights</span>
    </div>""", unsafe_allow_html=True)


def show_admin_login():
    st.markdown("## 🛡️ Admin Portal")
    if st.button("← Back to Welcome", key="back_admin"):
        st.session_state.role = None; st.rerun()
    st.markdown("---")

    tab_l, tab_r = st.tabs(["🔑 Login", "📝 Register New Admin"])

    with tab_l:
        st.markdown("### Admin Login")
        username = st.text_input("Username", key="al_u")
        password = st.text_input("Password", type="password", key="al_p")
        if st.button("Login", type="primary", use_container_width=True, key="al_btn"):
            if not username or not password:
                st.warning("Please enter both username and password.")
            else:
                result = login_admin(username, password)
                if result:
                    st.session_state.admin_user = result
                    st.session_state.role = "admin_dashboard"
                    st.rerun()
                else:
                    st.error("Incorrect username or password.")
        st.caption("Default credentials — username: **admin** | password: **admin123**")

    with tab_r:
        st.markdown("### Register New Admin Account")
        st.info("The default admin (admin / admin123) is created automatically on first run.")
        new_u  = st.text_input("Choose Username",  key="ar_u")
        new_p  = st.text_input("Choose Password",  type="password", key="ar_p")
        new_p2 = st.text_input("Confirm Password", type="password", key="ar_p2")
        new_em = st.text_input("Email (optional)", key="ar_em")
        if st.button("Create Admin Account", type="primary", use_container_width=True, key="ar_btn"):
            if not new_u or not new_p:
                st.warning("Username and password are required.")
            elif new_p != new_p2:
                st.error("Passwords do not match.")
            else:
                ok, msg = register_admin(new_u, new_p, new_em)
                if ok:
                    st.success(msg + " You can now login.")
                else:
                    st.error(msg)


def show_student_auth():
    st.markdown("## 👩‍🎓 Student Portal")
    if st.button("← Back to Welcome", key="back_student"):
        st.session_state.role = None; st.rerun()
    st.markdown("---")

    tab_l, tab_r = st.tabs(["🔑 Login", "📝 Register"])

    with tab_l:
        u = st.text_input("Username", key="sl_u")
        p = st.text_input("Password", type="password", key="sl_p")
        if st.button("Login", type="primary", use_container_width=True, key="sl_btn"):
            if not u or not p:
                st.warning("Please enter username and password.")
            else:
                res = login_student(u, p)
                if res:
                    st.session_state.student_user = res
                    st.session_state.role = "student_dashboard"
                    st.rerun()
                else:
                    st.error("Incorrect username or password.")

    with tab_r:
        st.markdown("Create your student account")
        u  = st.text_input("Username",                    key="sr_u")
        p  = st.text_input("Password",  type="password",  key="sr_p")
        p2 = st.text_input("Confirm",   type="password",  key="sr_p2")
        fn = st.text_input("Full Name",                   key="sr_fn")
        em = st.text_input("Email",                       key="sr_em")
        pu = st.text_input("Parent Username (optional)",  key="sr_pu",
                           help="Enter your parent's username to link accounts")
        if st.button("Create Account", type="primary", use_container_width=True, key="sr_btn"):
            if not u or not p:
                st.warning("Username and password are required.")
            elif p != p2:
                st.error("Passwords do not match.")
            else:
                ok, msg = register_student(u, p, fn, em, pu)
                if ok:
                    st.success(msg + " Please login.")
                else:
                    st.error(msg)


def show_parent_auth():
    st.markdown("## 👨‍👩‍👧 Parent Portal")
    if st.button("← Back to Welcome", key="back_parent"):
        st.session_state.role = None; st.rerun()
    st.markdown("---")

    tab_l, tab_r = st.tabs(["🔑 Login", "📝 Register"])

    with tab_l:
        u = st.text_input("Username", key="pl_u")
        p = st.text_input("Password", type="password", key="pl_p")
        if st.button("Login", type="primary", use_container_width=True, key="pl_btn"):
            if not u or not p:
                st.warning("Please enter username and password.")
            else:
                res = login_parent(u, p)
                if res:
                    st.session_state.parent_user = res
                    st.session_state.role = "parent_dashboard"
                    st.rerun()
                else:
                    st.error("Incorrect username or password.")

    with tab_r:
        st.markdown("Create your parent account")
        u  = st.text_input("Username",                              key="pr_u")
        p  = st.text_input("Password",   type="password",           key="pr_p")
        p2 = st.text_input("Confirm",    type="password",           key="pr_p2")
        fn = st.text_input("Full Name",                             key="pr_fn")
        em = st.text_input("Your Email",                            key="pr_em")
        ku = st.text_input("Child's Login Username",                key="pr_ku",
                           help="Must match your child's student username exactly")
        kn = st.text_input("Child's Name",                         key="pr_kn")
        ne = st.text_input("Alert Email (blank = same as Your Email)", key="pr_ne")
        st.caption("You will receive email alerts when child uses social media > 15 min "
                   "and a weekly report every Monday.")
        if st.button("Create Account", type="primary", use_container_width=True, key="pr_btn"):
            if not u or not p:
                st.warning("Username and password are required.")
            elif p != p2:
                st.error("Passwords do not match.")
            else:
                ok, msg = register_parent(u, p, fn, em, ku, kn, ne)
                if ok:
                    st.success(msg + " Please login.")
                else:
                    st.error(msg)

# =============================================================================
# MAIN ROUTER  ---  runs AFTER all functions above are defined
# =============================================================================

role = st.session_state.role

if   role is None:             show_welcome()
elif role == "admin":          show_admin_login()
elif role == "student":        show_student_auth()
elif role == "parent":         show_parent_auth()

elif role == "admin_dashboard":
    load_portal("admin_portal.py").render(load_template)

elif role == "student_dashboard":
    load_portal("user_portal.py").render(load_template, load_js)

elif role == "parent_dashboard":
    load_portal("parent_portal.py").render(load_template)

else:
    st.session_state.role = None
    st.rerun()