"""
notify.py  -  Parent Email Notification System (via Gmail)
===========================================================

Setup:
  1. In the app, go to Parent Portal → Settings → Email Configuration
  2. Enter your Gmail address and Gmail App Password
     (Gmail → Google Account → Security → 2-Step Verification → App Passwords)
  3. Save. Emails will now be sent automatically.
"""

import smtplib
from email.mime.text      import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime             import datetime, date, timedelta


def _get_credentials():
    """Load Gmail credentials from database config."""
    try:
        from database import get_email_config
        cfg = get_email_config()
        sender   = cfg.get("gmail_sender", "").strip()
        password = cfg.get("gmail_app_password", "").strip()
        return sender, password
    except Exception as e:
        print(f"[notify] Could not load email config: {e}")
        return "", ""


def _send(to_email, subject, body):
    """Send an email using credentials stored in the database."""
    if not to_email:
        print(f"[notify] ❌ No recipient email — skipping.")
        return False

    sender, password = _get_credentials()

    if not sender:
        print(f"[notify] ❌ Gmail sender not set. Go to Parent Portal → Settings → Email Configuration.")
        return False
    if not password:
        print(f"[notify] ❌ App Password not set. Go to Parent Portal → Settings → Email Configuration.")
        return False

    print(f"[notify] Sending email...")
    print(f"[notify]   From   : {sender}")
    print(f"[notify]   To     : {to_email}")
    print(f"[notify]   Subject: {subject}")

    try:
        msg             = MIMEMultipart("alternative")
        msg["Subject"]  = subject
        msg["From"]     = sender
        msg["To"]       = to_email

        msg.attach(MIMEText(body, "plain"))

        html = f"""<html><body style="font-family:Arial,sans-serif;background:#f5f5f5;padding:20px;">
          <div style="background:#fff;border-radius:10px;padding:24px;max-width:500px;margin:auto;border-left:5px solid #e74c3c;">
            <h2 style="color:#2c3e50;margin-top:0;">Study Tracker</h2>
            <p style="color:#555;font-size:15px;line-height:1.7;">{body.replace(chr(10),'<br>')}</p>
            <hr style="border:none;border-top:1px solid #eee;">
            <p style="color:#aaa;font-size:12px;">Sent by Study Tracker | {datetime.now().strftime('%d %b %Y, %I:%M %p')}</p>
          </div></body></html>"""
        msg.attach(MIMEText(html, "html"))

        with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as s:
            s.ehlo()
            s.starttls()
            s.ehlo()
            s.login(sender, password)
            s.sendmail(sender, to_email, msg.as_string())

        print(f"[notify] ✅ Email sent successfully → {to_email}")
        return True

    except smtplib.SMTPAuthenticationError:
        print(f"[notify] ❌ AUTHENTICATION FAILED")
        print(f"[notify]    Gmail: {sender}")
        print(f"[notify]    The App Password is wrong OR 2-Step Verification is OFF.")
        print(f"[notify]    Fix: myaccount.google.com → Security → App Passwords → Generate new one")
        return False
    except smtplib.SMTPRecipientsRefused:
        print(f"[notify] ❌ Recipient refused: {to_email} — check the email address is correct")
        return False
    except smtplib.SMTPException as e:
        print(f"[notify] ❌ SMTP error: {e}")
        return False
    except Exception as e:
        print(f"[notify] ❌ Unexpected error: {e}")
        import traceback; traceback.print_exc()
        return False


def send_social_media_alert(notify_email, kid_name="your child"):
    now = datetime.now().strftime("%I:%M %p")
    return _send(
        notify_email,
        f"Study Tracker Alert - {kid_name} ({now})",
        f"Hello,\n\n{kid_name} has been using social media for more than 15 minutes.\n"
        f"Time: {now}\n\nPlease make sure your kid is studying.\n\n- Study Tracker"
    )


def send_weekly_report(notify_email, stats, kid_name="your child"):
    w0 = (date.today() - timedelta(days=6)).strftime("%d %b")
    w1 = date.today().strftime("%d %b %Y")
    g  = ("Excellent"        if stats.get("avg_score", 0) >= 70 else
          "Average"          if stats.get("avg_score", 0) >= 40 else "Needs Improvement")

    body = (f"Hello,\n\nWeekly Study Report for {kid_name}\n"
            f"Period: {w0} to {w1}\n\n"
            f"  Days tracked        : {stats.get('days_tracked', 0)}/7\n"
            f"  Avg study per day   : {int(stats.get('avg_study', 0))} minutes\n"
            f"  Avg social per day  : {int(stats.get('avg_social', 0))} minutes\n"
            f"  Avg efficiency score: {stats.get('avg_score', 0):.0f}/100 ({g})\n"
            f"  Best day            : {stats.get('best_day', 'N/A')}\n\n"
            f"{'Great week! Keep it up.' if stats.get('avg_score', 0) >= 70 else 'Encourage more study time this week.'}\n\n"
            f"- Study Tracker")

    return _send(notify_email, f"Weekly Study Report - {kid_name} ({w1})", body)


def build_weekly_stats(student_username="default"):
    try:
        from database import get_all_summaries
        import pandas as pd

        rows = get_all_summaries(student_username)
        if not rows:
            return {}

        df     = pd.DataFrame(rows)
        cutoff = (date.today() - timedelta(days=6)).strftime("%Y-%m-%d")
        wdf    = df[df["date"] >= cutoff]

        if wdf.empty:
            return {}

        best = wdf.loc[wdf["efficiency_score"].idxmax()]
        return {
            "avg_study":    wdf["total_study_minutes"].mean(),
            "avg_social":   wdf["total_social_media_minutes"].mean(),
            "avg_score":    wdf["efficiency_score"].mean(),
            "best_day":     best["date"],
            "days_tracked": len(wdf)
        }
    except Exception as e:
        print(f"[notify] stats error: {e}")
        return {}