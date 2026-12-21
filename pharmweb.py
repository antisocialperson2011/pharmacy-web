import csv
import io
import sqlite3
from pathlib import Path
from flask import Flask, Response, g, jsonify, render_template, request

DB = Path(__file__).with_name("pharmweb.db")
LOW_STOCK = 5
app = Flask(__name__)
app.json.ensure_ascii = False

SCHEMA = """
CREATE TABLE IF NOT EXISTS medicines(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, price REAL NOT NULL CHECK(price > 0),
  qty INTEGER NOT NULL DEFAULT 0 CHECK(qty >= 0));
CREATE TABLE IF NOT EXISTS sales(
  id INTEGER PRIMARY KEY, medicine_id INTEGER, qty INTEGER, total REAL,
  created TEXT DEFAULT CURRENT_TIMESTAMP);
"""

def init_db():
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    if not con.execute("SELECT 1 FROM medicines").fetchone():
        con.executemany("INSERT INTO medicines(name, price, qty) VALUES(?,?,?)",
                        [("Парацетамол 500 мг", 45, 40), ("Ибупрофен 200 мг", 80, 3),
                         ("Лоратадин 10 мг", 120, 15), ("Активированный уголь", 30, 60)])
    con.commit()
    con.close()

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_):
    con = g.pop("db", None)
    if con:
        con.close()

def rows(sql, *args):
    return [dict(r) for r in db().execute(sql, args)]

def error(message, code=400):
    return jsonify(error=message), code

def positive_int(value):
    return type(value) is int and 0 < value <= 100000

@app.get("/")
def index():
    return render_template("pharmweb.html")

@app.get("/api/stock")
def stock():
    q = request.args.get("q", "").casefold()
    data = rows("SELECT * FROM medicines ORDER BY name")
    # поиск в Python: LIKE в SQLite не игнорирует регистр кириллицы
    return jsonify([r for r in data if q in r["name"].casefold()])

@app.post("/api/medicines")
def add_medicine():
    d = request.get_json(silent=True) or {}
    name, price = str(d.get("name", "")).strip(), d.get("price")
    if not name or type(price) not in (int, float) or not 0 < price < 1e7:
        return error("Укажите название и цену больше нуля")
    with db() as con:
        cur = con.execute("INSERT INTO medicines(name, price) VALUES(?,?)", (name, price))
    return jsonify(id=cur.lastrowid), 201

def read_operation():
    d = request.get_json(silent=True) or {}
    values = [d.get(k) for k in ("medicine_id", "qty")]
    return values if all(positive_int(v) for v in values) else None

@app.post("/api/supplies")
def supply():
    op = read_operation()
    if not op:
        return error("Количество должно быть целым числом больше нуля")
    mid, qty = op
    with db() as con:
        cur = con.execute("UPDATE medicines SET qty = qty + ? WHERE id=?", (qty, mid))
    if not cur.rowcount:
        return error("Лекарство не найдено", 404)
    return jsonify(ok=True), 201

@app.post("/api/sales")
def sale():
    op = read_operation()
    if not op:
        return error("Количество должно быть целым числом больше нуля")
    mid, qty = op
    with db() as con:  # одна транзакция: списание и запись продажи
        cur = con.execute("UPDATE medicines SET qty = qty - ? WHERE id=? AND qty >= ?", (qty, mid, qty))
        if not cur.rowcount:
            return error("Недостаточно товара на складе", 409)
        total = round(con.execute("SELECT price FROM medicines WHERE id=?", (mid,)).fetchone()[0] * qty, 2)
        con.execute("INSERT INTO sales(medicine_id, qty, total) VALUES(?,?,?)", (mid, qty, total))
    return jsonify(total=total), 201

@app.get("/api/reports/low-stock")
def low_stock():
    return jsonify(rows("SELECT name, qty FROM medicines WHERE qty < ? ORDER BY qty", LOW_STOCK))

# начало календарного периода по местному времени (неделя с понедельника)
PERIODS = {
    "day": "date('now', 'localtime')",
    "week": "date('now', 'localtime', 'weekday 0', '-6 days')",
    "month": "date('now', 'localtime', 'start of month')",
    "year": "date('now', 'localtime', 'start of year')",
    "all": "'0000-01-01'",
}

@app.get("/api/reports/sales")
def sales_report():
    period = request.args.get("period", "day")
    if period not in PERIODS:
        return error("Период: day, week, month, year или all")
    items = rows(f"""SELECT m.name, SUM(s.qty) qty, ROUND(SUM(s.total), 2) total
                     FROM sales s JOIN medicines m ON m.id = s.medicine_id
                     WHERE date(s.created, 'localtime') >= {PERIODS[period]}
                     GROUP BY m.id ORDER BY total DESC""")
    return jsonify(items=items, qty=sum(i["qty"] for i in items),
                   total=round(sum(i["total"] for i in items), 2))

@app.get("/add")
def add_page():
    return render_template("pharmweb_add.html")

@app.get("/low")
def low_page():
    return render_template("pharmweb_low.html")

@app.get("/sales")
def sales_page():
    return render_template("pharmweb_sales.html")

@app.post("/api/sales/undo")
def undo_sale():
    if not request.is_json:
        return error("Нужен JSON-запрос")
    with db() as con:
        last = con.execute("SELECT * FROM sales ORDER BY id DESC LIMIT 1").fetchone()
        if not last or not con.execute("DELETE FROM sales WHERE id=?", (last["id"],)).rowcount:
            return error("Отменять нечего", 404)
        con.execute("UPDATE medicines SET qty = qty + ? WHERE id=?", (last["qty"], last["medicine_id"]))
    return jsonify(total=last["total"])

@app.get("/api/reports/sales.csv")
def sales_csv():
    period = request.args.get("period", "day")
    if period not in PERIODS:
        return error("Неизвестный период")
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(["Дата", "Лекарство", "Количество", "Сумма"])
    for r in rows(f"""SELECT datetime(s.created, 'localtime') d, m.name, s.qty, s.total
                      FROM sales s JOIN medicines m ON m.id = s.medicine_id
                      WHERE date(s.created, 'localtime') >= {PERIODS[period]} ORDER BY s.id"""):
        name = r["name"]
        if name.startswith(("=", "+", "-", "@")):  # защита от формул в Excel
            name = "'" + name
        w.writerow([r["d"], name, r["qty"], str(r["total"]).replace(".", ",")])
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=sales_{period}.csv"})

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
