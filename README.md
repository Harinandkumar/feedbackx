# FeedBackX

**Listen. Analyze. Improve.**

FeedBackX is an AI-assisted customer feedback and complaint management system built with Django. Users submit feedback and track it with a unique ID. Admins review, reply, change status and see charts. AI features (sentiment, summary, priority, reply drafts, insight assistant) help the admin, but **never decide anything on their own**.

## Features

- Two roles: **user** and **admin** (email login, registration, profile, password change and reset)
- Feedback with a unique tracking ID (`FBX-XXXXXXXX`), category, type, 1-5 rating, optional attachment (private storage, permission-checked download)
- Create, view, edit and delete own feedback (edit/delete only while it is still pending)
- Status tracking: pending, in progress, resolved, rejected, with admin replies and in-app notifications
- Admin dashboard with 5 Chart.js charts built from real database data (daily trend, sentiment, category, rating, complaint status)
- Admin feedback management: search, filters, status and priority change, reply, delete, activity log
- AI analytics page, AI reports, and an AI assistant
- Bootstrap 5 UI, Inter font, navy / electric blue / green brand

## AI design (and why it is safe)

| Service | What it does | Safety rule |
|---|---|---|
| Sentiment | positive / negative / neutral + score | stored as a suggestion |
| Priority | low / medium / high / critical | suggestion only; an admin override is never overwritten |
| Summary | short summary + keywords | shown to admin only |
| Reply generator | drafts a polite reply | **draft only**. An admin must edit and click send |
| Improvements | themes and suggestions from many feedbacks | advice only |
| Assistant | answers questions like "which category has most complaints?" | **fixed, predefined ORM aggregations**. The LLM never writes SQL; it only picks an allowed intent |

Other rules: feedback text is treated as untrusted data and wrapped in delimiters inside prompts; model output is parsed as JSON and validated against allowed values; AI never auto-resolves, rejects or deletes; every call is logged in `AIRequestLog`; at most `AI_MAX_RECORDS` records are sent per request.

If `GEMINI_API_KEY` is not set (or the call fails), the app falls back to simple **rule-based** analysis and labels it clearly as a fallback.

## Tech stack

Django 5, Django Template Language, Bootstrap 5, Chart.js, SQLite (dev) / PostgreSQL (production via `DATABASE_URL`), Google Gen AI SDK (`google-genai`), whitenoise, gunicorn.

## Run locally

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # edit values
python manage.py migrate
python manage.py seed_basics  # categories
python manage.py seed_demo    # optional demo data (labelled Demo)
python manage.py createsuperuser
python manage.py runserver
```

## Environment variables

| Name | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | secret key (required in production) |
| `DJANGO_DEBUG` | `True` for dev, `False` in production |
| `DJANGO_ALLOWED_HOSTS` | comma separated hosts |
| `DATABASE_URL` | PostgreSQL URL; SQLite is used when unset |
| `GEMINI_API_KEY` | optional. Enables real Gemini calls |
| `GEMINI_MODEL` | model name (default `gemini-2.5-flash`) |

No secret is stored in the repository.

## Tests

```bash
python manage.py test
```

71 tests cover auth, permissions, feedback CRUD, admin actions, notifications and the AI layer. **All AI calls are mocked**, so no key or network is needed.

## Deployment (Render + Neon)

`render.yaml` and `build.sh` are included. The build runs `collectstatic`, `migrate` and `seed_basics`. Start command: `gunicorn config.wsgi --bind 0.0.0.0:$PORT`.

## Known limits and roadmap

- Render free tier has no persistent disk: uploaded attachments may disappear on redeploy. Roadmap: S3 / Cloudinary storage.
- Email sending uses the console backend by default. Roadmap: SMTP provider.
- Real Gemini output is untested here without a key; the default model name may need updating.
- Roadmap: Hindi language support, CSV export, rate limiting for AI endpoints, async AI jobs, REST API.
