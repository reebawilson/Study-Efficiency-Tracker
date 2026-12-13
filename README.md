# Social Media Usage vs Study Efficiency Tracker

A desktop activity tracker that helps students compare study time with social media use. It samples the active window, groups sessions by activity, and shows daily trends in a Streamlit dashboard.

**B.Tech Computer Science and Engineering · College of Engineering Adoor**

[Quick start](#quick-start) · [Features](#features) · [Scoring](#how-the-score-works) · [Architecture](#system-architecture) · [Privacy](#privacy-and-limitations)

## Quick start

Use a Windows computer with Python 3.11 and Git installed. Run the app on the computer you want to track. The tracker reads the foreground window on the machine running Python.

In Windows Command Prompt, run the following commands. If you already cloned the repository, open Command Prompt in the folder containing `app.py` and start with the virtual environment.

```bat
git clone https://github.com/reebawilson/Study-Efficiency-Tracker.git
cd Study-Efficiency-Tracker
```

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m pip install psutil fpdf2
python -m streamlit run app.py
```

The extra packages support tracker process checks (`psutil`) and PDF export (`fpdf2`). The app initializes its SQLite database on first launch.

1. Open the local URL shown in the terminal, usually [localhost:8501](http://localhost:8501).
2. Select **Login as Student**, register a local account, and sign in.
3. Select **Start Tracker** and switch between a study activity and another application.
4. Return to **Live Dashboard** to review the totals. Select **Stop Tracker** when finished.

## Features

| Portal | What you can do |
| --- | --- |
| Student | Start and stop tracking, compare study and social time, review charts, record focus and mood, and export reports. |
| Parent | Review a linked student's activity log and weekly report, configure email notifications, and send a test email. |
| Admin | View dashboard statistics, manage student and parent accounts, and inspect individual student reports. |

### Reminders and email alerts

The default thresholds in [tracker.py](tracker.py) apply to continuous activity streaks.

| Activity | Default action |
| --- | --- |
| 10 minutes of social media | Show a warning to the student |
| 15 minutes of social media | Attempt to email the linked parent when configured |
| 60 minutes of study | Suggest a break |

To enable email, open **Parent Portal → Settings → Email Configuration**. Enter a Gmail address and an app password, save the settings, and send a test email. Keep the local database private because it stores email configuration.

## How activity is classified

Every three seconds, the tracker checks the foreground application and window title. The `categorise()` function in [tracker.py](tracker.py) applies these rules in order.

1. **YouTube** — Look for educational terms in the title. A title such as *Python Tutorial for Beginners* counts as study. A YouTube title without a matching term counts as social media.
2. **Social media** — Check the application name and title for social media keywords.
3. **Study** — Check the same text for study keywords.
4. **Other** — Record any remaining activity separately.

The first matching rule wins. You can adapt the keyword lists in `tracker.py` to the courses and applications you use.

## How the score works

The daily score starts at **50**. Every three study minutes add one point, and every three social media minutes subtract one point. Each adjustment is capped at 40 points. Other activity has no effect.

```python
study_credit = min(40, study_minutes / 3)
social_penalty = min(40, social_minutes / 3)
score = round(50 + study_credit - social_penalty, 1)
```

| Study | Social media | Calculation | Score |
| ---: | ---: | --- | ---: |
| 90 min | 30 min | 50 + 30 − 10 | 70 |
| 60 min | 60 min | 50 + 20 − 20 | 50 |
| 30 min | 90 min | 50 + 10 − 30 | 30 |
| 180 min | 0 min | 50 + 40 − 0 | 90 |

The formula in [database.py](database.py) produces scores from **10 to 90** on the dashboard's 100-point scale. A score of 70 describes the balance of recorded time. It does not mean the student learned 70% of the material.

## System architecture

```mermaid
flowchart TD
    UI[Streamlit app] --> S[Student portal]
    UI --> P[Parent portal]
    UI --> A[Admin portal]
    S -->|Start or stop| T[Tracker process]
    W[Foreground window] --> T
    T --> C[Keyword classification]
    C -->|Sessions and summaries| DB[(SQLite)]
    C -->|Activity streaks| N[Reminders and email alerts]
    DB --> S
    DB --> P
    DB --> A
```

The tracker runs as a separate process so it can sample activity while the student uses other applications. The portals read saved activity from SQLite. Local JSON files hold session and tracker state.

## Technology stack

| Component | Technology |
| --- | --- |
| Application and dashboards | Python, Streamlit |
| Interface components | HTML, CSS, JavaScript |
| Activity monitoring | PyGetWindow, operating system APIs, psutil |
| Data analysis and charts | pandas, NumPy, Matplotlib |
| Local storage | SQLite, JSON |
| Reports and notifications | fpdf2, CSV, SMTP |

## Project structure and modules

| Path | Responsibility |
| --- | --- |
| [app.py](app.py) | Initializes the database, loads frontend assets, and routes users to their portals |
| [user_portal.py](user_portal.py) | Student dashboard, tracker controls, daily log, analytics, and report export |
| [parent_portal.py](parent_portal.py) | Linked student activity, weekly summaries, and email settings |
| [admin_portal.py](admin_portal.py) | Account management and student reports |
| [tracker.py](tracker.py) | Active window sampling, classification, session timing, and alert thresholds |
| [database.py](database.py) | SQLite tables, account records, activity queries, and score calculations |
| [notify.py](notify.py) | Parent email alerts and weekly report generation |
| [popup_manager.py](popup_manager.py) | Popup management |
| [frontend/css/](frontend/css/) | Stylesheet, including `style.css` |
| [frontend/js/](frontend/js/) | Dashboard scripts, including `dashboard.js` |
| [frontend/templates/](frontend/templates/) | HTML components for metrics, insights, live status, and section headings |
| [requirements.txt](requirements.txt) | Core Python dependencies |

The repository also includes `diagnose.py`, `generate_demo_data.py`, and `clear_data.py`. Review these utilities before using them. Back up existing data before generating demo records or clearing data.

## Privacy and limitations

- Track activity only with the informed consent of the person using the computer. Window titles may reveal browsing activity or document names.
- Keep SQLite databases, session JSON files, process IDs, and credentials out of version control. Use fictional accounts in public screenshots.
- A foreground window cannot establish whether someone is paying attention. Keyword rules can miss educational content or misclassify entertainment.
- Use this academic prototype in a trusted local environment. Review account permissions, credential handling, and session isolation before deploying it for multiple users.

## Future enhancements

- Allow students to correct misclassified sessions and save personal keyword rules.
- Detect idle time and exclude long periods of inactivity from daily totals.
- Let users choose when to receive reminders and what information to share with parents.
- Add automated tests for classification priority, score limits, and sessions that cross midnight.

## Contributors

Developed as a B.Tech CSE mini-project at College of Engineering Adoor, APJ Abdul Kalam Technological University.

- [Reeba Wilson](https://github.com/reebawilson)
- [Richin Dev S](https://github.com/Richindev)
- Rohan A Reji
- Shamil Ahmed E K

<!--
## Screenshots

Add redacted screenshots from a demo account at the paths below, then remove the surrounding HTML comment markers.

![Student dashboard showing study and social media totals](docs/screenshots/student-dashboard.png)
![Analytics showing daily efficiency scores](docs/screenshots/analytics.png)
![Parent portal showing a weekly report](docs/screenshots/parent-report.png)
-->
