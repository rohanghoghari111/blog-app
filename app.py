from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import datetime

app = Flask(__name__)
app.secret_key = "super-secret-blog-key"

# ---------------- DATABASE ----------------
def get_db():
    conn = sqlite3.connect("blog.db")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()

    # USERS
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'user',
            bio TEXT,
            joined_at TEXT
        )
    """)

    # POSTS
    conn.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            content TEXT,
            category TEXT,
            status TEXT DEFAULT 'published',
            created_at TEXT,
            user_id INTEGER
        )
    """)

    # COMMENTS
    conn.execute("""
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT,
            created_at TEXT,
            user_id INTEGER,
            post_id INTEGER
        )
    """)

    # LIKES
    conn.execute("""
        CREATE TABLE IF NOT EXISTS likes (
            user_id INTEGER,
            post_id INTEGER,
            UNIQUE(user_id, post_id)
        )
    """)

    conn.commit()
    conn.close()

# ---------------- DECORATORS ----------------
def login_required(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrap

def admin_required(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        if session.get("role") != "admin":
            flash("Admin only", "error")
            return redirect(url_for("index"))
        return f(*args, **kwargs)
    return wrap

# ---------------- HOME ----------------
@app.route("/")
def index():
    search = request.args.get("search", "")
    page = int(request.args.get("page", 1))
    limit = 5
    offset = (page - 1) * limit

    conn = get_db()
    posts = conn.execute("""
        SELECT posts.*, users.username,
        (SELECT COUNT(*) FROM likes WHERE likes.post_id = posts.id) as like_count
        FROM posts
        JOIN users ON users.id = posts.user_id
        WHERE status='published'
        AND (title LIKE ? OR content LIKE ? OR username LIKE ?)
        ORDER BY posts.id DESC
        LIMIT ? OFFSET ?
    """, (f"%{search}%", f"%{search}%", f"%{search}%", limit, offset)).fetchall()

    conn.close()
    return render_template("index.html", posts=posts, page=page)

# ---------------- REGISTER ----------------
@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password_hash = generate_password_hash(request.form["password"])

        conn = get_db()
        conn.execute(
            "INSERT INTO users (username, password_hash, joined_at) VALUES (?,?,?)",
            (username, password_hash, datetime.now().strftime("%d-%m-%Y"))
        )
        conn.commit()
        conn.close()

        return redirect(url_for("login"))

    return render_template("register.html")

# ---------------- LOGIN ----------------
@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE username=?",
            (username,)
        ).fetchone()
        conn.close()

        if user is None:
            flash("User not found", "error")
            return redirect(url_for("login"))

        if not check_password_hash(user["password_hash"], password):
            flash("Wrong password", "error")
            return redirect(url_for("login"))

        # ✅ SUCCESS LOGIN
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["role"] = user["role"]

        flash("Login successful", "success")
        return redirect(url_for("index"))

    return render_template("login.html")



# ---------------- LOGOUT ----------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# ---------------- CREATE POST ----------------
@app.route("/create", methods=["GET","POST"])
@login_required
def create():
    if request.method == "POST":
        conn = get_db()
        conn.execute("""
            INSERT INTO posts (title,content,category,status,created_at,user_id)
            VALUES (?,?,?,?,?,?)
        """, (
            request.form["title"],
            request.form["content"],
            request.form["category"],
            request.form["status"],   # published / draft
            datetime.now().strftime("%d-%m-%Y %H:%M"),
            session["user_id"]
        ))
        conn.commit()
        conn.close()
        return redirect(url_for("index"))

    return render_template("create.html")

# ---------------- EDIT ----------------
@app.route("/edit/<int:id>", methods=["GET","POST"])
@login_required
def edit(id):
    conn = get_db()
    post = conn.execute("SELECT * FROM posts WHERE id=?", (id,)).fetchone()

    if post["user_id"] != session["user_id"]:
        return redirect(url_for("index"))

    if request.method == "POST":
        conn.execute("""
            UPDATE posts SET title=?,content=?,category=?,status=? WHERE id=?
        """, (
            request.form["title"],
            request.form["content"],
            request.form["category"],
            request.form["status"],
            id
        ))
        conn.commit()
        conn.close()
        return redirect(url_for("index"))

    conn.close()
    return render_template("edit.html", post=post)

# ---------------- DELETE ----------------
@app.route("/delete/<int:id>")
@login_required
def delete(id):
    conn = get_db()
    conn.execute("DELETE FROM posts WHERE id=? AND user_id=?", (id, session["user_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("index"))

# ---------------- COMMENTS ----------------
@app.route("/comment/<int:post_id>", methods=["POST"])
@login_required
def comment(post_id):
    conn = get_db()
    conn.execute("""
        INSERT INTO comments (content,created_at,user_id,post_id)
        VALUES (?,?,?,?)
    """, (
        request.form["content"],
        datetime.now().strftime("%d-%m-%Y %H:%M"),
        session["user_id"],
        post_id
    ))
    conn.commit()
    conn.close()
    return redirect(url_for("index"))

# ---------------- LIKE ----------------
@app.route("/like/<int:post_id>")
@login_required
def like(post_id):
    conn = get_db()
    try:
        conn.execute("INSERT INTO likes (user_id,post_id) VALUES (?,?)",
                     (session["user_id"], post_id))
        conn.commit()
    except:
        pass
    conn.close()
    return redirect(url_for("index"))

# ---------------- ADMIN DASHBOARD ----------------
@app.route("/admin")
@admin_required
def admin():
    conn = get_db()
    stats = {
        "users": conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        "posts": conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0],
        "comments": conn.execute("SELECT COUNT(*) FROM comments").fetchone()[0]
    }
    conn.close()
    return render_template("admin.html", stats=stats)

# ---------------- DARK MODE ----------------
@app.route("/theme")
def theme():
    session["theme"] = "dark" if session.get("theme") != "dark" else "light"
    return redirect(request.referrer or "/")

# ---------------- RUN ----------------
if __name__ == "__main__":
    init_db()
    app.run(debug=True)

