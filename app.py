from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date, datetime, timedelta

app = Flask(__name__)
app.secret_key = "foodsaver_secret_key"

DATABASE = "food.db"


def get_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db


def create_tables():
    db = get_db()

    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS foods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT NOT NULL,
            quantity TEXT,
            purchase_date TEXT,
            expiry_date TEXT
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS donations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            food_name TEXT,
            quantity TEXT,
            location TEXT,
            contact TEXT,
            status TEXT DEFAULT 'Available'
        )
    """)

    db.commit()
    db.close()


# REGISTER
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]

        if len(password) < 6:
            flash("Password must contain at least 6 characters.")
            return redirect(url_for("register"))

        db = get_db()

        try:
            db.execute(
                "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                (name, email, generate_password_hash(password))
            )
            db.commit()
            flash("Registration successful. Please login.")
            return redirect(url_for("login"))

        except sqlite3.IntegrityError:
            flash("Email already registered.")

        finally:
            db.close()

    return render_template("register.html")


# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
        db.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            return redirect(url_for("home"))

        flash("Invalid email or password.")

    return render_template("login.html")


# HOME DASHBOARD WITH EXPIRY ALERTS
@app.route("/")
def home():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = get_db()

    foods = db.execute(
        "SELECT * FROM foods WHERE user_id = ?",
        (session["user_id"],)
    ).fetchall()

    donations = db.execute(
        "SELECT COUNT(*) FROM donations WHERE user_id = ?",
        (session["user_id"],)
    ).fetchone()[0]

    db.close()

    today = date.today()
    expiring = 0
    expired = 0
    alerts = []

    for food in foods:
        expiry = datetime.strptime(
            food["expiry_date"], "%Y-%m-%d"
        ).date()

        days_left = (expiry - today).days

        if days_left < 0:
            expired += 1
            alerts.append({
                "name": food["name"],
                "expiry_date": food["expiry_date"],
                "status": "Expired",
                "days_left": days_left
            })

        elif days_left <= 7:
            expiring += 1
            alerts.append({
                "name": food["name"],
                "expiry_date": food["expiry_date"],
                "status": "Expiring Soon",
                "days_left": days_left
            })

    return render_template(
        "index.html",
        total=len(foods),
        expiring=expiring,
        expired=expired,
        donations=donations,
        alerts=alerts
    )


# ADD FOOD
@app.route("/add_food", methods=["GET", "POST"])
def add_food():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        name = request.form["name"]
        quantity = request.form["quantity"]
        purchase_date = request.form["purchase_date"]
        expiry_date = request.form["expiry_date"]

        try:
            purchase = date.fromisoformat(purchase_date)
            expiry = date.fromisoformat(expiry_date)

            if expiry < purchase:
                flash("Expiry date cannot be before purchase date.")
                return redirect(url_for("add_food"))

        except ValueError:
            flash("Please enter valid dates.")
            return redirect(url_for("add_food"))

        db = get_db()
        db.execute("""
            INSERT INTO foods
            (user_id, name, quantity, purchase_date, expiry_date)
            VALUES (?, ?, ?, ?, ?)
        """, (
            session["user_id"], name, quantity,
            purchase_date, expiry_date
        ))

        db.commit()
        db.close()

        flash("Food added successfully!")
        return redirect(url_for("inventory"))

    return render_template("add_food.html")


# INVENTORY
@app.route("/inventory")
def inventory():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = get_db()
    foods = db.execute(
        "SELECT * FROM foods WHERE user_id = ?",
        (session["user_id"],)
    ).fetchall()
    db.close()

    return render_template(
        "inventory.html",
        foods=foods,
        today=date.today(),
        timedelta=timedelta
    )


# DELETE FOOD
@app.route("/delete/<int:food_id>")
def delete_food(food_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = get_db()
    db.execute(
        "DELETE FROM foods WHERE id = ? AND user_id = ?",
        (food_id, session["user_id"])
    )
    db.commit()
    db.close()

    flash("Food deleted successfully.")
    return redirect(url_for("inventory"))


# FOOD DONATION
@app.route("/donate", methods=["GET", "POST"])
def donate():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = get_db()

    if request.method == "POST":
        food_name = request.form["food_name"]
        quantity = request.form["quantity"]
        location = request.form["location"]
        contact = request.form["contact"]

        db.execute("""
            INSERT INTO donations
            (user_id, food_name, quantity, location, contact)
            VALUES (?, ?, ?, ?, ?)
        """, (
            session["user_id"], food_name,
            quantity, location, contact
        ))

        db.commit()
        flash("Donation listed successfully!")

    donations = db.execute(
        "SELECT * FROM donations ORDER BY id DESC"
    ).fetchall()

    db.close()

    return render_template("donate.html", donations=donations)


# COMPLETE DONATION
@app.route("/complete_donation/<int:donation_id>")
def complete_donation(donation_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = get_db()
    db.execute("""
        UPDATE donations
        SET status = 'Completed'
        WHERE id = ? AND user_id = ?
    """, (donation_id, session["user_id"]))

    db.commit()
    db.close()

    flash("Donation marked as completed.")
    return redirect(url_for("donate"))


# RECIPES
@app.route("/recipes")
def recipes():
    if "user_id" not in session:
        return redirect(url_for("login"))

    return render_template("recipes.html")


# REPORTS
@app.route("/reports")
def reports():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = get_db()

    total = db.execute(
        "SELECT COUNT(*) FROM foods WHERE user_id = ?",
        (session["user_id"],)
    ).fetchone()[0]

    donations = db.execute(
        "SELECT COUNT(*) FROM donations WHERE user_id = ?",
        (session["user_id"],)
    ).fetchone()[0]

    completed = db.execute("""
        SELECT COUNT(*) FROM donations
        WHERE user_id = ? AND status = 'Completed'
    """, (session["user_id"],)).fetchone()[0]

    db.close()

    return render_template(
        "reports.html",
        total=total,
        donations=donations,
        completed=completed
    )


# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    create_tables()
    app.run(debug=True)