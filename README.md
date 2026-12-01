# JosTEL Skill Track: Individual Skill Learning Tracker

A Django web app for students to plan skills, set goals, schedule study tasks and watch progress build up.
Stack: Django, SQLite, HTML/CSS, vanilla JavaScript, Chart.js (loaded from a CDN, so charts need internet).

## Setup

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo      # optional demo data
python manage.py runserver
```

Open http://127.0.0.1:8000/

Demo login (after `seed_demo`): **demo / demo12345**. Re-running `seed_demo` resets the demo user's data.
Or click "Create an account" to register. Optional admin: `python manage.py createsuperuser`, then visit `/admin/`.

## Create a login ID

```bash
python manage.py create_login yourname --email you@example.com   # prompts for a password
```

Or use the "Create an account" page at `/register/`. The demo login is **demo / demo12345** (after `seed_demo`).

## Tests

```bash
python manage.py test
```

Covers registration, login and logout, CRUD for skills, goals and tasks, per-user data isolation,
progress calculations, validation and empty states.

## Features

- **Auth:** register, log in, log out (Django's built-in auth and password hashing).
- **Dashboard:** totals, status counts, overall progress ring, skill progress, status and 7-day activity charts, upcoming tasks, recent activity. All values come from database records.
- **Skills:** add, edit, delete, category, priority (Low/Medium/High), status (Not Started/In Progress/Completed), status filter.
- **Goals:** per-skill goals with target dates, quick progress update, completed and overdue states.
- **Planner:** daily and weekly tasks with deadlines, one-click complete/reopen, pending/completed/all and daily/weekly filters.
- **Progress:** per-skill bars, category chart, goal list, activity history.

## Learning hub

- **Courses:** Python, Linux, Git and CI/CD, Docker, AWS and Kubernetes, each with a description, level, hours and a module roadmap. Content loads automatically on the first `migrate`; run `python manage.py seed_content` to refresh it. Add or edit courses and labs in `/admin/`.
- **Enrolling** in a course adds it to your Skills page. Marking a module or lab step also enrolls you.
- **Roadmap:** ordered modules for every enrolled course, with a tick to mark each one finished.
- **Practical labs:** each lab follows nine sections (problem statement, environment, prerequisites, step-by-step procedure, verified commands with copy buttons, expected result, validation, common errors, troubleshooting). Steps are checkable, notes are saved per user, and a lab completes when every step is ticked.
- **PDF documentation:** download any lab or course as a PDF (ReportLab).
- **Course progress** = (modules finished + labs completed) / (modules + labs).

## How skill progress is calculated

1. Status **Completed** gives 100%.
2. Otherwise, the average progress of the skill's goals.
3. With no goals, the share of linked tasks completed.
4. With neither, 0%.

Overall progress on the dashboard is the average across all skills.

## Structure

```
config/                 project settings and root URLs
tracker/
  models.py             Skill, Goal, Task, Activity, Course, Module, Lab, progress models
  content.py            built-in courses, roadmaps and labs
  pdf.py                PDF generation
  forms.py              validated, per-user forms
  views.py              function and class-based views (all queries filtered by request.user)
  urls.py
  tests.py
  management/commands/seed_demo.py
  templates/            base layout, auth pages, lists, forms
  static/tracker/       css/style.css, js/app.js
```

## Security notes

Every query is filtered by the logged-in user, so other users' records return 404.
All state-changing actions use POST with CSRF tokens. For production, set `DEBUG = False`,
a new `SECRET_KEY`, and `ALLOWED_HOSTS`.
