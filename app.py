"""Expense Tracker REST API (Flask + SQLite).

Endpoints
---------
GET    /health
POST   /expenses
GET    /expenses?category=&month=YYYY-MM&page=&per_page=
GET    /expenses/<id>
PATCH  /expenses/<id>
DELETE /expenses/<id>
GET    /summary?month=YYYY-MM
"""
import sqlite3
from datetime import datetime

from flask import Flask, g, jsonify, request

SCHEMA = """
CREATE TABLE IF NOT EXISTS expenses (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    title    TEXT    NOT NULL,
    amount   REAL    NOT NULL CHECK (amount > 0),
    category TEXT    NOT NULL,
    date     TEXT    NOT NULL,          -- ISO format: YYYY-MM-DD
    note     TEXT
);
CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses (date);
CREATE INDEX IF NOT EXISTS idx_expenses_category ON expenses (category);
"""

REQUIRED_FIELDS = ("title", "amount", "category", "date")
ALLOWED_FIELDS = REQUIRED_FIELDS + ("note",)


def validate(data, partial=False):
    """Check request JSON. Returns (clean_data, errors)."""
    errors = {}
    clean = {}

    if not isinstance(data, dict):
        return {}, {"body": "must be a JSON object"}

    if not partial:
        for field in REQUIRED_FIELDS:
            if field not in data:
                errors[field] = "is required"

    if "title" in data:
        title = data["title"]
        if not isinstance(title, str) or not title.strip():
            errors["title"] = "must be a non-empty string"
        else:
            clean["title"] = title.strip()

    if "amount" in data:
        amount = data["amount"]
        # bool is a subclass of int in Python, so reject it explicitly
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount <= 0:
            errors["amount"] = "must be a number greater than 0"
        else:
            clean["amount"] = float(amount)

    if "category" in data:
        category = data["category"]
        if not isinstance(category, str) or not category.strip():
            errors["category"] = "must be a non-empty string"
        else:
            clean["category"] = category.strip().lower()

    if "date" in data:
        try:
            datetime.strptime(str(data["date"]), "%Y-%m-%d")
            clean["date"] = str(data["date"])
        except ValueError:
            errors["date"] = "must be in YYYY-MM-DD format"

    if "note" in data:
        note = data["note"]
        if note is not None and not isinstance(note, str):
            errors["note"] = "must be a string or null"
        else:
            clean["note"] = note

    return clean, errors


def valid_month(value):
    try:
        datetime.strptime(value, "%Y-%m")
        return True
    except ValueError:
        return False


def create_app(db_path="expenses.db"):
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DB_PATH"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    with app.app_context():
        get_db().executescript(SCHEMA)

    def error(message, status, details=None):
        body = {"error": message}
        if details:
            body["details"] = details
        return jsonify(body), status

    @app.errorhandler(404)
    def not_found(_e):
        return error("resource not found", 404)

    @app.errorhandler(405)
    def method_not_allowed(_e):
        return error("method not allowed", 405)

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    @app.post("/expenses")
    def create_expense():
        data = request.get_json(silent=True)
        clean, errors = validate(data)
        if errors:
            return error("validation failed", 400, errors)

        db = get_db()
        cur = db.execute(
            "INSERT INTO expenses (title, amount, category, date, note) "
            "VALUES (:title, :amount, :category, :date, :note)",
            {**clean, "note": clean.get("note")},
        )
        db.commit()
        row = db.execute("SELECT * FROM expenses WHERE id = ?", (cur.lastrowid,)).fetchone()
        return jsonify(dict(row)), 201

    @app.get("/expenses")
    def list_expenses():
        category = request.args.get("category")
        month = request.args.get("month")
        try:
            page = max(int(request.args.get("page", 1)), 1)
            per_page = min(max(int(request.args.get("per_page", 10)), 1), 100)
        except ValueError:
            return error("page and per_page must be integers", 400)

        if month and not valid_month(month):
            return error("month must be in YYYY-MM format", 400)

        where, params = [], []
        if category:
            where.append("category = ?")
            params.append(category.strip().lower())
        if month:
            where.append("substr(date, 1, 7) = ?")
            params.append(month)
        clause = f"WHERE {' AND '.join(where)}" if where else ""

        db = get_db()
        total = db.execute(f"SELECT COUNT(*) FROM expenses {clause}", params).fetchone()[0]
        rows = db.execute(
            f"SELECT * FROM expenses {clause} ORDER BY date DESC, id DESC LIMIT ? OFFSET ?",
            params + [per_page, (page - 1) * per_page],
        ).fetchall()
        return jsonify(
            {"page": page, "per_page": per_page, "total": total, "items": [dict(r) for r in rows]}
        )

    @app.get("/expenses/<int:expense_id>")
    def get_expense(expense_id):
        row = get_db().execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
        if row is None:
            return error("expense not found", 404)
        return jsonify(dict(row))

    @app.patch("/expenses/<int:expense_id>")
    def update_expense(expense_id):
        data = request.get_json(silent=True)
        clean, errors = validate(data, partial=True)
        if errors:
            return error("validation failed", 400, errors)
        if not clean:
            return error("no valid fields to update", 400)

        db = get_db()
        if db.execute("SELECT 1 FROM expenses WHERE id = ?", (expense_id,)).fetchone() is None:
            return error("expense not found", 404)

        # Column names come from our own ALLOWED_FIELDS whitelist, never from user input.
        assignments = ", ".join(f"{col} = :{col}" for col in clean if col in ALLOWED_FIELDS)
        db.execute(f"UPDATE expenses SET {assignments} WHERE id = :id", {**clean, "id": expense_id})
        db.commit()
        row = db.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
        return jsonify(dict(row))

    @app.delete("/expenses/<int:expense_id>")
    def delete_expense(expense_id):
        db = get_db()
        cur = db.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        db.commit()
        if cur.rowcount == 0:
            return error("expense not found", 404)
        return "", 204

    @app.get("/summary")
    def summary():
        month = request.args.get("month")
        if month and not valid_month(month):
            return error("month must be in YYYY-MM format", 400)

        clause, params = ("WHERE substr(date, 1, 7) = ?", [month]) if month else ("", [])
        db = get_db()
        totals = db.execute(
            f"SELECT COUNT(*) AS n, COALESCE(SUM(amount), 0) AS total FROM expenses {clause}", params
        ).fetchone()
        by_cat = db.execute(
            f"SELECT category, ROUND(SUM(amount), 2) AS total, COUNT(*) AS count "
            f"FROM expenses {clause} GROUP BY category ORDER BY total DESC",
            params,
        ).fetchall()
        return jsonify(
            {
                "month": month,
                "count": totals["n"],
                "total": round(totals["total"], 2),
                "by_category": [dict(r) for r in by_cat],
            }
        )

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
