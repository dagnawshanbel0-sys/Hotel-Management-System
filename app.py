import os
import sqlite3
from datetime import date
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-before-deployment")
DB_NAME = "hotel.db"


def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_number TEXT UNIQUE NOT NULL,
            room_type TEXT NOT NULL,
            price REAL NOT NULL CHECK(price >= 0),
            status TEXT NOT NULL DEFAULT 'Available'
        );
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT
        );
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            room_id INTEGER NOT NULL,
            checkin TEXT NOT NULL,
            checkout TEXT NOT NULL,
            total REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'Booked',
            FOREIGN KEY(customer_id) REFERENCES customers(id),
            FOREIGN KEY(room_id) REFERENCES rooms(id)
        );
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id INTEGER NOT NULL,
            amount REAL NOT NULL CHECK(amount > 0),
            method TEXT NOT NULL,
            paid_on TEXT NOT NULL,
            FOREIGN KEY(booking_id) REFERENCES bookings(id)
        );
        """)
        admin = db.execute("SELECT id FROM users WHERE username = ?", ("admin",)).fetchone()
        if not admin:
            db.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                ("admin", generate_password_hash("Admin123!"))
            )
        count = db.execute("SELECT COUNT(*) AS n FROM rooms").fetchone()["n"]
        if count == 0:
            db.executemany(
                "INSERT INTO rooms (room_number, room_type, price) VALUES (?, ?, ?)",
                [("101", "Single", 1200), ("102", "Double", 1800),
                 ("201", "Deluxe", 2500), ("202", "Suite", 4000)]
            )


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


@app.route("/")
def index():
    return redirect(url_for("dashboard") if "user_id" in session else url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    with get_db() as db:
        stats = {
            "rooms": db.execute("SELECT COUNT(*) FROM rooms").fetchone()[0],
            "customers": db.execute("SELECT COUNT(*) FROM customers").fetchone()[0],
            "bookings": db.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
            "revenue": db.execute("SELECT COALESCE(SUM(amount), 0) FROM payments").fetchone()[0],
        }
        recent = db.execute("""
            SELECT b.id, c.name AS customer, r.room_number, b.checkin, b.checkout, b.status
            FROM bookings b JOIN customers c ON c.id=b.customer_id
            JOIN rooms r ON r.id=b.room_id ORDER BY b.id DESC LIMIT 5
        """).fetchall()
    return render_template("dashboard.html", stats=stats, recent=recent)


@app.route("/rooms", methods=["GET", "POST"])
@login_required
def rooms():
    with get_db() as db:
        if request.method == "POST":
            try:
                number = request.form["room_number"].strip()
                room_type = request.form["room_type"].strip()
                price = float(request.form["price"])
                if not number or not room_type or price < 0:
                    raise ValueError
                db.execute("INSERT INTO rooms (room_number, room_type, price) VALUES (?, ?, ?)",
                           (number, room_type, price))
                flash("Room added successfully.", "success")
            except (ValueError, sqlite3.IntegrityError):
                flash("Please enter valid room details. Room number must be unique.", "error")
            return redirect(url_for("rooms"))
        rows = db.execute("SELECT * FROM rooms ORDER BY room_number").fetchall()
    return render_template("rooms.html", rooms=rows)


@app.route("/rooms/<int:room_id>/delete", methods=["POST"])
@login_required
def delete_room(room_id):
    with get_db() as db:
        used = db.execute("SELECT id FROM bookings WHERE room_id=? LIMIT 1", (room_id,)).fetchone()
        if used:
            flash("This room has booking history and cannot be deleted.", "error")
        else:
            db.execute("DELETE FROM rooms WHERE id=?", (room_id,))
            flash("Room deleted.", "success")
    return redirect(url_for("rooms"))


@app.route("/customers", methods=["GET", "POST"])
@login_required
def customers():
    with get_db() as db:
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            phone = request.form.get("phone", "").strip()
            email = request.form.get("email", "").strip()
            if not name or not phone:
                flash("Name and phone are required.", "error")
            else:
                db.execute("INSERT INTO customers (name, phone, email) VALUES (?, ?, ?)",
                           (name, phone, email))
                flash("Customer registered.", "success")
            return redirect(url_for("customers"))
        rows = db.execute("SELECT * FROM customers ORDER BY id DESC").fetchall()
    return render_template("customers.html", customers=rows)


@app.route("/bookings", methods=["GET", "POST"])
@login_required
def bookings():
    with get_db() as db:
        if request.method == "POST":
            try:
                customer_id = int(request.form["customer_id"])
                room_id = int(request.form["room_id"])
                checkin = date.fromisoformat(request.form["checkin"])
                checkout = date.fromisoformat(request.form["checkout"])
                if checkin < date.today() or checkout <= checkin:
                    raise ValueError
                room = db.execute("SELECT price FROM rooms WHERE id=?", (room_id,)).fetchone()
                customer = db.execute("SELECT id FROM customers WHERE id=?", (customer_id,)).fetchone()
                if not room or not customer:
                    raise ValueError
                conflict = db.execute("""
                    SELECT id FROM bookings
                    WHERE room_id=? AND status IN ('Booked','Checked In')
                    AND NOT (checkout <= ? OR checkin >= ?)
                """, (room_id, checkin.isoformat(), checkout.isoformat())).fetchone()
                if conflict:
                    flash("That room is already booked for the selected dates.", "error")
                else:
                    nights = (checkout - checkin).days
                    total = nights * room["price"]
                    db.execute("""INSERT INTO bookings
                        (customer_id, room_id, checkin, checkout, total)
                        VALUES (?, ?, ?, ?, ?)""",
                        (customer_id, room_id, checkin.isoformat(), checkout.isoformat(), total))
                    flash(f"Booking created. Total: {total:.2f}", "success")
            except (ValueError, KeyError):
                flash("Please enter valid booking details. Checkout must be after check-in.", "error")
            return redirect(url_for("bookings"))
        customer_rows = db.execute("SELECT * FROM customers ORDER BY name").fetchall()
        room_rows = db.execute("SELECT * FROM rooms ORDER BY room_number").fetchall()
        rows = db.execute("""
            SELECT b.*, c.name AS customer, r.room_number, r.room_type
            FROM bookings b JOIN customers c ON c.id=b.customer_id
            JOIN rooms r ON r.id=b.room_id ORDER BY b.id DESC
        """).fetchall()
    return render_template("bookings.html", bookings=rows, customers=customer_rows, rooms=room_rows)


@app.route("/bookings/<int:booking_id>/<action>", methods=["POST"])
@login_required
def booking_action(booking_id, action):
    allowed = {"checkin": ("Booked", "Checked In"), "checkout": ("Checked In", "Checked Out"),
               "cancel": ("Booked", "Cancelled")}
    if action not in allowed:
        return redirect(url_for("bookings"))
    old, new = allowed[action]
    with get_db() as db:
        result = db.execute("UPDATE bookings SET status=? WHERE id=? AND status=?",
                            (new, booking_id, old))
        flash("Booking status updated." if result.rowcount else "That action is not valid for this booking.",
              "success" if result.rowcount else "error")
    return redirect(url_for("bookings"))


@app.route("/payments", methods=["GET", "POST"])
@login_required
def payments():
    with get_db() as db:
        if request.method == "POST":
            try:
                booking_id = int(request.form["booking_id"])
                amount = float(request.form["amount"])
                method = request.form["method"]
                booking = db.execute("SELECT total FROM bookings WHERE id=?", (booking_id,)).fetchone()
                already_paid = db.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE booking_id=?",
                                          (booking_id,)).fetchone()[0]
                if not booking or amount <= 0 or amount > booking["total"] - already_paid:
                    raise ValueError
                db.execute("INSERT INTO payments (booking_id, amount, method, paid_on) VALUES (?, ?, ?, ?)",
                           (booking_id, amount, method, date.today().isoformat()))
                flash("Payment recorded.", "success")
            except (ValueError, KeyError):
                flash("Invalid payment. Check the booking and remaining balance.", "error")
            return redirect(url_for("payments"))
        booking_rows = db.execute("""
            SELECT b.id, c.name, r.room_number, b.total,
            b.total - COALESCE((SELECT SUM(p.amount) FROM payments p WHERE p.booking_id=b.id),0) AS balance
            FROM bookings b JOIN customers c ON c.id=b.customer_id
            JOIN rooms r ON r.id=b.room_id
            WHERE b.status != 'Cancelled' ORDER BY b.id DESC
        """).fetchall()
        rows = db.execute("""
            SELECT p.*, c.name AS customer, r.room_number
            FROM payments p JOIN bookings b ON b.id=p.booking_id
            JOIN customers c ON c.id=b.customer_id JOIN rooms r ON r.id=b.room_id
            ORDER BY p.id DESC
        """).fetchall()
    return render_template("payments.html", bookings=booking_rows, payments=rows)


@app.route("/reports")
@login_required
def reports():
    with get_db() as db:
        total_revenue = db.execute("SELECT COALESCE(SUM(amount),0) FROM payments").fetchone()[0]
        outstanding = db.execute("""
            SELECT COALESCE(SUM(b.total - COALESCE(p.paid,0)),0)
            FROM bookings b LEFT JOIN
            (SELECT booking_id, SUM(amount) AS paid FROM payments GROUP BY booking_id) p
            ON p.booking_id=b.id WHERE b.status != 'Cancelled'
        """).fetchone()[0]
        rows = db.execute("""
            SELECT b.id, c.name AS customer, r.room_number, b.checkin, b.checkout,
            b.total, b.status, COALESCE(SUM(p.amount),0) AS paid
            FROM bookings b JOIN customers c ON c.id=b.customer_id
            JOIN rooms r ON r.id=b.room_id LEFT JOIN payments p ON p.booking_id=b.id
            GROUP BY b.id ORDER BY b.id DESC
        """).fetchall()
    return render_template("reports.html", revenue=total_revenue, outstanding=outstanding, rows=rows)


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
