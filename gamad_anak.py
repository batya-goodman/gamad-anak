import os
import random
import re
import secrets
import sqlite3
from urllib.parse import quote

from flask import Flask, request, render_template, abort, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
קור

DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gamad.db")
COFFEE_URL = "https://paypal.me/BgSystemDev"

app = Flask(__name__)


@app.context_processor
def inject_coffee():
    return {"coffee_url": COFFEE_URL}


def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS games (
            id   INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            pin  TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS participants (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id   INTEGER NOT NULL,
            name      TEXT NOT NULL,
            pin_hash  TEXT,
            target_id INTEGER,
            FOREIGN KEY (game_id) REFERENCES games(id),
            UNIQUE (game_id, name)
        )
    """)
    conn.commit()
    conn.close()


init_db()


def draw(ids):
    order = list(ids)
    random.shuffle(order)
    n = len(order)
    pairs = {}
    for i in range(n):
        giver = order[i]
        receiver = order[(i + 1) % n]
        pairs[giver] = receiver
    return pairs


def find_game(conn, code):
    game = conn.execute("SELECT * FROM games WHERE code = ?", (code,)).fetchone()
    if game is None:
        abort(404)
    return game


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/new")
def new_game():
    return render_template("home.html")


@app.route("/find", methods=["POST"])
def find():
    text = request.form.get("game", "").strip()
    match = re.search(r"/game/([\w-]+)", text)
    code = match.group(1) if match else text

    conn = get_db()
    try:
        game = conn.execute("SELECT id FROM games WHERE code = ?", (code,)).fetchone()
    finally:
        conn.close()

    if game is None:
        return render_template("index.html", error="לא מצאנו משחק כזה. כדאי לבדוק את הקישור או את הקוד", game=text)

    return redirect(url_for("join", code=code))


@app.route("/create", methods=["POST"])
def create_game():
    game_name = request.form.get("game_name", "").strip()
    pin = request.form.get("pin", "").strip()
    names = [n.strip() for n in request.form.getlist("names") if n.strip()]

    error = None
    if not game_name or not pin:
        error = "חובה למלא שם משחק וסיסמה"
    elif len(names) < 3:
        error = "צריך לפחות 3 משתתפים"
    elif len(set(names)) != len(names):
        error = "יש שם שמופיע פעמיים. כדאי להוסיף שם משפחה כדי להבדיל"

    if error:
        return render_template("home.html", error=error, game_name=game_name, pin=pin, names=names)

    code = secrets.token_urlsafe(6)
    conn = get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO games (code, name, pin) VALUES (?, ?, ?)",
            (code, game_name, pin)
        )
        game_id = cursor.lastrowid

        conn.executemany(
            "INSERT INTO participants (game_id, name) VALUES (?, ?)",
            [(game_id, name) for name in names]
        )

        rows = conn.execute(
            "SELECT id FROM participants WHERE game_id = ?", (game_id,)
        ).fetchall()
        ids = [row["id"] for row in rows]

        for giver, receiver in draw(ids).items():
            conn.execute(
                "UPDATE participants SET target_id = ? WHERE id = ?",
                (receiver, giver)
            )

        conn.commit()
    finally:
        conn.close()

    return redirect(url_for("invite", code=code))


@app.route("/game/<code>/invite")
def invite(code):
    conn = get_db()
    try:
        game = find_game(conn, code)
    finally:
        conn.close()

    link = url_for("join", code=code, _external=True)
    message = (
        f"🎁 הוזמנתם למשחק גמד וענק: {game['name']}\n"
        f"\n"
        f"👉 להצטרפות: {link}\n"
        f"🔑 סיסמה: {game['pin']}\n"
        f"🏠 או דרך דף הבית עם קוד המשחק: {game['code']}"
    )
    whatsapp = "https://api.whatsapp.com/send?text=" + quote(message)
    return render_template("invite.html", game=game, link=link, message=message, whatsapp=whatsapp)


@app.route("/game/<code>", methods=["GET", "POST"])
def join(code):
    conn = get_db()
    try:
        game = find_game(conn, code)
        names = conn.execute(
            "SELECT name, pin_hash IS NULL AS is_new FROM participants WHERE game_id = ? ORDER BY name",
            (game["id"],)
        ).fetchall()

        if request.method == "GET":
            return render_template("join.html", game=game, names=names)

        name = request.form.get("name", "")
        pin = request.form.get("pin", "").strip()
        personal = request.form.get("personal", "")
        confirm = request.form.get("confirm", "")

        me = conn.execute(
            "SELECT * FROM participants WHERE game_id = ? AND name = ?",
            (game["id"], name)
        ).fetchone()

        error = None
        first_time = False

        if me is None or pin != game["pin"]:
            error = "הסיסמה או הקוד האישי לא נכונים"
        elif len(personal) < 4:
            error = "הקוד האישי צריך להיות לפחות 4 תווים"
        elif me["pin_hash"] is None and confirm != personal:
            error = "הקוד האישי והאימות לא זהים. נסו שוב"
        elif me["pin_hash"] is None:
            cursor = conn.execute(
                "UPDATE participants SET pin_hash = ? WHERE id = ? AND pin_hash IS NULL",
                (generate_password_hash(personal), me["id"])
            )
            conn.commit()
            if cursor.rowcount == 1:
                first_time = True
            else:
                error = "הסיסמה או הקוד האישי לא נכונים"
        elif not check_password_hash(me["pin_hash"], personal):
            error = "הסיסמה או הקוד האישי לא נכונים"

        if error:
            return render_template("join.html", game=game, names=names, error=error, selected=name)

        target = conn.execute(
            "SELECT name FROM participants WHERE id = ?", (me["target_id"],)
        ).fetchone()

        return render_template(
            "result.html", game=game, me=me["name"], target=target["name"], first_time=first_time
        )
    finally:
        conn.close()


if __name__ == "__main__":
    app.run(debug=True)
