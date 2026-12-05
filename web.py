import asyncio
import csv
import hashlib
import hmac
import io
import os
import sqlite3
import threading
import time

from flask import Flask, Response, jsonify, redirect, render_template, request, session

DB_PATH = os.environ.get("DB_PATH", "shinomontazh.db")
APP_PASSWORD = os.environ.get("APP_PASSWORD", "")
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or hashlib.sha256(
    ("shinomontazh-session:" + APP_PASSWORD).encode()
).hexdigest()
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=bool(os.environ.get("RAILWAY_ENVIRONMENT")),
    PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 30,
)


@app.before_request
def require_login():
    if request.endpoint in ("login", "healthz"):
        return None
    if session.get("ok") is True:
        return None
    if request.path.startswith("/api/") or request.path == "/export.csv":
        return jsonify(error="Требуется вход"), 401
    return redirect("/login")


@app.get("/healthz")
def healthz():
    return "ok"


@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        given = request.form.get("password", "")
        if APP_PASSWORD and hmac.compare_digest(given.encode(), APP_PASSWORD.encode()):
            session.clear()
            session.permanent = True
            session["ok"] = True
            return redirect("/")
        time.sleep(1)
        error = "Неверный пароль"
    if not APP_PASSWORD:
        error = "Пароль не настроен на сервере (APP_PASSWORD)"
    return render_template("login.html", error=error), (401 if error else 200)


@app.post("/logout")
def logout():
    session.clear()
    return redirect("/login")


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT, phone TEXT UNIQUE, car TEXT, tires TEXT)"""
        )
        cols = [r["name"] for r in c.execute("PRAGMA table_info(clients)")]
        if "created_at" not in cols:
            c.execute("ALTER TABLE clients ADD COLUMN created_at TEXT")
            c.execute("UPDATE clients SET created_at = datetime('now') WHERE created_at IS NULL")
        if "notes" not in cols:
            c.execute("ALTER TABLE clients ADD COLUMN notes TEXT")


def clean(data):
    return {k: (data.get(k) or "").strip() for k in ("name", "phone", "car", "tires", "notes")}


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/clients")
def list_clients():
    q = f"%{request.args.get('q', '').strip()}%"
    with db() as c:
        rows = c.execute(
            """SELECT * FROM clients
               WHERE name LIKE ? OR phone LIKE ? OR car LIKE ? OR tires LIKE ? OR notes LIKE ?
               ORDER BY id DESC""",
            (q, q, q, q, q),
        ).fetchall()
        total = c.execute("SELECT COUNT(*) FROM clients").fetchone()[0]
    return jsonify(total=total, clients=[dict(r) for r in rows])


@app.get("/export.csv")
def export_csv():
    with db() as c:
        rows = c.execute(
            "SELECT id, name, phone, car, tires, notes, created_at FROM clients ORDER BY id"
        ).fetchall()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["id", "name", "phone", "car", "tires", "notes", "created_at_utc"])
    w.writerows([tuple(r) for r in rows])
    # BOM so Excel opens Cyrillic correctly
    return Response(
        "\ufeff" + out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=clients.csv"},
    )


@app.post("/api/clients")
def add_client():
    d = clean(request.get_json(force=True))
    if not d["name"] or not d["phone"]:
        return jsonify(error="Имя и телефон обязательны"), 400
    try:
        with db() as c:
            c.execute(
                "INSERT INTO clients (name, phone, car, tires, notes, created_at) VALUES (:name,:phone,:car,:tires,:notes,datetime('now'))", d
            )
    except sqlite3.IntegrityError:
        return jsonify(error="Клиент с таким телефоном уже есть"), 409
    return jsonify(ok=True), 201


@app.put("/api/clients/<int:cid>")
def edit_client(cid):
    d = clean(request.get_json(force=True))
    if not d["name"] or not d["phone"]:
        return jsonify(error="Имя и телефон обязательны"), 400
    try:
        with db() as c:
            c.execute(
                "UPDATE clients SET name=:name, phone=:phone, car=:car, tires=:tires, notes=:notes WHERE id=:id",
                {**d, "id": cid},
            )
    except sqlite3.IntegrityError:
        return jsonify(error="Клиент с таким телефоном уже есть"), 409
    return jsonify(ok=True)


@app.delete("/api/clients/<int:cid>")
def delete_client(cid):
    with db() as c:
        c.execute("DELETE FROM clients WHERE id=?", (cid,))
    return jsonify(ok=True)


def run_bot():
    import bot

    asyncio.set_event_loop(asyncio.new_event_loop())
    bot.main(threaded=True)


init_db()

if __name__ == "__main__":
    if os.environ.get("BOT_TOKEN"):
        threading.Thread(target=run_bot, daemon=True).start()
    from waitress import serve

    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
