from flask import Flask, request, jsonify, render_template
import sqlite3
from datetime import datetime, timedelta

app = Flask(__name__)
DB = "db.sqlite"


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


# 🔹 INIT DB
def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS employees (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employee_id INTEGER,
        date TEXT,
        check_in_time TEXT,
        status TEXT,
        UNIQUE(employee_id, date)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS holidays (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT UNIQUE,
        reason TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)

    cur.execute("INSERT OR IGNORE INTO settings VALUES ('office_time', '09:00')")

    conn.commit()
    conn.close()


# 🔹 HOME
@app.route('/')
def home():
    return render_template("index.html")


# 🔹 GET EMPLOYEES
@app.route('/employees')
def employees():
    conn = get_db()
    cur = conn.cursor()

    today = datetime.now().strftime("%Y-%m-%d")

    cur.execute("""
    SELECT e.id, e.name, COALESCE(a.status, 'Absent') as status
    FROM employees e
    LEFT JOIN attendance a
    ON e.id = a.employee_id AND a.date = ?
    """, (today,))

    data = [dict(row) for row in cur.fetchall()]
    conn.close()

    return jsonify(data)


# 🔹 ADD EMPLOYEE
@app.route('/add_employee', methods=['POST'])
def add_employee():
    name = request.json.get('name')

    conn = get_db()
    cur = conn.cursor()

    cur.execute("INSERT INTO employees (name) VALUES (?)", (name,))
    conn.commit()
    conn.close()

    return jsonify({"msg": "Employee Added"})


# 🔹 MARK ATTENDANCE
@app.route('/mark', methods=['POST'])
def mark():
    emp_id = request.json.get('emp_id')

    now = datetime.now()
    today = now.strftime("%Y-%m-%d")

    conn = get_db()
    cur = conn.cursor()

    # ❗ Prevent duplicate
    cur.execute("SELECT 1 FROM attendance WHERE employee_id=? AND date=?", (emp_id, today))
    if cur.fetchone():
        return jsonify({"msg": "Already Marked Today"})

    # office time
    cur.execute("SELECT value FROM settings WHERE key='office_time'")
    office_time_str = cur.fetchone()[0]

    office_time = datetime.strptime(office_time_str, "%H:%M").time()
    buffer_dt = datetime.combine(now.date(), office_time) + timedelta(minutes=10)

    status = "Present" if now <= buffer_dt else "Late"

    try:
        cur.execute("""
        INSERT INTO attendance (employee_id, date, check_in_time, status)
        VALUES (?, ?, ?, ?)
        """, (emp_id, today, now.strftime("%H:%M:%S"), status))

        conn.commit()
    except:
        return jsonify({"msg": "Duplicate Blocked"})

    conn.close()

    return jsonify({"msg": "Marked", "status": status})


# 🔹 CALENDAR PAGE
@app.route('/calendar/<int:emp_id>')
def calendar_page(emp_id):
    return render_template("calendar.html", emp_id=emp_id)


# 🔹 CALENDAR DATA
@app.route('/calendar_data/<int:emp_id>')
def calendar_data(emp_id):
    conn = get_db()
    cur = conn.cursor()

    cur.execute("SELECT date, status FROM attendance WHERE employee_id=?", (emp_id,))
    attendance = cur.fetchall()

    cur.execute("SELECT date, reason FROM holidays")
    holidays = cur.fetchall()

    conn.close()

    events = []

    for a in attendance:
        events.append({
            "title": a["status"],
            "start": a["date"],
            "color": "green" if a["status"] == "Present" else "orange"
        })

    for h in holidays:
        events.append({
            "title": "Holiday",
            "start": h["date"],
            "color": "gray",
            "reason": h["reason"]
        })

    return jsonify(events)


# 🔹 ADD HOLIDAY
@app.route('/holiday', methods=['POST'])
def holiday():
    data = request.json

    if data.get('password') != "rgtholidaypassword":
        return jsonify({"msg": "Wrong Password"})

    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute("INSERT INTO holidays (date, reason) VALUES (?, ?)",
                    (data['date'], data['reason']))
        conn.commit()
    except:
        return jsonify({"msg": "Already Exists"})

    conn.close()
    return jsonify({"msg": "Holiday Added"})


# 🔹 SET OFFICE TIME
@app.route('/set_time', methods=['POST'])
def set_time():
    time = request.json.get('time')

    conn = get_db()
    cur = conn.cursor()

    cur.execute("INSERT OR REPLACE INTO settings VALUES ('office_time', ?)", (time,))
    conn.commit()
    conn.close()

    return jsonify({"msg": "Updated"})


# 🔹 ADMIN DAY REPORT
@app.route('/day_report/<date>')
def day_report(date):
    conn = get_db()
    cur = conn.cursor()

    # holiday check
    cur.execute("SELECT reason FROM holidays WHERE date=?", (date,))
    holiday = cur.fetchone()

    if holiday:
        return jsonify({"holiday": holiday[0]})

    cur.execute("SELECT id, name FROM employees")
    employees = cur.fetchall()

    report = []

    for emp in employees:
        cur.execute("""
        SELECT status FROM attendance
        WHERE employee_id=? AND date=?
        """, (emp["id"], date))

        res = cur.fetchone()
        status = res[0] if res else "Absent"

        report.append({
            "name": emp["name"],
            "status": status
        })

    conn.close()
    return jsonify(report)


if __name__ == "__main__":
    init_db()
    app.run(debug=True)