# CampusPulse — Python MVP

A mobile-first university community platform built with Flask + SQLite.

## Run on macOS

```bash
cd CampusPulse
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 main.py
```

Open: http://127.0.0.1:5000

## Important
This is an MVP/prototype, not a production deployment.

Before real university use:
- Set a strong CAMPUSPULSE_SECRET environment variable.
- Set UNIVERSITY_DOMAIN to your actual university domain.
- Replace automatic email-domain verification with real email/college-ID verification.
- Add CSRF protection, HTTPS, secure cookies, proper file scanning, object storage, moderation services, backups and database migrations.
- Use PostgreSQL instead of SQLite for multi-user production traffic.
- Add real push notifications and WebSockets for true real-time updates.
- Add a real campus map provider and verified campus coordinates.
- Configure an admin account securely rather than using database edits.

## Create an admin
After registering a normal account, run:

```bash
sqlite3 campuspulse.db "UPDATE users SET is_admin=1 WHERE username='YOUR_USERNAME';"
```

Then visit `/admin`.

## Features in this MVP
- Student registration/login
- University-domain verification flag
- Campus feed
- Categories and filters
- Photo uploads
- Anonymous reports
- Useful votes
- Problem solved workflow
- Comments
- Community reports/moderation queue
- Reputation score
- Basic badges
- Live urgent alerts
- Campus location board
- Student profiles
- Admin dashboard
- JSON feed endpoint
