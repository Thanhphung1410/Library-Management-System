from __future__ import annotations

import os
import sqlite3
from datetime import datetime, date
from functools import wraps

from flask import Flask, g, redirect, render_template, request, session, url_for, flash
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "library.db")

app = Flask(__name__)
app.config["SECRET_KEY"] = "dev-secret-change-me"


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(_exc: Exception | None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    db = get_db()
    with open(os.path.join(BASE_DIR, "schema.sql"), "r", encoding="utf-8") as f:
        db.executescript(f.read())
    db.commit()



def ensure_default_admin() -> None:
    db = get_db()
    cur = db.execute("SELECT COUNT(*) AS c FROM users")
    if cur.fetchone()["c"] == 0:
        db.execute(
            "INSERT INTO users (username, password_hash, full_name, role) VALUES (?, ?, ?, ?)",
            ("admin", generate_password_hash("admin123"), "Administrator", "admin"),
        )
        db.commit()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            flash("Admin access required.")
            return redirect(url_for("dashboard"))
        return view(*args, **kwargs)

    return wrapped


@app.route("/init-db")
def init_db_route():
    init_db()
    ensure_default_admin()
    return "DB initialized. Default admin: admin/admin123"


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["role"] = user["role"]
            session["full_name"] = user["full_name"]
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.")
    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    db = get_db()
    stats = {
        "readers": db.execute("SELECT COUNT(*) AS c FROM readers").fetchone()["c"],
        "titles": db.execute("SELECT COUNT(*) AS c FROM titles").fetchone()["c"],
        "copies": db.execute("SELECT COUNT(*) AS c FROM copies").fetchone()["c"],
        "active_loans": db.execute(
            "SELECT COUNT(*) AS c FROM loans WHERE status = 'borrowed'"
        ).fetchone()["c"],
    }
    return render_template("dashboard.html", stats=stats)


@app.route("/readers")
@login_required
def readers_list():
    db = get_db()
    readers = db.execute("SELECT * FROM readers ORDER BY id DESC").fetchall()
    return render_template("readers_list.html", readers=readers)


@app.route("/readers/new", methods=["GET", "POST"])
@login_required
def readers_new():
    if request.method == "POST":
        data = (
            request.form.get("full_name", "").strip(),
            request.form.get("class_name", "").strip(),
            request.form.get("birth_date", "").strip(),
            request.form.get("gender", "").strip(),
        )
        db = get_db()
        db.execute(
            "INSERT INTO readers (full_name, class_name, birth_date, gender) VALUES (?, ?, ?, ?)",
            data,
        )
        db.commit()
        return redirect(url_for("readers_list"))
    return render_template("reader_form.html", reader=None)


@app.route("/readers/<int:reader_id>/edit", methods=["GET", "POST"])
@login_required
def readers_edit(reader_id: int):
    db = get_db()
    reader = db.execute("SELECT * FROM readers WHERE id = ?", (reader_id,)).fetchone()
    if not reader:
        return redirect(url_for("readers_list"))
    if request.method == "POST":
        db.execute(
            "UPDATE readers SET full_name = ?, class_name = ?, birth_date = ?, gender = ? WHERE id = ?",
            (
                request.form.get("full_name", "").strip(),
                request.form.get("class_name", "").strip(),
                request.form.get("birth_date", "").strip(),
                request.form.get("gender", "").strip(),
                reader_id,
            ),
        )
        db.commit()
        return redirect(url_for("readers_list"))
    return render_template("reader_form.html", reader=reader)


@app.route("/readers/<int:reader_id>/delete", methods=["POST"])
@login_required
def readers_delete(reader_id: int):
    db = get_db()
    db.execute("DELETE FROM readers WHERE id = ?", (reader_id,))
    db.commit()
    return redirect(url_for("readers_list"))


@app.route("/categories")
@login_required
def categories_list():
    db = get_db()
    categories = db.execute("SELECT * FROM categories ORDER BY id DESC").fetchall()
    return render_template("categories_list.html", categories=categories)


@app.route("/categories/new", methods=["GET", "POST"])
@login_required
def categories_new():
    if request.method == "POST":
        db = get_db()
        db.execute(
            "INSERT INTO categories (name, description) VALUES (?, ?)",
            (request.form.get("name", "").strip(), request.form.get("description", "").strip()),
        )
        db.commit()
        return redirect(url_for("categories_list"))
    return render_template("category_form.html", category=None)


@app.route("/categories/<int:category_id>/edit", methods=["GET", "POST"])
@login_required
def categories_edit(category_id: int):
    db = get_db()
    category = db.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
    if not category:
        return redirect(url_for("categories_list"))
    if request.method == "POST":
        db.execute(
            "UPDATE categories SET name = ?, description = ? WHERE id = ?",
            (
                request.form.get("name", "").strip(),
                request.form.get("description", "").strip(),
                category_id,
            ),
        )
        db.commit()
        return redirect(url_for("categories_list"))
    return render_template("category_form.html", category=category)


@app.route("/categories/<int:category_id>/delete", methods=["POST"])
@login_required
def categories_delete(category_id: int):
    db = get_db()
    db.execute("DELETE FROM categories WHERE id = ?", (category_id,))
    db.commit()
    return redirect(url_for("categories_list"))


@app.route("/titles")
@login_required
def titles_list():
    db = get_db()
    titles = db.execute(
        """
        SELECT t.*, c.name AS category_name,
               (SELECT COUNT(*) FROM copies cp WHERE cp.title_id = t.id) AS total_copies
        FROM titles t
        LEFT JOIN categories c ON c.id = t.category_id
        ORDER BY t.id DESC
        """
    ).fetchall()
    return render_template("titles_list.html", titles=titles)


@app.route("/titles/new", methods=["GET", "POST"])
@login_required
def titles_new():
    db = get_db()
    categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()
    if request.method == "POST":
        db.execute(
            """
            INSERT INTO titles (category_id, name, publisher, pages, size, author)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                request.form.get("category_id") or None,
                request.form.get("name", "").strip(),
                request.form.get("publisher", "").strip(),
                request.form.get("pages") or None,
                request.form.get("size", "").strip(),
                request.form.get("author", "").strip(),
            ),
        )
        db.commit()
        return redirect(url_for("titles_list"))
    return render_template("title_form.html", title=None, categories=categories)


@app.route("/titles/<int:title_id>/edit", methods=["GET", "POST"])
@login_required
def titles_edit(title_id: int):
    db = get_db()
    title = db.execute("SELECT * FROM titles WHERE id = ?", (title_id,)).fetchone()
    if not title:
        return redirect(url_for("titles_list"))
    categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()
    if request.method == "POST":
        db.execute(
            """
            UPDATE titles
            SET category_id = ?, name = ?, publisher = ?, pages = ?, size = ?, author = ?
            WHERE id = ?
            """,
            (
                request.form.get("category_id") or None,
                request.form.get("name", "").strip(),
                request.form.get("publisher", "").strip(),
                request.form.get("pages") or None,
                request.form.get("size", "").strip(),
                request.form.get("author", "").strip(),
                title_id,
            ),
        )
        db.commit()
        return redirect(url_for("titles_list"))
    return render_template("title_form.html", title=title, categories=categories)


@app.route("/titles/<int:title_id>/delete", methods=["POST"])
@login_required
def titles_delete(title_id: int):
    db = get_db()
    db.execute("DELETE FROM titles WHERE id = ?", (title_id,))
    db.commit()
    return redirect(url_for("titles_list"))


@app.route("/copies")
@login_required
def copies_list():
    db = get_db()
    copies = db.execute(
        """
        SELECT cp.*, t.name AS title_name
        FROM copies cp
        JOIN titles t ON t.id = cp.title_id
        ORDER BY cp.id DESC
        """
    ).fetchall()
    return render_template("copies_list.html", copies=copies)


@app.route("/copies/new", methods=["GET", "POST"])
@login_required
def copies_new():
    db = get_db()
    titles = db.execute("SELECT * FROM titles ORDER BY name").fetchall()
    if request.method == "POST":
        db.execute(
            "INSERT INTO copies (title_id, status, received_date) VALUES (?, ?, ?)",
            (
                request.form.get("title_id"),
                request.form.get("status", "available"),
                request.form.get("received_date", "").strip(),
            ),
        )
        db.commit()
        return redirect(url_for("copies_list"))
    return render_template("copy_form.html", copy=None, titles=titles)


@app.route("/copies/<int:copy_id>/edit", methods=["GET", "POST"])
@login_required
def copies_edit(copy_id: int):
    db = get_db()
    copy = db.execute("SELECT * FROM copies WHERE id = ?", (copy_id,)).fetchone()
    if not copy:
        return redirect(url_for("copies_list"))
    titles = db.execute("SELECT * FROM titles ORDER BY name").fetchall()
    if request.method == "POST":
        db.execute(
            "UPDATE copies SET title_id = ?, status = ?, received_date = ? WHERE id = ?",
            (
                request.form.get("title_id"),
                request.form.get("status", "available"),
                request.form.get("received_date", "").strip(),
                copy_id,
            ),
        )
        db.commit()
        return redirect(url_for("copies_list"))
    return render_template("copy_form.html", copy=copy, titles=titles)


@app.route("/copies/<int:copy_id>/delete", methods=["POST"])
@login_required
def copies_delete(copy_id: int):
    db = get_db()
    db.execute("DELETE FROM copies WHERE id = ?", (copy_id,))
    db.commit()
    return redirect(url_for("copies_list"))


@app.route("/loans")
@login_required
def loans_list():
    db = get_db()
    loans = db.execute(
        """
        SELECT l.*, r.full_name AS reader_name, u.full_name AS librarian_name,
               cp.id AS copy_code, t.name AS title_name
        FROM loans l
        JOIN readers r ON r.id = l.reader_id
        JOIN users u ON u.id = l.librarian_id
        JOIN copies cp ON cp.id = l.copy_id
        JOIN titles t ON t.id = cp.title_id
        ORDER BY l.id DESC
        """
    ).fetchall()
    return render_template("loans_list.html", loans=loans)


@app.route("/loans/new", methods=["GET", "POST"])
@login_required
def loans_new():
    db = get_db()
    readers = db.execute("SELECT * FROM readers ORDER BY full_name").fetchall()
    copies = db.execute(
        """
        SELECT cp.id, t.name AS title_name
        FROM copies cp
        JOIN titles t ON t.id = cp.title_id
        WHERE cp.status = 'available'
        ORDER BY t.name
        """
    ).fetchall()

    if request.method == "POST":
        reader_id = int(request.form.get("reader_id"))
        copy_id = int(request.form.get("copy_id"))

        active = db.execute(
            "SELECT COUNT(*) AS c FROM loans WHERE reader_id = ? AND status = 'borrowed'",
            (reader_id,),
        ).fetchone()["c"]
        if active > 0:
            flash("Reader already has an active loan.")
            return redirect(url_for("loans_new"))

        copy_status = db.execute("SELECT status FROM copies WHERE id = ?", (copy_id,)).fetchone()
        if not copy_status or copy_status["status"] != "available":
            flash("Selected copy is not available.")
            return redirect(url_for("loans_new"))

        db.execute(
            """
            INSERT INTO loans (copy_id, reader_id, librarian_id, borrow_date, status)
            VALUES (?, ?, ?, ?, 'borrowed')
            """,
            (copy_id, reader_id, session["user_id"], date.today().isoformat()),
        )
        db.execute("UPDATE copies SET status = 'borrowed' WHERE id = ?", (copy_id,))
        db.commit()
        return redirect(url_for("loans_list"))

    return render_template("loan_form.html", readers=readers, copies=copies)


@app.route("/loans/<int:loan_id>/return", methods=["POST"])
@login_required
def loans_return(loan_id: int):
    db = get_db()
    loan = db.execute("SELECT * FROM loans WHERE id = ?", (loan_id,)).fetchone()
    if not loan:
        return redirect(url_for("loans_list"))
    if loan["status"] != "borrowed":
        return redirect(url_for("loans_list"))

    db.execute(
        "UPDATE loans SET status = 'returned', return_date = ? WHERE id = ?",
        (date.today().isoformat(), loan_id),
    )
    db.execute("UPDATE copies SET status = 'available' WHERE id = ?", (loan["copy_id"],))
    db.commit()
    return redirect(url_for("loans_list"))


@app.route("/reports")
@login_required
def reports():
    db = get_db()
    top_titles = db.execute(
        """
        SELECT t.name, COUNT(*) AS borrow_count
        FROM loans l
        JOIN copies cp ON cp.id = l.copy_id
        JOIN titles t ON t.id = cp.title_id
        GROUP BY t.id
        ORDER BY borrow_count DESC
        LIMIT 10
        """
    ).fetchall()

    unreturned = db.execute(
        """
        SELECT r.full_name, r.class_name, l.borrow_date, t.name AS title_name
        FROM loans l
        JOIN readers r ON r.id = l.reader_id
        JOIN copies cp ON cp.id = l.copy_id
        JOIN titles t ON t.id = cp.title_id
        WHERE l.status = 'borrowed'
        ORDER BY l.borrow_date ASC
        """
    ).fetchall()

    return render_template("reports.html", top_titles=top_titles, unreturned=unreturned)


@app.route("/users")
@admin_required
def users_list():
    db = get_db()
    users = db.execute("SELECT * FROM users ORDER BY id DESC").fetchall()
    return render_template("users_list.html", users=users)


@app.route("/users/new", methods=["GET", "POST"])
@admin_required
def users_new():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        db.execute(
            "INSERT INTO users (username, password_hash, full_name, role) VALUES (?, ?, ?, ?)",
            (
                username,
                generate_password_hash(password),
                request.form.get("full_name", "").strip(),
                request.form.get("role", "librarian"),
            ),
        )
        db.commit()
        return redirect(url_for("users_list"))
    return render_template("user_form.html", user=None)


@app.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@admin_required
def users_edit(user_id: int):
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        return redirect(url_for("users_list"))
    if request.method == "POST":
        password = request.form.get("password", "")
        if password:
            db.execute(
                "UPDATE users SET username = ?, full_name = ?, role = ?, password_hash = ? WHERE id = ?",
                (
                    request.form.get("username", "").strip(),
                    request.form.get("full_name", "").strip(),
                    request.form.get("role", "librarian"),
                    generate_password_hash(password),
                    user_id,
                ),
            )
        else:
            db.execute(
                "UPDATE users SET username = ?, full_name = ?, role = ? WHERE id = ?",
                (
                    request.form.get("username", "").strip(),
                    request.form.get("full_name", "").strip(),
                    request.form.get("role", "librarian"),
                    user_id,
                ),
            )
        db.commit()
        return redirect(url_for("users_list"))
    return render_template("user_form.html", user=user)


@app.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def users_delete(user_id: int):
    db = get_db()
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()
    return redirect(url_for("users_list"))


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        with app.app_context():
            init_db()
            ensure_default_admin()
    app.run(debug=True)
