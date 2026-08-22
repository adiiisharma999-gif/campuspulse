 import os
import sqlite3
import time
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
    created_at INTEGER NOT NULL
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

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    text TEXT NOT NULL,
    read INTEGER DEFAULT 0,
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
<title>CampusPulse</title>
<style>
:root{--bg:#f5f7fb;--card:#fff;--text:#111827;--muted:#6b7280;--line:#e5e7eb;--accent:#6d5dfc;--accent2:#4f46e5;--danger:#dc2626;--ok:#059669}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",sans-serif}
a{color:inherit;text-decoration:none}.top{position:sticky;top:0;z-index:10;background:rgba(255,255,255,.9);backdrop-filter:blur(16px);border-bottom:1px solid var(--line)}
.nav{max-width:1000px;margin:auto;padding:13px 18px;display:flex;align-items:center;justify-content:space-between}.brand{font-size:21px;font-weight:800}.brand span{color:var(--accent)}
.navlinks{display:flex;gap:12px;align-items:center}.navlinks a,.btn{border:0;background:transparent;padding:9px 11px;border-radius:10px;cursor:pointer;font-size:14px}
.navlinks a:hover,.btn:hover{background:#eef0ff}.container{max-width:1000px;margin:22px auto;padding:0 16px}
.grid{display:grid;grid-template-columns:minmax(0,1fr) 310px;gap:18px}.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px;margin-bottom:14px}
.hero{padding:22px;background:linear-gradient(135deg,#fff,#f0efff)}h1,h2,h3{margin:0 0 8px}.muted{color:var(--muted);font-size:14px}.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.space{justify-content:space-between}
input,textarea,select{width:100%;border:1px solid var(--line);border-radius:11px;padding:11px 12px;font:inherit;background:#fff;margin-top:6px;margin-bottom:12px}
textarea{min-height:100px;resize:vertical}label{font-size:13px;font-weight:600}.primary{background:var(--accent);color:#fff!important}.primary:hover{background:var(--accent2)!important}.danger{color:var(--danger)}.success{color:var(--ok)}
.pill{display:inline-block;background:#eef0ff;color:#4338ca;border-radius:999px;padding:5px 9px;font-size:12px;font-weight:700}
.urgent{background:#fff1f2;color:#be123c}.status{background:#ecfdf5;color:#047857}.postimg{width:100%;max-height:420px;object-fit:cover;border-radius:14px;margin:10px 0}
.actions{display:flex;gap:6px;border-top:1px solid var(--line);margin-top:12px;padding-top:10px;flex-wrap:wrap}
.flash{padding:11px 13px;border-radius:12px;background:#eef0ff;margin-bottom:12px}.small{font-size:12px}.metric{font-size:28px;font-weight:800}.rank{display:flex;align-items:center;justify-content:space-between;padding:9px 0;border-bottom:1px solid var(--line)}
.comment{padding:9px 0;border-bottom:1px solid var(--line)}.avatar{width:36px;height:36px;border-radius:50%;background:#e9e7ff;display:grid;place-items:center;font-weight:800;color:#5146d8}
.empty{text-align:center;padding:35px;color:var(--muted)}.bottom{display:none}
@media(max-width:760px){.grid{grid-template-columns:1fr}.side{display:none}.navlinks a:nth-child(n+3){display:none}.bottom{display:flex;position:fixed;bottom:0;left:0;right:0;background:#fff;border-top:1px solid var(--line);z-index:20;justify-content:space-around;padding:8px}.bottom a{font-size:12px;text-align:center}.container{padding-bottom:65px}}
</style>
</head>
<body>
<header class="top"><nav class="nav">
<a class="brand" href="{{url_for('home')}}">Campus<span>Pulse</span></a>
<div class="navlinks">
<a href="{{url_for('home')}}">Home</a><a href="{{url_for('campus')}}">📍 Campus</a>
<a href="{{url_for('messmeter')}}">🍽 Mess meter</a><a href="{{url_for('marketplace')}}">🔁 Marketplace</a><a href="{{url_for('rescue')}}">♻️ Rescue</a>
<a href="{{url_for('new_post')}}" class="primary">＋ Post</a>
{% if session.get('user_id') %}<a href="{{url_for('profile')}}">Profile</a><a href="{{url_for('logout')}}">Logout</a>{% else %}<a href="{{url_for('login')}}">Login</a>{% endif %}
</div>
</nav></header>
<div class="container">
{% with messages=get_flashed_messages() %}{% for m in messages %}<div class="flash">{{m}}</div>{% endfor %}{% endwith %}
{{content|safe}}
</div>
<div class="bottom"><a href="{{url_for('home')}}">🏠<br>Home</a><a href="{{url_for('campus')}}">📍<br>Campus</a><a href="{{url_for('new_post')}}">➕<br>Post</a><a href="{{url_for('alerts')}}">🔔<br>Alerts</a><a href="{{url_for('profile')}}">👤<br>Profile</a></div>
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
    conn.commit()
    conn.close()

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
    if request.method == "POST":
        name=request.form["name"].strip(); username=request.form["username"].strip().lower()
        email=request.form["email"].strip().lower(); password=request.form["password"]
        department=request.form["department"]; year=request.form["year"]
        if not all([name,username,email,password]): flash("Fill every required field."); return redirect(url_for("register"))
        verified = int(email.endswith("@" + UNIVERSITY_DOMAIN))
        conn=db()
        try:
            conn.execute("""INSERT INTO users(username,email,password_hash,name,department,year,is_verified,created_at)
                            VALUES(?,?,?,?,?,?,?,?)""",
                         (username,email,generate_password_hash(password),name,department,year,verified,int(time.time())))
            conn.commit()
        except sqlite3.IntegrityError:
            conn.close(); flash("Username or email already exists."); return redirect(url_for("register"))
        uid=conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()["id"]
        conn.execute("UPDATE users SET reputation=10 WHERE id=?", (uid,))
        conn.commit(); conn.close()
        flash("Account created. University-domain emails are automatically marked verified in this MVP.")
        return redirect(url_for("login"))
    content = """
    <div class="card" style="max-width:560px;margin:auto"><h2>Join CampusPulse</h2><p class="muted">Use your university email for verification.</p>
    <form method="post">
    <label>Name</label><input name="name" required>
    <label>Username</label><input name="username" required pattern="[A-Za-z0-9_.-]+">
    <label>University email</label><input type="email" name="email" required>
    <label>Password</label><input type="password" name="password" required minlength="6">
    <label>Department</label><select name="department">""" + "".join(f"<option>{d}</option>" for d in DEPARTMENTS) + """</select>
    <label>Year</label><select name="year"><option>1st</option><option>2nd</option><option>3rd</option><option>4th</option><option>PG</option></select>
    <button class="btn primary" style="width:100%">Create account</button></form></div>"""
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
    <aside class="side"><div class="card"><h3>Your karma</h3>
    <div class="metric">{(current_user() or {}).get("karma_points","–") if current_user() else "–"}</div>
    <p class="muted">Earned by listing items others claim, or by handing off stuff you no longer need.</p></div></aside></div>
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
    u=current_user(); conn=db()
    posts=conn.execute("SELECT * FROM posts WHERE user_id=? ORDER BY created_at DESC",(u["id"],)).fetchall()
    badges=[]
    if len(posts)>=1: badges.append("🌱 First Contribution")
    if u["reputation"]>=25: badges.append("⭐ Helpful Student")
    if u["reputation"]>=75: badges.append("🔥 Campus Contributor")
    if u["reputation"]>=150: badges.append("👑 Top Contributor")
    if any(p["solved_count"] for p in posts): badges.append("🛠 Problem Solver")
    conn.close()
    badges_html=" ".join(f'<span class="pill">{b}</span>' for b in badges) or '<span class="muted">Earn your first badge by helping someone.</span>'
    content=f"""<div class="card hero"><div class="row"><div class="avatar" style="width:60px;height:60px;font-size:24px">{u["name"][0].upper()}</div><div><h1>{esc(u["name"])}</h1><p class="muted">@{esc(u["username"])} · {esc(u["department"])} · {esc(u["year"])}</p></div></div>
    <div class="row" style="margin-top:15px">{badges_html}</div></div>
    <div class="grid"><main><div class="row">
    <div class="card" style="flex:1"><div class="metric">{u["reputation"]}</div><div class="muted">Campus Reputation</div></div>
    <div class="card" style="flex:1"><div class="metric">{u["karma_points"]}</div><div class="muted">Karma Points</div><a class="btn" href="{url_for('marketplace')}">Marketplace →</a></div>
    </div>
    <h2>Your contributions</h2>{''.join(f'<div class="card"><b>{esc(p["title"])}</b><p class="muted">👍 {p["useful_count"]} · ✓ {p["solved_count"]} · {p["status"]}</p></div>' for p in posts) or '<div class="card empty">You have not posted yet.</div>'}</main>
    <aside class="side"><div class="card"><h3>Reputation philosophy</h3><p class="muted">Helpful posts, accurate reports and solved problems build reputation. Spam and false reports reduce it.</p></div></aside></div>"""
    return render_template_string(PAGE, content=content)

@app.route("/admin")
@admin_required
def admin():
    conn=db()
    reports=conn.execute("""SELECT r.*,p.title,u.name FROM reports r JOIN posts p ON p.id=r.post_id JOIN users u ON u.id=r.user_id ORDER BY r.created_at DESC""").fetchall()
    stats=conn.execute("SELECT COUNT(*) posts FROM posts").fetchone()["posts"]
    users=conn.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
    unresolved=conn.execute("SELECT COUNT(*) n FROM posts WHERE status!='Resolved'").fetchone()["n"]
    conn.close()
    rep_html="".join(f'<div class="card"><b>{esc(r["title"])}</b><p class="muted">Reported by {esc(r["name"])} · {esc(r["reason"])}</p><a class="btn danger" href="/admin/delete/{r["post_id"]}">Remove post</a></div>' for r in reports)
    content=f"""<h1>Admin Dashboard</h1><div class="row">
    <div class="metric-card card"><div class="metric">{users}</div><div class="muted">Students</div></div>
    <div class="metric-card card"><div class="metric">{stats}</div><div class="muted">Posts</div></div>
    <div class="metric-card card"><div class="metric">{unresolved}</div><div class="muted">Unresolved</div></div></div>
    <h2>Moderation queue</h2>{rep_html or '<div class="card empty">No reports.</div>'}"""
    return render_template_string(PAGE, content=content)

@app.route("/admin/delete/<int:post_id>")
@admin_required
def admin_delete(post_id):
    conn=db(); conn.execute("DELETE FROM posts WHERE id=?",(post_id,)); conn.commit(); conn.close()
    flash("Post removed."); return redirect(url_for("admin"))

@app.route("/api/feed")
def api_feed():
    conn=db(); rows=conn.execute("SELECT id,title,description,category,location,status,useful_count,created_at FROM posts ORDER BY created_at DESC LIMIT 50").fetchall(); conn.close()
    return jsonify([dict(r) for r in rows])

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
    print("CampusPulse running at http://127.0.0.1:5000")
    app.run(debug=True, host="127.0.0.1", port=5000)
