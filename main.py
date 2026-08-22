import os
import sqlite3
import time
import urllib.parse
from functools import wraps
from pathlib import Path

from flask import (
    Flask, request, redirect, url_for, session, flash,
    render_template_string, send_from_directory, jsonify
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = "/tmp/campuspulse.db"
UPLOAD_DIR = Path("/tmp/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("CAMPUSPULSE_SECRET", "change-this-secret-in-production")
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

# Change this to your university domain.
UNIVERSITY_DOMAIN = os.environ.get("UNIVERSITY_DOMAIN", "university.edu")

CATEGORIES = [
    "Mess/Food", "Hostel", "Classes", "Library", "Transport", "Events",
    "Electricity", "Water", "Internet/WiFi", "Security", "Lost & Found",
    "Maintenance", "Crowd/Queue", "Emergency", "General", "Opportunities", "Other"
]
LOCATIONS = [
    "Main Gate", "Main Mess", "Library", "Hostel A", "Hostel B",
    "Academic Block", "Gym", "Parking", "Sports Ground"
]
DEPARTMENTS = ["CSE", "ECE", "ME", "CE", "EE", "BBA", "BCA", "Other"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    name TEXT NOT NULL,
    department TEXT NOT NULL,
    year TEXT NOT NULL,
    is_verified INTEGER DEFAULT 0,
    is_admin INTEGER DEFAULT 0,
    reputation INTEGER DEFAULT 0,
    karma_points INTEGER DEFAULT 20,
    referral_code TEXT UNIQUE,
    referred_by INTEGER,
    created_at INTEGER NOT NULL,
    FOREIGN KEY(referred_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    text TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS marketplace_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    listing_type TEXT NOT NULL DEFAULT 'swap',
    karma_price INTEGER DEFAULT 0,
    image TEXT,
    status TEXT NOT NULL DEFAULT 'available',
    claimed_by INTEGER,
    created_at INTEGER NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id),
    FOREIGN KEY(claimed_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS rescue_food (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    posted_by INTEGER NOT NULL,
    dish_name TEXT NOT NULL,
    quantity TEXT NOT NULL,
    location TEXT NOT NULL,
    pickup_start INTEGER NOT NULL,
    pickup_end INTEGER NOT NULL,
    claimed_by INTEGER,
    created_at INTEGER NOT NULL,
    FOREIGN KEY(posted_by) REFERENCES users(id),
    FOREIGN KEY(claimed_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    category TEXT NOT NULL,
    location TEXT NOT NULL,
    urgency TEXT NOT NULL DEFAULT 'Normal',
    image TEXT,
    anonymous INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'Reported',
    useful_count INTEGER DEFAULT 0,
    solved_count INTEGER DEFAULT 0,
    created_at INTEGER NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS useful_votes (
    post_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY(post_id, user_id),
    FOREIGN KEY(post_id) REFERENCES posts(id),
    FOREIGN KEY(user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    text TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    FOREIGN KEY(post_id) REFERENCES posts(id),
    FOREIGN KEY(user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    UNIQUE(post_id, user_id),
    FOREIGN KEY(post_id) REFERENCES posts(id),
    FOREIGN KEY(user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS support_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'General',
    subject TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Open',
    admin_notes TEXT,
    created_at INTEGER NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id)
);
"""

PAGE = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CampusPulse — Live Campus Life & Community</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root{
  --bg:#f8fafc;
  --card:#ffffff;
  --text:#0f172a;
  --muted:#64748b;
  --line:#e2e8f0;
  --accent:#6366f1;
  --accent2:#4f46e5;
  --accent-light:#eef2ff;
  --danger:#ef4444;
  --danger-light:#fef2f2;
  --ok:#10b981;
  --ok-light:#ecfdf5;
  --radius:16px;
  --radius-sm:10px;
}
*{box-sizing:border-box}
body{
  margin:0;
  background:var(--bg);
  color:var(--text);
  font-family:'Plus Jakarta Sans',-apple-system,BlinkMacSystemFont,sans-serif;
  -webkit-font-smoothing:antialiased;
  overflow-x:hidden;
}
a{color:inherit;text-decoration:none}

/* Top Sticky Header */
.top{
  position:sticky;
  top:0;
  z-index:50;
  background:rgba(255,255,255,0.92);
  backdrop-filter:blur(20px);
  -webkit-backdrop-filter:blur(20px);
  border-bottom:1px solid var(--line);
}
.nav-wrapper{
  max-width:1160px;
  margin:0 auto;
  padding:10px 16px;
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:12px;
}

/* Brand Logo */
.brand{
  display:inline-flex;
  align-items:center;
  gap:9px;
  text-decoration:none;
  font-size:18px;
  font-weight:800;
  color:#0f172a;
  letter-spacing:-0.4px;
  flex-shrink:0;
}
.brand-badge{
  width:34px;
  height:34px;
  background:linear-gradient(135deg,#6366f1 0%,#4f46e5 100%);
  border-radius:10px;
  display:flex;
  align-items:center;
  justify-content:center;
  color:#ffffff;
  box-shadow:0 3px 10px rgba(99,102,241,0.32);
  transition:transform 0.2s ease;
}
.brand:hover .brand-badge{transform:scale(1.05)}
.pulse-text{color:var(--accent)}

/* Nav Menu (Laptops / Desktops) */
.nav-menu{
  display:flex;
  align-items:center;
  gap:2px;
  flex-wrap:nowrap;
}
.nav-item{
  padding:7px 9px;
  border-radius:8px;
  font-size:13px;
  font-weight:600;
  color:#475569;
  text-decoration:none;
  transition:all 0.15s ease;
  white-space:nowrap;
}
.nav-item:hover{
  background:#f1f5f9;
  color:#0f172a;
}

/* Nav Actions */
.nav-actions{
  display:flex;
  align-items:center;
  gap:8px;
  flex-shrink:0;
}
.btn-create-post{
  display:inline-flex;
  align-items:center;
  gap:6px;
  background:linear-gradient(135deg,#6366f1 0%,#4f46e5 100%) !important;
  color:#ffffff !important;
  font-weight:600 !important;
  font-size:13.5px;
  padding:8px 14px !important;
  border-radius:10px !important;
  border:none;
  box-shadow:0 2px 10px rgba(99,102,241,0.35);
  text-decoration:none !important;
  cursor:pointer;
  transition:all 0.2s cubic-bezier(0.16,1,0.3,1);
  white-space:nowrap;
}
.btn-create-post:hover{
  background:linear-gradient(135deg,#4f46e5 0%,#4338ca 100%) !important;
  color:#ffffff !important;
  transform:translateY(-1px);
  box-shadow:0 4px 14px rgba(99,102,241,0.45);
}
.btn-auth{
  padding:7px 12px;
  border-radius:8px;
  font-size:13px;
  font-weight:600;
  color:#334155;
  background:#f1f5f9;
  text-decoration:none;
  transition:all 0.15s ease;
  white-space:nowrap;
}
.btn-auth:hover{
  background:#e2e8f0;
  color:#0f172a;
}
.btn-auth-subtle{
  padding:7px 8px;
  font-size:13px;
  color:#64748b;
  text-decoration:none;
  white-space:nowrap;
}
.btn-auth-subtle:hover{color:var(--danger)}

/* Buttons */
.btn{
  display:inline-flex;
  align-items:center;
  justify-content:center;
  gap:6px;
  border:0;
  background:#f1f5f9;
  color:#334155;
  padding:9px 15px;
  border-radius:10px;
  cursor:pointer;
  font-size:14px;
  font-weight:600;
  font-family:inherit;
  text-decoration:none;
  transition:all 0.15s ease;
  touch-action:manipulation;
}
.btn:hover{background:#e2e8f0;color:#0f172a}
.primary, .btn.primary, button.primary, a.btn.primary{
  background:linear-gradient(135deg,#6366f1 0%,#4f46e5 100%) !important;
  color:#ffffff !important;
  font-weight:600;
  border:none;
  box-shadow:0 2px 8px rgba(99,102,241,0.28);
}
.primary:hover, .btn.primary:hover, button.primary:hover, a.btn.primary:hover{
  background:linear-gradient(135deg,#4f46e5 0%,#4338ca 100%) !important;
  color:#ffffff !important;
  transform:translateY(-1px);
  box-shadow:0 4px 12px rgba(99,102,241,0.38);
}
.danger{color:var(--danger)!important}
.btn.danger{background:#fee2e2;color:#b91c1c!important}
.btn.danger:hover{background:#fecaca}
.success{color:var(--ok)!important}

/* Containers & Layout Grid */
.container{
  max-width:1100px;
  margin:20px auto;
  padding:0 16px;
}
.grid{
  display:grid;
  grid-template-columns:minmax(0,1fr) 310px;
  gap:20px;
  align-items:start;
}
.card{
  background:var(--card);
  border:1px solid var(--line);
  border-radius:var(--radius);
  padding:18px;
  margin-bottom:16px;
  box-shadow:0 1px 3px rgba(0,0,0,0.03),0 1px 2px rgba(0,0,0,0.02);
  word-break:break-word;
}
.hero{
  padding:22px 20px;
  background:linear-gradient(135deg,#ffffff 0%,#f5f7ff 100%);
  border:1px solid #e0e7ff;
}
h1,h2,h3{margin:0 0 8px;font-weight:700;letter-spacing:-0.3px}
h1{font-size:clamp(20px, 4vw, 25px)}
h2{font-size:clamp(17px, 3vw, 20px)}
h3{font-size:16px}
.muted{color:var(--muted);font-size:14px;line-height:1.45}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.space{justify-content:space-between}

/* Forms & Inputs (Optimized for Mobile/Touch) */
input,textarea,select{
  width:100%;
  border:1.5px solid var(--line);
  border-radius:10px;
  padding:11px 13px;
  font:inherit;
  font-size:15px;
  background:#fff;
  color:var(--text);
  margin-top:6px;
  margin-bottom:14px;
  transition:all 0.15s ease;
  -webkit-appearance:none;
}
@media(max-width:768px){
  input,textarea,select{font-size:16px} /* Prevents iOS Safari auto-zoom */
}
input:focus,textarea:focus,select:focus{
  outline:none;
  border-color:var(--accent);
  box-shadow:0 0 0 3px rgba(99,102,241,0.15);
}
textarea{min-height:105px;resize:vertical}
label{font-size:13.5px;font-weight:600;color:#334155}

/* Pills & Tags */
.pill{
  display:inline-flex;
  align-items:center;
  background:var(--accent-light);
  color:#4338ca;
  border-radius:999px;
  padding:4px 10px;
  font-size:12px;
  font-weight:700;
}
.urgent{background:#fff1f2;color:#be123c}
.status{background:#ecfdf5;color:#047857}
.badge-open{background:#fef3c7;color:#92400e}
.badge-progress{background:#dbeafe;color:#1e40af}
.badge-resolved{background:#d1fae5;color:#065f46}

.postimg{width:100%;max-height:420px;object-fit:cover;border-radius:14px;margin:10px 0}
.actions{display:flex;gap:8px;border-top:1px solid var(--line);margin-top:14px;padding-top:12px;flex-wrap:wrap}
.flash{padding:12px 16px;border-radius:12px;background:var(--accent-light);color:#3730a3;font-weight:500;margin-bottom:16px;border:1px solid #c7d2fe}
.small{font-size:12.5px}
.metric{font-size:28px;font-weight:800;letter-spacing:-0.5px}
.metric-card{flex:1;min-width:110px}
.rank{display:flex;align-items:center;justify-content:space-between;padding:10px 0;border-bottom:1px solid var(--line)}
.rank:last-child{border-bottom:none}
.comment{padding:10px 0;border-bottom:1px solid var(--line)}
.avatar{width:38px;height:38px;border-radius:50%;background:var(--accent-light);display:grid;place-items:center;font-weight:800;color:#4338ca;flex-shrink:0}
.empty{text-align:center;padding:32px 16px;color:var(--muted)}

/* Chatbot Styles */
.chat-container{display:flex;flex-direction:column;height:520px;max-height:75vh;background:var(--card);border:1px solid var(--line);border-radius:18px;overflow:hidden}
.chat-messages{flex:1;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:12px}
.chat-bubble{max-width:85%;padding:11px 14px;border-radius:16px;line-height:1.45;font-size:14px}
.chat-bot{align-self:flex-start;background:#f0efff;color:#1e1b4b;border-bottom-left-radius:4px}
.chat-user{align-self:flex-end;background:var(--accent);color:#fff;border-bottom-right-radius:4px}
.chat-form{display:flex;gap:8px;padding:12px 14px;border-top:1px solid var(--line);background:#fff}
.chat-form input{margin:0;flex:1}
.chat-chips{display:flex;gap:6px;flex-wrap:nowrap;overflow-x:auto;padding:0 14px 10px;-webkit-overflow-scrolling:touch}
.chat-chips::-webkit-scrollbar{display:none}
.chat-chip{font-size:12px;background:#eef0ff;color:#4338ca;padding:6px 12px;border-radius:999px;border:1px solid #c7d2fe;cursor:pointer;white-space:nowrap;flex-shrink:0}
.chat-chip:hover{background:#e0e7ff}

/* FAQ Accordion */
.faq-item{border-bottom:1px solid var(--line);padding:12px 0}
.faq-item:last-child{border-bottom:none}
.faq-q{font-weight:600;display:flex;justify-content:space-between;align-items:center;cursor:pointer}
.faq-a{margin-top:6px;font-size:13.5px;color:var(--muted);line-height:1.5}

/* Responsive Media Queries (Laptops, Tablets & Phones) */
.bottom{display:none}

/* Medium Laptops & Tablets (900px - 1080px) */
@media(max-width:1080px){
  .nav-item{font-size:12.5px;padding:6px 7px}
  .grid{grid-template-columns:minmax(0,1fr) 280px;gap:16px}
}

/* Tablets (768px - 900px) */
@media(max-width:900px){
  .nav-menu{gap:1px}
  .nav-item{font-size:12px;padding:5px 6px}
  .nav-item span.emoji{display:none}
  .grid{grid-template-columns:1fr;gap:16px}
}

/* Mobile Phones (<768px) */
@media(max-width:768px){
  .nav-menu{display:none}
  .nav-wrapper{padding:8px 12px}
  .brand{font-size:17px}
  .brand-badge{width:30px;height:30px}
  .btn-create-post{padding:6px 12px!important;font-size:12.5px}
  .grid{grid-template-columns:1fr;gap:14px}
  .container{margin:12px auto;padding:0 12px;padding-bottom:80px}
  .card{padding:14px;border-radius:14px;margin-bottom:12px}
  .hero{padding:16px 14px}
  
  /* Stack row elements cleanly */
  .row.space{flex-direction:column;align-items:flex-start;gap:10px}
  .row.space > div, .row.space > a, .row.space > span{width:auto}
  
  /* Mobile Sticky Bottom Tab Bar */
  .bottom{
    display:flex;
    position:fixed;
    bottom:0;
    left:0;
    right:0;
    background:rgba(255,255,255,0.96);
    backdrop-filter:blur(20px);
    -webkit-backdrop-filter:blur(20px);
    border-top:1px solid var(--line);
    z-index:60;
    justify-content:space-around;
    align-items:center;
    padding:6px 2px calc(6px + env(safe-area-inset-bottom, 0px));
    box-shadow:0 -2px 12px rgba(0,0,0,0.06);
  }
  .bottom a{
    font-size:11px;
    font-weight:600;
    text-align:center;
    color:#64748b;
    padding:4px 6px;
    border-radius:8px;
    display:flex;
    flex-direction:column;
    align-items:center;
    gap:2px;
    flex:1;
    min-width:0;
  }
  .bottom a:active{
    background:#eef2ff;
    color:var(--accent);
  }
  .bottom a .tab-icon{
    font-size:17px;
    line-height:1;
  }
}
</style>
</head>
<body>
<header class="top">
  <div class="nav-wrapper">
    <a class="brand" href="{{url_for('home')}}">
      <div class="brand-badge">
        <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
          <path d="M22 12h-4l-3 9L9 3l-3 9H2"/>
        </svg>
      </div>
      <span>Campus<span class="pulse-text">Pulse</span></span>
    </a>

    <nav class="nav-menu">
      <a class="nav-item" href="{{url_for('home')}}">Home</a>
      <a class="nav-item" href="{{url_for('campus')}}">📍 Campus</a>
      <a class="nav-item" href="{{url_for('messmeter')}}">🍽 Mess</a>
      <a class="nav-item" href="{{url_for('marketplace')}}">🔁 Market</a>
      <a class="nav-item" href="{{url_for('rescue')}}">♻️ Rescue</a>
      <a class="nav-item" href="{{url_for('rankings')}}">🏆 Ranks</a>
      <a class="nav-item" href="{{url_for('chatbot')}}">🤖 Assistant</a>
      <a class="nav-item" href="{{url_for('support')}}">💬 Support</a>
    </nav>

    <div class="nav-actions">
      <a href="{{url_for('new_post')}}" class="btn-create-post">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>
        <span>Post</span>
      </a>
      {% if me %}
        {% if me.is_admin %}<a class="btn-auth-subtle" href="{{url_for('admin')}}" style="color:var(--accent);font-weight:700;">Admin</a>{% endif %}
        <a class="btn-auth" href="{{url_for('profile')}}">Profile</a>
        <a class="btn-auth-subtle" href="{{url_for('logout')}}">Logout</a>
      {% else %}
        <a class="btn-auth" href="{{url_for('login')}}">Login</a>
      {% endif %}
    </div>
  </div>
</header>
<div class="container">
{% with messages=get_flashed_messages() %}{% for m in messages %}<div class="flash">{{m}}</div>{% endfor %}{% endwith %}
{{content|safe}}
</div>
<div class="bottom">
  <a href="{{url_for('home')}}"><span class="tab-icon">🏠</span><span>Home</span></a>
  <a href="{{url_for('campus')}}"><span class="tab-icon">📍</span><span>Campus</span></a>
  <a href="{{url_for('new_post')}}"><span class="tab-icon">➕</span><span>Post</span></a>
  <a href="{{url_for('rankings')}}"><span class="tab-icon">🏆</span><span>Ranks</span></a>
  <a href="{{url_for('chatbot')}}"><span class="tab-icon">🤖</span><span>Bot</span></a>
  <a href="{{url_for('support')}}"><span class="tab-icon">💬</span><span>Support</span></a>
</div>
</body></html>
"""

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db():
    conn = db()
    conn.executescript(SCHEMA)
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
    if "karma_points" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN karma_points INTEGER DEFAULT 20")
    if "referral_code" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN referral_code TEXT")
    if "referred_by" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN referred_by INTEGER")
    conn.commit()

    # Backfill referral codes for any existing users without a referral code
    users_no_code = conn.execute("SELECT id, username FROM users WHERE referral_code IS NULL OR referral_code=''").fetchall()
    for u in users_no_code:
        clean_user = "".join(c for c in u["username"] if c.isalnum()).upper()[:4] or "CAMP"
        code = f"CP-{clean_user}{u['id']:02d}"
        conn.execute("UPDATE users SET referral_code=? WHERE id=?", (code, u["id"]))
    conn.commit()
    conn.close()

# Initialize DB tables on startup (required for serverless/Vercel WSGI loaders)
init_db()

def current_user():
    if not session.get("user_id"):
        return None
    conn = db()
    u = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    conn.close()
    return u

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("Please log in first.")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        u = current_user()
        if not u or not u["is_admin"]:
            flash("Admin access required.")
            return redirect(url_for("home"))
        return fn(*args, **kwargs)
    return wrapper

def reputation(conn, user_id, amount):
    conn.execute("UPDATE users SET reputation=MAX(0,reputation+?) WHERE id=?", (amount, user_id))

def karma(conn, user_id, amount):
    conn.execute("UPDATE users SET karma_points=MAX(0,karma_points+?) WHERE id=?", (amount, user_id))

def mess_meter_score(conn):
    """A live 1-10 trust score for the mess, built from recent Mess/Food posts.
    Urgent food-safety reports hurt the score more than routine complaints;
    resolved reports partially recover it."""
    cutoff = int(time.time()) - 24 * 3600
    rows = conn.execute(
        """SELECT urgency, status FROM posts
           WHERE category='Mess/Food' AND created_at>=? ORDER BY created_at DESC""",
        (cutoff,),
    ).fetchall()
    score = 10.0
    for r in rows:
        penalty = 2.0 if r["urgency"] == "Urgent" else 0.5
        if r["status"] == "Resolved":
            penalty *= 0.4
        score -= penalty
    score = max(1.0, min(10.0, score))
    if score >= 8:
        label, color = "Looking good", "status"
    elif score >= 5:
        label, color = "Some complaints", "pill"
    else:
        label, color = "Multiple reports", "urgent"
    recent = conn.execute(
        """SELECT p.*, u.name FROM posts p JOIN users u ON u.id=p.user_id
           WHERE p.category='Mess/Food' ORDER BY p.created_at DESC LIMIT 5"""
    ).fetchall()
    return {"score": round(score, 1), "label": label, "color": color, "recent": recent, "count": len(rows)}

def notify(conn, user_id, text):
    conn.execute("INSERT INTO notifications(user_id,text,created_at) VALUES(?,?,?)",
                 (user_id, text, int(time.time())))

@app.context_processor
def globals():
    return {"me": current_user(), "categories": CATEGORIES, "locations": LOCATIONS, "departments": DEPARTMENTS}

@app.route("/")
def home():
    category = request.args.get("category", "")
    sort = request.args.get("sort", "latest")
    conn = db()
    where, args = ["1=1"], []
    if category:
        where.append("p.category=?"); args.append(category)
    if sort == "useful":
        order = "p.useful_count DESC, p.created_at DESC"
    elif sort == "urgent":
        where.append("p.urgency='Urgent'")
        order = "p.created_at DESC"
    elif sort == "unresolved":
        where.append("p.status!='Resolved'")
        order = "p.created_at DESC"
    else:
        order = "p.created_at DESC"
    posts = conn.execute(f"""
      SELECT p.*, u.username, u.name FROM posts p JOIN users u ON u.id=p.user_id
      WHERE {' AND '.join(where)} ORDER BY {order} LIMIT 80
    """, args).fetchall()
    ranks = conn.execute("SELECT username,name,reputation FROM users ORDER BY reputation DESC LIMIT 5").fetchall()
    alerts = conn.execute("""SELECT * FROM posts WHERE urgency='Urgent' AND status!='Resolved'
                             ORDER BY created_at DESC LIMIT 4""").fetchall()
    mm = mess_meter_score(conn)
    conn.close()

    cards = ""
    for p in posts:
        who = "Anonymous Student" if p["anonymous"] else p["name"]
        img = f'<img class="postimg" src="{url_for("uploads", filename=p["image"])}">' if p["image"] else ""
        solved = '<span class="pill status">✓ Resolved</span>' if p["status"]=="Resolved" else f'<span class="pill">{p["status"]}</span>'
        urg = '<span class="pill urgent">URGENT</span>' if p["urgency"]=="Urgent" else ""
        cards += f"""
        <article class="card">
          <div class="row space"><div class="row"><div class="avatar">{who[0].upper()}</div>
          <div><b>{who}</b><div class="muted">{time_ago(p["created_at"])}</div></div></div>
          <div>{urg} {solved}</div></div>
          <div class="row" style="margin-top:10px"><span class="pill">{p["category"]}</span><span class="muted">📍 {p["location"]}</span></div>
          <h3 style="margin-top:12px">{esc(p["title"])}</h3>
          <div>{esc(p["description"])}</div>{img}
          <div class="actions">
            <form method="post" action="{url_for('useful',post_id=p['id'])}"><button class="btn">👍 Useful ({p["useful_count"]})</button></form>
            <a class="btn" href="{url_for('post_detail',post_id=p['id'])}">💬 Comments</a>
            <form method="post" action="{url_for('solve',post_id=p['id'])}"><button class="btn">✓ Problem solved ({p["solved_count"]})</button></form>
            <form method="post" action="{url_for('report_post',post_id=p['id'])}"><button class="btn danger">Report</button></form>
          </div>
        </article>
        """
    if not cards: cards = '<div class="card empty">No posts yet. Be the first person to help your campus.</div>'

    alert_html = "".join(f'<div class="rank"><span>🚨 {esc(a["title"])}</span><span class="small">{a["location"]}</span></div>' for a in alerts)
    rank_html = "".join(f'<div class="rank"><span>#{i+1} {esc(r["name"])}</span><b>{r["reputation"]}</b></div>' for i,r in enumerate(ranks))
    content = f"""
    <section class="card hero">
      <div class="row space"><div><h1>Make campus smarter.</h1><p class="muted">See a problem → Report it → Help others → Get recognized.</p></div>
      <a href="{url_for('new_post')}" class="btn primary">＋ Report / Share</a></div>
    </section>
    <div class="grid"><main>
      <div class="card"><form method="get" class="row">
        <select name="sort" style="flex:1"><option value="latest">Latest</option><option value="useful">Most useful</option><option value="urgent">Urgent</option><option value="unresolved">Unresolved</option></select>
        <select name="category" style="flex:1"><option value="">All categories</option>{''.join(f'<option>{esc(c)}</option>' for c in CATEGORIES)}</select>
        <button class="btn primary">Filter</button>
      </form></div>
      {cards}
    </main>
    <aside class="side">
      <div class="card"><h3>🍽 Mess meter</h3><div class="row space">
      <div class="metric">{mm["score"]}<span style="font-size:14px">/10</span></div><span class="pill {mm["color"]}">{mm["label"]}</span></div>
      <a class="btn" style="width:100%;display:block;text-align:center;margin-top:8px" href="{url_for('messmeter')}">View details →</a></div>
      <div class="card"><h3>🚨 Live alerts</h3>{alert_html or '<div class="muted">No urgent alerts.</div>'}</div>
      <div class="card"><h3>🏆 Top contributors</h3>{rank_html or '<div class="muted">No contributors yet.</div>'}</div>
      <div class="card"><h3>Campus principle</h3><b>USEFULNESS > VIRALITY</b><p class="muted">Quality contributions matter more than posting frequency.</p></div>
    </aside></div>
    """
    return render_template_string(PAGE, content=content)

@app.route("/register", methods=["GET","POST"])
def register():
    ref_param = request.args.get("ref", "").strip().upper()
    if request.method == "POST":
        name = request.form["name"].strip()
        username = request.form["username"].strip().lower()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        department = request.form["department"]
        year = request.form["year"]
        referral_code_input = request.form.get("referral_code", "").strip().upper()

        if not all([name, username, email, password]):
            flash("Fill every required field.")
            return redirect(url_for("register", ref=referral_code_input))

        verified = int(email.endswith("@" + UNIVERSITY_DOMAIN))
        conn = db()

        # Check if a valid referral code was provided
        referrer = None
        if referral_code_input:
            referrer = conn.execute(
                "SELECT id, name, username, referral_code FROM users WHERE UPPER(referral_code)=? OR UPPER(username)=?",
                (referral_code_input, referral_code_input)
            ).fetchone()

        # Determine starting karma and reputation based on referral bonus
        starting_karma = 30 if referrer else 20  # +10 Welcome Bonus for using referral
        starting_rep = 15 if referrer else 10    # +5 Bonus Reputation
        referred_by_id = referrer["id"] if referrer else None

        try:
            cur = conn.execute(
                """INSERT INTO users(username, email, password_hash, name, department, year, is_verified, karma_points, reputation, referred_by, created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (username, email, generate_password_hash(password), name, department, year, verified, starting_karma, starting_rep, referred_by_id, int(time.time()))
            )
            new_uid = cur.lastrowid
            # Assign personal referral code
            clean_user = "".join(c for c in username if c.isalnum()).upper()[:4] or "CAMP"
            my_ref_code = f"CP-{clean_user}{new_uid:02d}"
            conn.execute("UPDATE users SET referral_code=? WHERE id=?", (my_ref_code, new_uid))

            # Reward the referrer with +15 Karma points and +5 Reputation
            if referrer:
                conn.execute(
                    "UPDATE users SET karma_points = karma_points + 15, reputation = reputation + 5 WHERE id = ?",
                    (referrer["id"],)
                )
                notify(conn, referrer["id"], f"🎉 {name} joined CampusPulse using your invite code! You earned +15 Karma points & +5 Reputation.")

            conn.commit()
        except sqlite3.IntegrityError:
            conn.close()
            flash("Username or email already exists.")
            return redirect(url_for("register", ref=referral_code_input))

        conn.close()

        if referrer:
            flash(f"🎉 Account created! Applied referral code from {referrer['name']} (+10 Bonus Karma Points added).")
        else:
            flash("Account created! Welcome to CampusPulse.")
        return redirect(url_for("login"))

    content = f"""
    <div class="card" style="max-width:560px;margin:auto">
      <div class="row space">
        <h2>Join CampusPulse</h2>
        {f'<span class="pill status" style="font-weight:700;">🎁 Referral Bonus: +10 Karma</span>' if ref_param else ''}
      </div>
      <p class="muted">Use your university email for verification.</p>
      <form method="post">
        <label>Name *</label>
        <input name="name" placeholder="Alex Rivers" required>
        
        <label>Username *</label>
        <input name="username" placeholder="alex_rivers" required pattern="[A-Za-z0-9_.-]+">
        
        <label>University email *</label>
        <input type="email" name="email" placeholder="student@{UNIVERSITY_DOMAIN}" required>
        
        <label>Password *</label>
        <input type="password" name="password" placeholder="••••••••" required minlength="6">
        
        <div class="row" style="gap:12px;">
          <div style="flex:1;">
            <label>Department *</label>
            <select name="department">{''.join(f'<option>{d}</option>' for d in DEPARTMENTS)}</select>
          </div>
          <div style="flex:1;">
            <label>Year *</label>
            <select name="year"><option>1st</option><option>2nd</option><option>3rd</option><option>4th</option><option>PG</option></select>
          </div>
        </div>

        <label>Referral Code <span class="muted" style="font-weight:400;">(Optional — enter a friend's code for +10 bonus Karma!)</span></label>
        <input name="referral_code" value="{esc(ref_param)}" placeholder="e.g. CP-JOHN01" style="font-weight:600;letter-spacing:0.5px;">

        <button class="btn primary" style="width:100%;margin-top:8px;padding:12px;">Create account & Claim Karma</button>
      </form>
    </div>
    """
    return render_template_string(PAGE, content=content)

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        identifier=request.form["identifier"].strip().lower(); password=request.form["password"]
        conn=db(); u=conn.execute("SELECT * FROM users WHERE username=? OR email=?", (identifier,identifier)).fetchone(); conn.close()
        if not u or not check_password_hash(u["password_hash"],password):
            flash("Invalid login."); return redirect(url_for("login"))
        session["user_id"]=u["id"]; return redirect(url_for("home"))
    content='<div class="card" style="max-width:500px;margin:auto"><h2>Welcome back</h2><form method="post"><label>Username or email</label><input name="identifier" required><label>Password</label><input type="password" name="password" required><button class="btn primary" style="width:100%">Login</button></form><p class="muted">New here? <a href="/register" style="color:#5146d8">Create account</a></p></div>'
    return render_template_string(PAGE, content=content)

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("home"))

@app.route("/post/new", methods=["GET","POST"])
@login_required
def new_post():
    if request.method=="POST":
        title=request.form["title"].strip(); description=request.form["description"].strip()
        category=request.form["category"]; location=request.form["location"]; urgency=request.form["urgency"]
        anonymous=1 if request.form.get("anonymous") else 0
        if not title or not description: flash("Title and description are required."); return redirect(url_for("new_post"))
        image_file=request.files.get("image"); filename=None
        if image_file and image_file.filename:
            ext=Path(secure_filename(image_file.filename)).suffix.lower()
            if ext not in {".jpg",".jpeg",".png",".webp",".gif"}:
                flash("Only image files are allowed."); return redirect(url_for("new_post"))
            filename=f"{int(time.time())}_{secure_filename(image_file.filename)}"
            image_file.save(UPLOAD_DIR/filename)
        conn=db()
        conn.execute("""INSERT INTO posts(user_id,title,description,category,location,urgency,image,anonymous,created_at)
                        VALUES(?,?,?,?,?,?,?,?,?)""",
                     (session["user_id"],title,description,category,location,urgency,filename,anonymous,int(time.time())))
        reputation(conn,session["user_id"],5)
        conn.commit(); conn.close()
        flash("Posted! Your contribution is now visible to campus.")
        return redirect(url_for("home"))
    content=f"""
    <div class="card" style="max-width:650px;margin:auto"><h2>＋ Create campus post</h2><p class="muted">Post useful information in under 20 seconds.</p>
    <form method="post" enctype="multipart/form-data">
    <label>Title</label><input name="title" placeholder="e.g. Main Mess is extremely crowded" required>
    <label>Description</label><textarea name="description" placeholder="Tell students what they need to know..." required></textarea>
    <label>Category</label><select name="category">{''.join(f'<option>{esc(c)}</option>' for c in CATEGORIES)}</select>
    <label>Campus location</label><select name="location">{''.join(f'<option>{esc(l)}</option>' for l in LOCATIONS)}</select>
    <label>Urgency</label><select name="urgency"><option>Normal</option><option>Urgent</option></select>
    <label>Photo (optional)</label><input type="file" name="image" accept="image/*">
    <div class="row"><input type="checkbox" id="anonymous" name="anonymous" style="width:auto"><label for="anonymous">Post anonymously</label></div>
    <button class="btn primary" style="width:100%">Publish to CampusPulse</button></form></div>"""
    return render_template_string(PAGE, content=content)

@app.route("/uploads/<path:filename>")
def uploads(filename):
    return send_from_directory(UPLOAD_DIR, filename)

@app.route("/post/<int:post_id>")
def post_detail(post_id):
    conn=db(); p=conn.execute("SELECT p.*,u.name,u.username FROM posts p JOIN users u ON u.id=p.user_id WHERE p.id=?", (post_id,)).fetchone()
    comments=conn.execute("""SELECT c.*,u.name FROM comments c JOIN users u ON u.id=c.user_id
                             WHERE c.post_id=? ORDER BY c.created_at ASC""",(post_id,)).fetchall(); conn.close()
    if not p: return "Post not found",404
    comments_html="".join(f'<div class="comment"><b>{esc(c["name"])}</b><div>{esc(c["text"])}</div></div>' for c in comments)
    img=f'<img class="postimg" src="{url_for("uploads",filename=p["image"])}">' if p["image"] else ""
    who="Anonymous Student" if p["anonymous"] else p["name"]
    content=f"""<article class="card"><div class="row space"><h2>{esc(p["title"])}</h2><span class="pill">{p["category"]}</span></div>
    <p class="muted">📍 {p["location"]} · {time_ago(p["created_at"])}</p><p>{esc(p["description"])}</p>{img}
    <div class="actions"><b>👍 {p["useful_count"]} useful</b><b>✓ {p["solved_count"]} solved</b></div></article>
    <div class="card"><h3>💬 Comments</h3>{comments_html or '<p class="muted">Be the first to comment.</p>'}
    {'<form method="post" action="'+url_for("comment",post_id=post_id)+'"><textarea name="text" placeholder="Add something useful..." required></textarea><button class="btn primary">Comment</button></form>' if current_user() else '<p class="muted">Log in to comment.</p>'}</div>"""
    return render_template_string(PAGE, content=content)

@app.post("/post/<int:post_id>/useful")
@login_required
def useful(post_id):
    conn=db()
    try:
        conn.execute("INSERT INTO useful_votes(post_id,user_id) VALUES(?,?)",(post_id,session["user_id"]))
        conn.execute("UPDATE posts SET useful_count=useful_count+1 WHERE id=?",(post_id,))
        owner=conn.execute("SELECT user_id FROM posts WHERE id=?",(post_id,)).fetchone()
        if owner and owner["user_id"] != session["user_id"]:
            reputation(conn,owner["user_id"],2); notify(conn,owner["user_id"],"Someone found your post useful 👍")
        reputation(conn,session["user_id"],1); conn.commit()
    except sqlite3.IntegrityError:
        flash("You already marked this useful.")
    conn.close(); return redirect(request.referrer or url_for("home"))

@app.post("/post/<int:post_id>/solve")
@login_required
def solve(post_id):
    conn=db(); p=conn.execute("SELECT user_id,status FROM posts WHERE id=?",(post_id,)).fetchone()
    if p:
        conn.execute("UPDATE posts SET solved_count=solved_count+1,status='Resolved' WHERE id=?",(post_id,))
        reputation(conn,p["user_id"],5); notify(conn,p["user_id"],"Your report was marked as solved ✓")
        conn.commit()
    conn.close(); return redirect(request.referrer or url_for("home"))

@app.post("/post/<int:post_id>/comment")
@login_required
def comment(post_id):
    text=request.form["text"].strip()
    if text:
        conn=db(); conn.execute("INSERT INTO comments(post_id,user_id,text,created_at) VALUES(?,?,?,?)",(post_id,session["user_id"],text,int(time.time())))
        p=conn.execute("SELECT user_id FROM posts WHERE id=?",(post_id,)).fetchone()
        if p and p["user_id"]!=session["user_id"]: notify(conn,p["user_id"],"Someone commented on your post 💬")
        reputation(conn,session["user_id"],1); conn.commit(); conn.close()
    return redirect(url_for("post_detail",post_id=post_id))

@app.post("/post/<int:post_id>/report")
@login_required
def report_post(post_id):
    conn=db()
    try:
        conn.execute("INSERT INTO reports(post_id,user_id,reason,created_at) VALUES(?,?,?,?)",(post_id,session["user_id"],"Community report",int(time.time())))
        conn.commit(); flash("Thanks. The post has been sent for moderation.")
    except sqlite3.IntegrityError: flash("You already reported this post.")
    conn.close(); return redirect(request.referrer or url_for("home"))

@app.route("/campus")
def campus():
    conn=db()
    rows=conn.execute("""SELECT location,COUNT(*) count,SUM(CASE WHEN status!='Resolved' THEN 1 ELSE 0 END) active
                        FROM posts GROUP BY location ORDER BY active DESC""").fetchall()
    conn.close()
    loc_html="".join(f'<div class="card"><div class="row space"><h3>📍 {esc(r["location"])}</h3><span class="pill">{r["active"]} active</span></div><p class="muted">{r["count"]} total reports</p><a class="btn" href="/?category=">View campus feed →</a></div>' for r in rows)
    content=f"""<div class="card hero"><h1>📍 Live Campus</h1><p class="muted">A lightweight campus situation board. Connect this MVP to your university's real map later.</p></div>
    <div class="grid"><main>{loc_html or '<div class="card empty">No location reports yet.</div>'}</main><aside class="side"><div class="card"><h3>How it works</h3><p class="muted">Students report problems by campus area. Resolved issues automatically drop out of the active count.</p></div></aside></div>"""
    return render_template_string(PAGE, content=content)

@app.route("/alerts")
def alerts():
    conn=db(); rows=conn.execute("SELECT * FROM posts WHERE urgency='Urgent' AND status!='Resolved' ORDER BY created_at DESC").fetchall(); conn.close()
    html="".join(f'<div class="card"><span class="pill urgent">🚨 URGENT</span><h2>{esc(r["title"])}</h2><p>📍 {esc(r["location"])}</p><p>{esc(r["description"])}</p><a class="btn primary" href="/post/{r["id"]}">Open alert</a></div>' for r in rows)
    return render_template_string(PAGE, content=f"<h1>🔔 Live alerts</h1><p class='muted'>Only unresolved urgent posts appear here.</p>{html or '<div class=\"card empty\">No active urgent alerts.</div>'}")

@app.route("/messmeter")
def messmeter():
    conn = db()
    m = mess_meter_score(conn)
    conn.close()
    recent_html = "".join(
        f'''<div class="card"><div class="row space"><b>{esc(r["name"])}</b>
        <span class="pill {"urgent" if r["urgency"]=="Urgent" else ""}">{r["urgency"]}</span></div>
        <p class="muted">{time_ago(r["created_at"])} · {r["status"]}</p>
        <p>{esc(r["title"])}</p></div>'''
        for r in m["recent"]
    )
    content = f"""
    <div class="card hero"><h1>🍽 Mess meter</h1>
    <p class="muted">A live trust score built from the last 24 hours of Mess/Food reports. Check it before you walk over.</p></div>
    <div class="grid"><main>
      <div class="card" style="text-align:center"><div class="metric" style="font-size:56px">{m["score"]}<span style="font-size:20px">/10</span></div>
      <span class="pill {m["color"]}">{m["label"]}</span><p class="muted" style="margin-top:10px">{m["count"]} mess reports in the last 24 hours</p></div>
      <h2>Recent mess reports</h2>{recent_html or '<div class="card empty">No mess reports in the last 24 hours. Score resets to a clean 10.</div>'}
    </main>
    <aside class="side"><div class="card"><h3>How the score works</h3>
    <p class="muted">Every unresolved report lowers the score. Urgent food-safety reports (like a foreign object) cost more than a routine complaint. Marking a report resolved recovers most of its penalty.</p></div>
    <div class="card"><a class="btn primary" style="width:100%;display:block;text-align:center"
    href="{url_for('new_post')}">Report a mess issue</a></div></aside></div>
    """
    return render_template_string(PAGE, content=content)

@app.route("/marketplace")
def marketplace():
    conn = db()
    items = conn.execute(
        """SELECT m.*, u.name FROM marketplace_items m JOIN users u ON u.id=m.user_id
           WHERE m.status='available' ORDER BY m.created_at DESC"""
    ).fetchall()
    conn.close()
    type_label = {"swap": "🔁 Swap", "giveaway": "🎁 Giveaway", "sale": "💰 For karma"}
    cards = "".join(
        f'''<div class="card"><div class="row space"><h3>{esc(i["title"])}</h3>
        <span class="pill">{type_label.get(i["listing_type"],"Item")}</span></div>
        <p class="muted">Listed by {esc(i["name"])} · {time_ago(i["created_at"])}</p>
        <p>{esc(i["description"])}</p>
        <div class="actions"><b>{i["karma_price"]} karma</b>
        <form method="post" action="{url_for('claim_item', item_id=i['id'])}"><button class="btn primary">Claim</button></form></div></div>'''
        for i in items
    )
    content = f"""
    <div class="card hero"><div class="row space"><div><h1>🔁 Karma marketplace</h1>
    <p class="muted">Swap, give away, or trade hostel items for karma points instead of cash.</p></div>
    <a class="btn primary" href="{url_for('new_item')}">＋ List an item</a></div></div>
    <div class="grid"><main>{cards or '<div class="card empty">No items listed yet. Be the first to list something.</div>'}</main>
    <aside class="side">
      <div class="card"><h3>Your karma</h3>
      <div class="metric">{current_user()["karma_points"] if current_user() else "–"}</div>
      <p class="muted">Earned by listing items, or by inviting friends with your referral link.</p></div>
      <div class="card" style="background:#f5f7ff;border:1px solid #c7d2fe;">
        <h3>🎁 Need More Karma?</h3>
        <p class="muted small">Invite fellow students to CampusPulse. You get <b>+15 Karma Points</b> for every friend who joins!</p>
        <a class="btn primary" style="width:100%;display:block;text-align:center;margin-top:8px;" href="{url_for('profile')}">Get Invite Link →</a>
      </div>
    </aside></div>
    """
    return render_template_string(PAGE, content=content)

@app.route("/marketplace/new", methods=["GET", "POST"])
@login_required
def new_item():
    if request.method == "POST":
        title = request.form["title"].strip()
        description = request.form["description"].strip()
        listing_type = request.form.get("listing_type", "swap")
        karma_price = int(request.form.get("karma_price") or 0)
        if not title or not description:
            flash("Title and description are required.")
            return redirect(url_for("new_item"))
        image_file = request.files.get("image")
        filename = None
        if image_file and image_file.filename:
            ext = Path(secure_filename(image_file.filename)).suffix.lower()
            if ext not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
                flash("Only image files are allowed.")
                return redirect(url_for("new_item"))
            filename = f"{int(time.time())}_{secure_filename(image_file.filename)}"
            image_file.save(UPLOAD_DIR / filename)
        conn = db()
        conn.execute(
            """INSERT INTO marketplace_items(user_id,title,description,listing_type,karma_price,image,created_at)
               VALUES(?,?,?,?,?,?,?)""",
            (session["user_id"], title, description, listing_type, karma_price, filename, int(time.time())),
        )
        conn.commit(); conn.close()
        flash("Listed on the karma marketplace.")
        return redirect(url_for("marketplace"))
    content = f"""
    <div class="card" style="max-width:650px;margin:auto"><h2>＋ List an item</h2>
    <p class="muted">Swap, give away, or trade for karma instead of cash.</p>
    <form method="post" enctype="multipart/form-data">
    <label>Title</label><input name="title" placeholder="e.g. Study lamp, barely used" required>
    <label>Description</label><textarea name="description" placeholder="Condition, why you're letting it go..." required></textarea>
    <label>Listing type</label><select name="listing_type">
    <option value="swap">Swap for something else</option>
    <option value="giveaway">Giveaway (free)</option>
    <option value="sale">For karma points</option></select>
    <label>Karma price (0 for swap/giveaway)</label><input type="number" name="karma_price" min="0" value="0">
    <label>Photo (optional)</label><input type="file" name="image" accept="image/*">
    <button class="btn primary" style="width:100%">List item</button></form></div>"""
    return render_template_string(PAGE, content=content)

@app.post("/marketplace/<int:item_id>/claim")
@login_required
def claim_item(item_id):
    conn = db()
    item = conn.execute("SELECT * FROM marketplace_items WHERE id=? AND status='available'", (item_id,)).fetchone()
    if not item:
        flash("That item is no longer available."); conn.close()
        return redirect(url_for("marketplace"))
    if item["user_id"] == session["user_id"]:
        flash("You can't claim your own listing."); conn.close()
        return redirect(url_for("marketplace"))
    claimer = conn.execute("SELECT karma_points FROM users WHERE id=?", (session["user_id"],)).fetchone()
    if claimer["karma_points"] < item["karma_price"]:
        flash("Not enough karma points for this item."); conn.close()
        return redirect(url_for("marketplace"))
    conn.execute(
        "UPDATE marketplace_items SET status='claimed', claimed_by=? WHERE id=?",
        (session["user_id"], item_id),
    )
    karma(conn, session["user_id"], -item["karma_price"])
    karma(conn, item["user_id"], item["karma_price"] + 2)
    reputation(conn, item["user_id"], 3)
    notify(conn, item["user_id"], f"Your listing '{item['title']}' was claimed")
    conn.commit(); conn.close()
    flash("Item claimed. Coordinate pickup with the lister.")
    return redirect(url_for("marketplace"))

@app.route("/rescue")
def rescue():
    conn = db()
    now = int(time.time())
    items = conn.execute(
        """SELECT r.*, u.name FROM rescue_food r JOIN users u ON u.id=r.posted_by
           WHERE r.claimed_by IS NULL AND r.pickup_end>? ORDER BY r.pickup_end ASC""",
        (now,),
    ).fetchall()
    conn.close()
    cards = "".join(
        f'''<div class="card"><div class="row space"><h3>{esc(r["dish_name"])}</h3>
        <span class="pill status">Free</span></div>
        <p class="muted">📍 {esc(r["location"])} · {esc(r["quantity"])}</p>
        <p class="muted">Pickup window closes in {max(0,(r["pickup_end"]-now)//60)} min</p>
        <div class="actions"><form method="post" action="{url_for('claim_rescue', rescue_id=r['id'])}">
        <button class="btn primary">Claim this food</button></form></div></div>'''
        for r in items
    )
    content = f"""
    <div class="card hero"><div class="row space"><div><h1>♻️ Food rescue board</h1>
    <p class="muted">Surplus mess food, free for claiming before it gets wasted.</p></div>
    {'<a class="btn primary" href="'+url_for('new_rescue')+'">＋ Post surplus</a>' if current_user() and current_user()["is_admin"] else ''}</div></div>
    <div class="grid"><main>{cards or '<div class="card empty">Nothing to rescue right now. Check back after the next meal.</div>'}</main>
    <aside class="side"><div class="card"><h3>How it works</h3>
    <p class="muted">Mess staff post leftover food with a pickup window. First student to claim it gets notified where to collect it.</p></div></aside></div>
    """
    return render_template_string(PAGE, content=content)

@app.route("/rescue/new", methods=["GET", "POST"])
@admin_required
def new_rescue():
    if request.method == "POST":
        dish_name = request.form["dish_name"].strip()
        quantity = request.form["quantity"].strip()
        location = request.form["location"]
        minutes = int(request.form.get("minutes") or 30)
        if not dish_name or not quantity:
            flash("Dish name and quantity are required.")
            return redirect(url_for("new_rescue"))
        now = int(time.time())
        conn = db()
        conn.execute(
            """INSERT INTO rescue_food(posted_by,dish_name,quantity,location,pickup_start,pickup_end,created_at)
               VALUES(?,?,?,?,?,?,?)""",
            (session["user_id"], dish_name, quantity, location, now, now + minutes * 60, now),
        )
        conn.commit(); conn.close()
        flash("Posted to the food rescue board.")
        return redirect(url_for("rescue"))
    content = f"""
    <div class="card" style="max-width:650px;margin:auto"><h2>＋ Post surplus food</h2>
    <form method="post">
    <label>Dish name</label><input name="dish_name" placeholder="e.g. Paneer butter masala" required>
    <label>Quantity</label><input name="quantity" placeholder="e.g. Serves about 20" required>
    <label>Location</label><select name="location">{''.join(f'<option>{esc(l)}</option>' for l in LOCATIONS)}</select>
    <label>Pickup window</label><select name="minutes">
    <option value="15">Next 15 minutes</option><option value="30" selected>Next 30 minutes</option>
    <option value="60">Next hour</option></select>
    <button class="btn primary" style="width:100%">Post to rescue board</button></form></div>"""
    return render_template_string(PAGE, content=content)

@app.post("/rescue/<int:rescue_id>/claim")
@login_required
def claim_rescue(rescue_id):
    conn = db()
    r = conn.execute(
        "SELECT * FROM rescue_food WHERE id=? AND claimed_by IS NULL AND pickup_end>?",
        (rescue_id, int(time.time())),
    ).fetchone()
    if not r:
        flash("That posting already expired or was claimed."); conn.close()
        return redirect(url_for("rescue"))
    conn.execute("UPDATE rescue_food SET claimed_by=? WHERE id=?", (session["user_id"], rescue_id))
    reputation(conn, session["user_id"], 1)
    notify(conn, r["posted_by"], f"{r['dish_name']} was claimed off the rescue board")
    conn.commit(); conn.close()
    flash(f"Claimed. Head to {r['location']} to pick it up.")
    return redirect(url_for("rescue"))

@app.route("/profile")
@login_required
def profile():
    u = current_user()
    conn = db()
    posts = conn.execute("SELECT * FROM posts WHERE user_id=? ORDER BY created_at DESC", (u["id"],)).fetchall()
    badges = []
    if len(posts) >= 1: badges.append("🌱 First Contribution")
    if u["reputation"] >= 25: badges.append("⭐ Helpful Student")
    if u["reputation"] >= 75: badges.append("🔥 Campus Contributor")
    if u["reputation"] >= 150: badges.append("👑 Top Contributor")
    if any(p["solved_count"] for p in posts): badges.append("🛠 Problem Solver")

    # Fetch referral info
    ref_code = u["referral_code"] or f"CP-CAMP{u['id']:02d}"
    referrals = conn.execute(
        "SELECT name, department, year, created_at FROM users WHERE referred_by=? ORDER BY created_at DESC",
        (u["id"],)
    ).fetchall()
    ref_count = len(referrals)
    ref_karma = ref_count * 15
    if ref_count >= 1: badges.append("🤝 Campus Ambassador")
    if ref_count >= 5: badges.append("🌟 Master Referrer")

    conn.close()

    badges_html = " ".join(f'<span class="pill">{b}</span>' for b in badges) or '<span class="muted">Earn your first badge by helping someone.</span>'

    # Build invite URL based on current request host
    invite_url = f"{request.host_url.rstrip('/')}/register?ref={ref_code}"
    whatsapp_text = f"Join CampusPulse to trade gear, rate the mess, and rescue campus food! Register with my invite code {ref_code} to get +10 bonus Karma: {invite_url}"
    whatsapp_url = f"https://api.whatsapp.com/send?text={urllib.parse.quote(whatsapp_text)}"

    ref_list_html = "".join(
        f'<div class="rank"><div><b>{esc(r["name"])}</b> <span class="muted small">({esc(r["department"])} · {esc(r["year"])})</span></div><span class="pill status small">+15 Karma</span></div>'
        for r in referrals[:5]
    )

    content = f"""
    <div class="card hero">
      <div class="row space">
        <div class="row">
          <div class="avatar" style="width:60px;height:60px;font-size:24px">{u["name"][0].upper()}</div>
          <div>
            <h1>{esc(u["name"])}</h1>
            <p class="muted">@{esc(u["username"])} · {esc(u["department"])} · {esc(u["year"])}</p>
          </div>
        </div>
        <div>
          <span class="pill" style="font-size:13px;padding:6px 12px;background:#ecfdf5;color:#047857;">🎁 Code: <b>{ref_code}</b></span>
        </div>
      </div>
      <div class="row" style="margin-top:15px">{badges_html}</div>
    </div>

    <div class="grid">
      <main>
        <div class="row" style="gap:14px;">
          <div class="card" style="flex:1"><div class="metric">{u["reputation"]}</div><div class="muted">Campus Reputation</div></div>
          <div class="card" style="flex:1"><div class="metric">{u["karma_points"]}</div><div class="muted">Karma Points</div><a class="btn" style="margin-top:8px;display:inline-block;" href="{url_for('marketplace')}">Marketplace →</a></div>
          <div class="card" style="flex:1"><div class="metric">{ref_count}</div><div class="muted">Friends Invited</div><span class="pill status small" style="margin-top:8px;">+{ref_karma} Karma</span></div>
        </div>

        <div class="card" style="background:linear-gradient(135deg, #ffffff 0%, #f5f7ff 100%);border:1px solid #c7d2fe;">
          <div class="row space">
            <div>
              <h2 style="color:var(--accent2);display:flex;align-items:center;gap:6px;">🎁 Referral Karma Bonus</h2>
              <p class="muted small">Invite friends to CampusPulse! You get <b>+15 Karma Points</b> & <b>+5 Reputation</b> when they join, and they get <b>+10 Welcome Bonus Karma</b>.</p>
            </div>
          </div>
          
          <div style="margin:14px 0;padding:12px 14px;background:#fff;border:1.5px dashed var(--accent);border-radius:12px;">
            <div class="row space">
              <div>
                <span class="muted small">Your Personal Referral Code:</span>
                <div style="font-size:20px;font-weight:800;letter-spacing:1px;color:var(--accent);margin-top:2px;">{ref_code}</div>
              </div>
              <div class="row" style="gap:8px;">
                <button class="btn primary" onclick="copyInviteLink('{invite_url}')" id="copyBtn">📋 Copy Link</button>
                <a class="btn" style="background:#25d366;color:#fff;" href="{whatsapp_url}" target="_blank">📲 Share</a>
              </div>
            </div>
            <div class="muted small" style="margin-top:8px;word-break:break-all;" id="inviteUrlText">{invite_url}</div>
          </div>

          {f'<div style="margin-top:14px;"><h3>👥 Friends You Referred ({ref_count})</h3>{ref_list_html}</div>' if referrals else '<p class="muted small">Share your invite link with hostel mates and project teams to start earning karma bonuses!</p>'}
        </div>

        <h2>Your contributions</h2>
        {''.join(f'<div class="card"><b>{esc(p["title"])}</b><p class="muted">👍 {p["useful_count"]} · ✓ {p["solved_count"]} · {p["status"]}</p></div>' for p in posts) or '<div class="card empty">You have not posted yet.</div>'}
      </main>

      <aside class="side">
        <div class="card">
          <h3>⚡ How Karma Works</h3>
          <p class="muted small"><b>Starting Balance:</b> 20 Karma (30 with referral)</p>
          <p class="muted small"><b>Refer a Friend:</b> +15 Karma</p>
          <p class="muted small"><b>List Hostel Gear:</b> Earn buyer\'s karma</p>
          <p class="muted small"><b>Rescue Surplus Food:</b> +1 Karma & Rep</p>
        </div>
        <div class="card">
          <h3>Reputation philosophy</h3>
          <p class="muted small">Helpful posts, accurate reports and solved problems build reputation. Spam and false reports reduce it.</p>
        </div>
      </aside>
    </div>

    <script>
    function copyInviteLink(url) {{
      navigator.clipboard.writeText(url).then(function() {{
        const btn = document.getElementById('copyBtn');
        const orig = btn.innerText;
        btn.innerText = '✓ Copied!';
        btn.style.background = '#059669';
        setTimeout(() => {{ btn.innerText = orig; btn.style.background = ''; }}, 2000);
      }}).catch(function() {{
        prompt('Copy your referral invite link:', url);
      }});
    }}
    </script>
    """
    return render_template_string(PAGE, content=content)

@app.route("/admin")
@admin_required
def admin():
    conn=db()
    reports=conn.execute("""SELECT r.*,p.title,u.name FROM reports r JOIN posts p ON p.id=r.post_id JOIN users u ON u.id=r.user_id ORDER BY r.created_at DESC""").fetchall()
    stats=conn.execute("SELECT COUNT(*) posts FROM posts").fetchone()["posts"]
    users=conn.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
    unresolved=conn.execute("SELECT COUNT(*) n FROM posts WHERE status!='Resolved'").fetchone()["n"]
    open_tickets=conn.execute("SELECT COUNT(*) n FROM support_tickets WHERE status!='Resolved'").fetchone()["n"]
    conn.close()
    rep_html="".join(f'<div class="card"><b>{esc(r["title"])}</b><p class="muted">Reported by {esc(r["name"])} · {esc(r["reason"])}</p><a class="btn danger" href="/admin/delete/{r["post_id"]}">Remove post</a></div>' for r in reports)
    content=f"""<div class="row space"><h1>Admin Dashboard</h1><a class="btn primary" href="{url_for('admin_support')}">💬 Support Tickets ({open_tickets})</a></div><div class="row">
    <div class="metric-card card"><div class="metric">{users}</div><div class="muted">Students</div></div>
    <div class="metric-card card"><div class="metric">{stats}</div><div class="muted">Posts</div></div>
    <div class="metric-card card"><div class="metric">{unresolved}</div><div class="muted">Unresolved</div></div>
    <div class="metric-card card"><div class="metric">{open_tickets}</div><div class="muted">Support Requests</div></div></div>
    <h2>Moderation queue</h2>{rep_html or '<div class="card empty">No reports.</div>'}"""
    return render_template_string(PAGE, content=content)

@app.route("/admin/delete/<int:post_id>")
@admin_required
def admin_delete(post_id):
    conn=db(); conn.execute("DELETE FROM posts WHERE id=?",(post_id,)); conn.commit(); conn.close()
    flash("Post removed."); return redirect(url_for("admin"))

@app.route("/rankings")
def rankings():
    conn = db()
    rep_users = conn.execute(
        "SELECT id, name, department, year, reputation, karma_points FROM users ORDER BY reputation DESC, id ASC LIMIT 25"
    ).fetchall()
    karma_users = conn.execute(
        "SELECT id, name, department, year, karma_points, reputation FROM users ORDER BY karma_points DESC, id ASC LIMIT 25"
    ).fetchall()
    dept_ranks = conn.execute(
        """SELECT department, COUNT(*) as students, SUM(reputation) as total_rep, AVG(reputation) as avg_rep
           FROM users WHERE department IS NOT NULL AND department != ''
           GROUP BY department ORDER BY total_rep DESC"""
    ).fetchall()
    conn.close()

    medals = {0: "🥇", 1: "🥈", 2: "🥉"}

    def render_table(users, metric_key, metric_label):
        if not users:
            return '<div class="card empty">No ranking data available yet.</div>'
        rows = []
        for i, u in enumerate(users):
            badge = medals.get(i, f"#{i+1}")
            dept = f"{esc(u['department'])} · Year {esc(u['year'])}" if u['department'] else "Campus Member"
            rows.append(f"""
            <div class="rank" style="padding:12px 6px;">
              <div class="row" style="gap:12px;">
                <span style="font-size:18px;min-width:32px;text-align:center;font-weight:700;">{badge}</span>
                <div>
                  <div style="font-weight:600;">{esc(u['name'])}</div>
                  <div class="muted small">{dept}</div>
                </div>
              </div>
              <div style="text-align:right;">
                <b style="font-size:16px;color:var(--accent);">{u[metric_key]}</b>
                <div class="muted small">{metric_label}</div>
              </div>
            </div>
            """)
        return "".join(rows)

    rep_html = render_table(rep_users, "reputation", "Reputation")
    karma_html = render_table(karma_users, "karma_points", "Karma")

    dept_rows = "".join(
        f"""<div class="rank">
              <div><b>{esc(d['department'])}</b><div class="muted small">{d['students']} student(s)</div></div>
              <div style="text-align:right;"><b>{d['total_rep'] or 0} pts</b><div class="muted small">avg {round(d['avg_rep'] or 0, 1)}</div></div>
            </div>"""
        for d in dept_ranks
    )

    u = current_user()
    user_status_card = ""
    if u:
        user_status_card = f"""
        <div class="card" style="background:#eef0ff;border-color:#c7d2fe;">
          <h3>👤 Your Standing</h3>
          <div class="row space" style="margin-top:10px;">
            <div><div class="muted small">Reputation</div><div class="metric" style="color:var(--accent);">{u['reputation']}</div></div>
            <div><div class="muted small">Karma Points</div><div class="metric" style="color:#059669;">{u['karma_points']}</div></div>
          </div>
          <p class="muted small" style="margin-top:8px;">Earn reputation by solving campus issues. Earn karma by sharing and recycling items.</p>
        </div>
        """

    content = f"""
    <div class="card hero">
      <div class="row space">
        <div>
          <h1>🏆 Campus Leaderboard & Rankings</h1>
          <p class="muted">Recognizing students making campus life better through problem solving and resource sharing.</p>
        </div>
        <a class="btn primary" href="{url_for('new_post')}">＋ Contribute</a>
      </div>
    </div>

    <div class="grid">
      <main>
        <div class="card">
          <div class="row space" style="margin-bottom:12px;">
            <h2>🌟 Top Problem Solvers</h2>
            <span class="pill">By Reputation</span>
          </div>
          {rep_html}
        </div>

        <div class="card" style="margin-top:18px;">
          <div class="row space" style="margin-bottom:12px;">
            <h2>♻️ Karma Heroes</h2>
            <span class="pill">By Karma Points</span>
          </div>
          {karma_html}
        </div>
      </main>

      <aside class="side">
        {user_status_card}

        <div class="card">
          <h3>🏛 Department Standings</h3>
          {dept_rows or '<div class="muted small">No department data.</div>'}
        </div>

        <div class="card">
          <h3>🎖 How Points Work</h3>
          <p class="small muted"><b>Reputation:</b> Earned when your reported issue gets solved or upvoted as useful by peers.</p>
          <p class="small muted"><b>Karma:</b> Earned by listing items on the marketplace and handing off food surplus.</p>
        </div>
      </aside>
    </div>
    """
    return render_template_string(PAGE, content=content)

def get_bot_response(query):
    q = (query or "").strip().lower()
    if not q:
        return "Hey there! I am your CampusPulse Assistant. Ask me anything about campus alerts, mess status, food surplus, marketplace, or campus locations!"

    conn = db()
    try:
        if any(w in q for w in ["alert", "urgent", "emergency", "warning", "issue", "problem"]):
            alerts = conn.execute("SELECT title, location, category FROM posts WHERE urgency='Urgent' AND status!='Resolved' ORDER BY created_at DESC LIMIT 3").fetchall()
            if alerts:
                items = " • ".join(f"[{a['category']}] {a['title']} at {a['location']}" for a in alerts)
                return f"🚨 Current active campus alerts ({len(alerts)}):\n{items}\nCheck the Campus tab for details or to mark issues as solved."
            return "✅ Good news! There are no unresolved urgent emergency alerts on campus right now."

        elif any(w in q for w in ["rescue", "surplus", "leftover", "free food", "waste"]):
            food = conn.execute("SELECT dish_name, quantity, location, pickup_end FROM rescue_food WHERE claimed_by IS NULL ORDER BY created_at DESC LIMIT 3").fetchall()
            if food:
                items = "\n".join(f"• 🍲 **{f['dish_name']}** ({f['quantity']}) at {f['location']} - pickup available!" for f in food)
                return f"♻️ **Active Surplus Food Available**:\n{items}\nVisit the /rescue tab to claim or post surplus food!"
            return "♻️ No active surplus food listings right now. Visit /rescue to check or post fresh surplus food from events/hostels."

        elif any(w in q for w in ["mess", "food", "lunch", "dinner", "breakfast", "menu", "meal"]):
            mess_posts = conn.execute("SELECT title, description, created_at FROM posts WHERE category='Mess/Food' ORDER BY created_at DESC LIMIT 2").fetchall()
            resp = "🍽 **Mess Meter**: Check /messmeter for today's food ratings and feedback.\n"
            if mess_posts:
                resp += "Recent mess updates:\n" + "\n".join(f"• {p['title']}: {p['description'][:80]}" for p in mess_posts)
            return resp

        elif any(w in q for w in ["market", "buy", "sell", "swap", "karma", "trade", "item"]):
            items = conn.execute("SELECT title, listing_type, karma_price FROM marketplace_items WHERE status='available' ORDER BY created_at DESC LIMIT 3").fetchall()
            txt = "🔁 **Karma Marketplace**: Swap, giveaway, or trade items without cash.\n"
            if items:
                txt += "Recent items:\n" + "\n".join(f"• {i['title']} ({i['listing_type'].capitalize()} · {i['karma_price']} karma)" for i in items)
            txt += "\nTip: Every student starts with 20 karma points! Post items to earn more karma."
            return txt

        elif any(w in q for w in ["rank", "leaderboard", "top", "reputation", "points", "winner"]):
            top = conn.execute("SELECT name, reputation, department FROM users ORDER BY reputation DESC LIMIT 3").fetchall()
            leaders = ", ".join(f"#{idx+1} {u['name']} ({u['reputation']} pts)" for idx, u in enumerate(top))
            return f"🏆 **Campus Leaders**: {leaders or 'No ranks yet'}.\nEarn reputation by reporting verified issues and marking solutions. View full rankings at /rankings."

        elif any(w in q for w in ["location", "map", "library", "hostel", "block", "gate", "gym", "where"]):
            return "📍 **Campus Spots**: Common areas include Academic Block, Library (Quiet Zone), Main Mess, Hostel A & B, Sports Ground, and Gym. Visit /campus to filter live posts by location!"

        elif any(w in q for w in ["referral", "invite", "bonus", "earn karma", "more karma", "refer"]):
            return "🎁 **Referral Karma Bonus**:\nShare your personal invite link from **/profile**. When a friend signs up:\n• You earn **+15 Karma Points** & **+5 Reputation**\n• Your friend gets **+10 Welcome Bonus Karma** (30 Karma starting balance)!"

        elif any(w in q for w in ["support", "contact", "helpdesk", "ticket", "admin email", "complaint"]):
            return "💬 **Campus Support Desk**:\nNeed assistance or want to report an issue? Visit the **/support** page to submit a ticket directly to the campus support & moderation team."

        elif any(w in q for w in ["help", "how", "what is", "about", "guide"]):
            return "💡 **CampusPulse Quick Guide**:\n1. 📢 **Home/Campus**: Post & view campus issues, filter by category.\n2. 🍽 **Mess Meter**: Rate & track mess food quality.\n3. 🔁 **Marketplace**: Trade hostel gear for karma points.\n4. ♻️ **Rescue**: Save food surplus before it expires.\n5. 🏆 **Rankings**: Compete for top campus contributor.\n6. 💬 **Support**: Submit helpdesk & facility tickets.\n7. 🤖 **Chatbot**: Instant campus answers!"

        else:
            matched = conn.execute("SELECT title, location, category FROM posts WHERE title LIKE ? OR description LIKE ? ORDER BY created_at DESC LIMIT 2", (f"%{q[:30]}%", f"%{q[:30]}%")).fetchall()
            if matched:
                results = "\n".join(f"• [{m['category']}] {m['title']} ({m['location']})" for m in matched)
                return f"🔍 Found related campus posts:\n{results}\nAsk me about 'alerts', 'mess', 'rescue food', 'marketplace', or 'rankings'!"
            return "👋 I'm here to help with campus life! Try asking:\n• 'Any urgent alerts right now?'\n• 'What is today's mess status?'\n• 'Is there any food surplus to rescue?'\n• 'What items are in the marketplace?'\n• 'Who is top on the leaderboard?'"
    finally:
        conn.close()

@app.route("/chatbot", methods=["GET", "POST"])
def chatbot():
    reply = None
    query_text = ""
    if request.method == "POST":
        query_text = request.form.get("message", "").strip()
        reply = get_bot_response(query_text)

    content = f"""
    <div class="card hero">
      <div class="row space">
        <div>
          <h1>🤖 CampusPulse Assistant</h1>
          <p class="muted">Instant answers for alerts, mess updates, marketplace trades, food rescue & campus info.</p>
        </div>
      </div>
    </div>

    <div class="grid">
      <main>
        <div class="chat-container">
          <div class="chat-messages" id="chatMessages">
            <div class="chat-bubble chat-bot">
              👋 <b>Hi there!</b> I'm your campus assistant. How can I help you today?
            </div>
            {"<div class='chat-bubble chat-user'>" + esc(query_text) + "</div><div class='chat-bubble chat-bot'>" + esc(reply).replace(chr(10), "<br>") + "</div>" if reply else ""}
          </div>

          <div class="chat-chips">
            <button type="button" class="chat-chip" onclick="askChip('Any urgent alerts right now?')">🚨 Active Alerts</button>
            <button type="button" class="chat-chip" onclick="askChip('What is the mess update?')">🍽 Mess Meter</button>
            <button type="button" class="chat-chip" onclick="askChip('Any surplus food available?')">♻️ Food Rescue</button>
            <button type="button" class="chat-chip" onclick="askChip('What items are in the marketplace?')">🔁 Marketplace Items</button>
            <button type="button" class="chat-chip" onclick="askChip('Who is top on the leaderboard?')">🏆 Top Rankings</button>
          </div>

          <form class="chat-form" id="chatForm" method="post" action="{url_for('chatbot')}">
            <input type="text" id="chatInput" name="message" placeholder="Ask anything about campus life..." required autocomplete="off" />
            <button type="submit" class="btn primary">Send</button>
          </form>
        </div>
      </main>

      <aside class="side">
        <div class="card">
          <h3>⚡ Live Assistant</h3>
          <p class="muted">Live synced with the campus database. Real-time updates on facilities, safety alerts, and community posts.</p>
        </div>
        <div class="card">
          <h3>📌 Quick Links</h3>
          <div class="rank"><span>🍽 Mess & Meals</span><a class="small pill" href="{url_for('messmeter')}">View</a></div>
          <div class="rank"><span>♻️ Surplus Rescue</span><a class="small pill" href="{url_for('rescue')}">View</a></div>
          <div class="rank"><span>🔁 Karma Trades</span><a class="small pill" href="{url_for('marketplace')}">View</a></div>
          <div class="rank"><span>🏆 Leaderboard</span><a class="small pill" href="{url_for('rankings')}">View</a></div>
        </div>
      </aside>
    </div>

    <script>
      const chatForm = document.getElementById('chatForm');
      const chatInput = document.getElementById('chatInput');
      const chatMessages = document.getElementById('chatMessages');

      function scrollToBottom() {{
        chatMessages.scrollTop = chatMessages.scrollHeight;
      }}
      scrollToBottom();

      function askChip(text) {{
        chatInput.value = text;
        submitAsync(text);
      }}

      async function submitAsync(text) {{
        const userMsg = document.createElement('div');
        userMsg.className = 'chat-bubble chat-user';
        userMsg.textContent = text;
        chatMessages.appendChild(userMsg);
        chatInput.value = '';
        scrollToBottom();

        const botLoading = document.createElement('div');
        botLoading.className = 'chat-bubble chat-bot';
        botLoading.innerHTML = '<i>Thinking...</i>';
        chatMessages.appendChild(botLoading);
        scrollToBottom();

        try {{
          const res = await fetch('{url_for("api_chat")}', {{
            method: 'POST',
            headers: {{ 'Content-Type': 'application/json' }},
            body: JSON.stringify({{ message: text }})
          }});
          const data = await res.json();
          botLoading.innerHTML = (data.response || 'No response').replace(/\\n/g, '<br>');
        }} catch(e) {{
          botLoading.textContent = 'Sorry, could not connect to server.';
        }}
        scrollToBottom();
      }}

      chatForm.addEventListener('submit', function(e) {{
        e.preventDefault();
        const text = chatInput.value.trim();
        if (!text) return;
        submitAsync(text);
      }});
    </script>
    """
    return render_template_string(PAGE, content=content)

@app.route("/api/chat", methods=["POST"])
def api_chat():
    data = request.get_json(silent=True) or request.form
    msg = data.get("message", "") if hasattr(data, "get") else ""
    return jsonify({"response": get_bot_response(msg)})

@app.route("/support", methods=["GET", "POST"])
def support():
    u = current_user()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        category = request.form.get("category", "General").strip()
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()

        if not name or not email or not subject or not message:
            flash("Please fill in all required fields.")
            return redirect(url_for("support"))

        conn = db()
        user_id = u["id"] if u else None
        conn.execute(
            """INSERT INTO support_tickets (user_id, name, email, category, subject, message, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 'Open', ?)""",
            (user_id, name, email, category, subject, message, int(time.time()))
        )
        conn.commit()
        conn.close()
        flash(f"Support ticket submitted successfully! Our campus support team will contact you at {email}.")
        return redirect(url_for("support"))

    conn = db()
    my_tickets = []
    if u:
        my_tickets = conn.execute(
            "SELECT * FROM support_tickets WHERE user_id=? OR email=? ORDER BY created_at DESC",
            (u["id"], u["email"])
        ).fetchall()
    conn.close()

    status_badge = {
        "Open": '<span class="pill badge-open">🟡 Open</span>',
        "In Review": '<span class="pill badge-progress">🔵 In Review</span>',
        "Resolved": '<span class="pill badge-resolved">🟢 Resolved</span>'
    }

    tickets_html = ""
    if my_tickets:
        tickets_html = '<div class="card" style="margin-top:18px;"><h2>📂 Your Submitted Tickets</h2>' + "".join(
            f"""<div class="rank" style="padding:12px 0;display:block;">
                  <div class="row space">
                    <div><b>#{t['id']} {esc(t['subject'])}</b> <span class="pill small">{esc(t['category'])}</span></div>
                    {status_badge.get(t['status'], t['status'])}
                  </div>
                  <p class="muted small" style="margin:6px 0;">Submitted {time_ago(t['created_at'])} · {esc(t['message'])}</p>
                  {f'<p class="small" style="color:var(--ok);background:#ecfdf5;padding:6px 10px;border-radius:8px;margin:4px 0;"><b>Admin Note:</b> {esc(t["admin_notes"])}</p>' if t['admin_notes'] else ''}
                </div>"""
            for t in my_tickets
        ) + '</div>'

    default_name = esc(u["name"]) if u else ""
    default_email = esc(u["email"]) if u else ""

    content = f"""
    <div class="card hero">
      <div class="row space">
        <div>
          <h1>💬 Campus Help & Support Desk</h1>
          <p class="muted">Need help with your account, meal disputes, lost items, or campus facilities? Submit a ticket or browse FAQs.</p>
        </div>
      </div>
    </div>

    <div class="grid">
      <main>
        <div class="card">
          <h2>📝 Submit a Support Request</h2>
          <p class="muted small">Tickets are monitored daily by campus student coordinators and facility admins.</p>
          <form method="post" action="{url_for('support')}" style="margin-top:14px;">
            <div class="row" style="gap:12px;">
              <div style="flex:1;">
                <label>Your Name *</label>
                <input type="text" name="name" value="{default_name}" placeholder="John Doe" required />
              </div>
              <div style="flex:1;">
                <label>Campus Email *</label>
                <input type="email" name="email" value="{default_email}" placeholder="student@{UNIVERSITY_DOMAIN}" required />
              </div>
            </div>

            <label>Category *</label>
            <select name="category" required>
              <option value="General">General Inquiry</option>
              <option value="Account & Login">Account & Login</option>
              <option value="Mess & Food Dispute">Mess & Food Issue</option>
              <option value="Marketplace Dispute">Marketplace / Karma Dispute</option>
              <option value="Facility & Maintenance">Hostel / Facility Escalation</option>
              <option value="Safety & Harassment">Safety & Moderation Report</option>
              <option value="Bug Report">Website Bug / Feedback</option>
            </select>

            <label>Subject *</label>
            <input type="text" name="subject" placeholder="Brief summary of your issue..." required />

            <label>Detailed Message *</label>
            <textarea name="message" placeholder="Please describe what happened, relevant room/location, and how we can assist..." required></textarea>

            <button type="submit" class="btn primary" style="width:100%;margin-top:8px;padding:12px;font-weight:600;">Submit Ticket</button>
          </form>
        </div>

        {tickets_html}

        <div class="card" style="margin-top:18px;">
          <h2>❓ Frequently Asked Questions</h2>
          <div class="faq-item">
            <div class="faq-q"><span>How do I earn Karma Points?</span></div>
            <div class="faq-a">You start with 20 karma points upon registration. You earn karma whenever another student claims an item you list on the Marketplace or when you hand off surplus food.</div>
          </div>
          <div class="faq-item">
            <div class="faq-q"><span>How does the Campus Reputation system work?</span></div>
            <div class="faq-a">Reputation is earned when you post verified campus issues that get solved (+10), or when fellow students vote your reports as useful (+2). False reports reduce reputation (-5).</div>
          </div>
          <div class="faq-item">
            <div class="faq-q"><span>Who can post Food Rescue items?</span></div>
            <div class="faq-a">Campus admins, mess managers, and event organizers can post surplus food directly to prevent food waste. Any verified student can claim it.</div>
          </div>
          <div class="faq-item">
            <div class="faq-q"><span>Can I post campus issues anonymously?</span></div>
            <div class="faq-a">Yes! When creating a post, toggle the 'Post anonymously' checkbox to protect your identity from public peers.</div>
          </div>
        </div>
      </main>

      <aside class="side">
        <div class="card" style="background:#fff1f2;border-color:#fecdd3;">
          <h3 style="color:var(--danger);">🚨 Emergency Hotlines</h3>
          <p class="small" style="margin:8px 0;"><b>Campus Security:</b> +91 1800-CAMPUS</p>
          <p class="small" style="margin:8px 0;"><b>Medical / Ambulance:</b> Ext 108 / 112</p>
          <p class="small" style="margin:8px 0;"><b>Chief Warden Office:</b> Ext 404</p>
          <p class="small muted">Available 24/7 for urgent on-campus safety & medical needs.</p>
        </div>

        <div class="card">
          <h3>🕒 Support Desk Hours</h3>
          <p class="small muted"><b>Online Tickets:</b> Mon - Sat (9 AM - 8 PM)</p>
          <p class="small muted"><b>Response Time:</b> Usually within 2-4 hours</p>
          <p class="small muted"><b>Office:</b> Student Affairs Building, Room 102</p>
        </div>

        <div class="card">
          <h3>🤖 Need Instant Answers?</h3>
          <p class="small muted">Our AI campus assistant is available 24/7 to answer common questions and check live campus data.</p>
          <a class="btn primary" style="display:block;text-align:center;margin-top:10px;" href="{url_for('chatbot')}">Ask CampusBot →</a>
        </div>
      </aside>
    </div>
    """
    return render_template_string(PAGE, content=content)

@app.route("/admin/support")
@admin_required
def admin_support():
    conn = db()
    tickets = conn.execute("SELECT * FROM support_tickets ORDER BY created_at DESC").fetchall()
    conn.close()

    status_badge = {
        "Open": '<span class="pill badge-open">🟡 Open</span>',
        "In Review": '<span class="pill badge-progress">🔵 In Review</span>',
        "Resolved": '<span class="pill badge-resolved">🟢 Resolved</span>'
    }

    rows = "".join(
        f"""<div class="card">
              <div class="row space">
                <div><b>#{t['id']} {esc(t['subject'])}</b> <span class="pill small">{esc(t['category'])}</span></div>
                {status_badge.get(t['status'], t['status'])}
              </div>
              <p class="muted small">From {esc(t['name'])} ({esc(t['email'])}) · {time_ago(t['created_at'])}</p>
              <p>{esc(t['message'])}</p>
              <div class="actions">
                <a class="btn small primary" href="{url_for('admin_ticket_status', ticket_id=t['id'], status='In Review')}">Mark In Review</a>
                <a class="btn small" style="background:#059669;color:#fff;" href="{url_for('admin_ticket_status', ticket_id=t['id'], status='Resolved')}">Mark Resolved</a>
                <a class="btn small danger" href="{url_for('admin_ticket_status', ticket_id=t['id'], status='Open')}">Reopen</a>
              </div>
            </div>"""
        for t in tickets
    )
    content = f"""<h1>Support Desk Queue</h1><p class="muted"><a href="{url_for('admin')}">← Back to Admin Dashboard</a></p>{rows or '<div class="card empty">No tickets in queue.</div>'}"""
    return render_template_string(PAGE, content=content)

@app.route("/admin/support/<int:ticket_id>/<status>")
@admin_required
def admin_ticket_status(ticket_id, status):
    if status in ["Open", "In Review", "Resolved"]:
        conn = db()
        conn.execute("UPDATE support_tickets SET status=? WHERE id=?", (status, ticket_id))
        conn.commit()
        conn.close()
        flash(f"Ticket #{ticket_id} marked as {status}.")
    return redirect(url_for("admin_support"))

def time_ago(ts):
    d=max(0,int(time.time())-ts)
    if d<60:return f"{d}s ago"
    if d<3600:return f"{d//60}m ago"
    if d<86400:return f"{d//3600}h ago"
    return f"{d//86400}d ago"

def esc(value):
    # HTML escaping without requiring another dependency.
    import html
    return html.escape(str(value))

if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5001))
    print(f"CampusPulse running at http://127.0.0.1:{port}")
    app.run(debug=True, host="127.0.0.1", port=port)
