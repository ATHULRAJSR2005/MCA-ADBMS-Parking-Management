from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)
from database import get_db_connection, fetch_all, fetch_one
from functools import wraps
from datetime import timedelta
import os

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "parking-management-demo-key")
app.permanent_session_lifetime = timedelta(hours=3)


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "admin_id" not in session:
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


def execute_query(query, params=None):
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(query, params or ())
        conn.commit()
        return cursor.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


@app.route("/")
def index():
    if "admin_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


# ---------------- LOGIN ----------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        admin = fetch_one(
            "SELECT * FROM Admin WHERE username = %s",
            (username,)
        )

        if admin and admin["password"] == password:
            session.clear()
            session["admin_id"] = admin["admin_id"]
            session["username"] = admin["username"]
            session.permanent = True
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "error")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
@login_required
def dashboard():

    stats = {
        "customers": fetch_one(
            "SELECT COUNT(*) AS total FROM Customer"
        )["total"],

        "vehicles": fetch_one(
            "SELECT COUNT(*) AS total FROM Vehicle"
        )["total"],

        "slots": fetch_one(
            "SELECT COUNT(*) AS total FROM Parking_Slot"
        )["total"],

        "available_slots": fetch_one(
            "SELECT COUNT(*) AS total FROM Parking_Slot "
            "WHERE status = 'Available'"
        )["total"],

        "active_parking": fetch_one(
            "SELECT COUNT(*) AS total FROM Parking_Record "
            "WHERE parking_status = 'Active'"
        )["total"],

        "revenue": fetch_one(
            "SELECT COALESCE(SUM(amount), 0) AS total "
            "FROM Payment WHERE payment_status = 'Paid'"
        )["total"]
    }

    recent_records = fetch_all("""
        SELECT
            pr.parking_id,
            v.vehicle_number,
            ps.slot_number,
            pr.entry_time,
            pr.parking_status
        FROM Parking_Record pr
        JOIN Vehicle v ON pr.vehicle_id = v.vehicle_id
        JOIN Parking_Slot ps ON pr.slot_id = ps.slot_id
        ORDER BY pr.parking_id DESC
        LIMIT 10
    """)

    return render_template(
        "dashboard.html",
        stats=stats,
        recent_records=recent_records
    )


# ---------------- CUSTOMERS ----------------

@app.route("/customers", methods=["GET", "POST"])
@login_required
def customers():

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip() or None
        address = request.form.get("address", "").strip() or None

        if not name or not phone:
            flash("Name and phone are required.", "error")
        else:
            try:
                execute_query("""
                    INSERT INTO Customer (name, phone, email, address)
                    VALUES (%s, %s, %s, %s)
                """, (name, phone, email, address))

                flash("Customer added successfully.", "success")
            except Exception as e:
                flash(f"Unable to add customer: {e}", "error")

        return redirect(url_for("customers"))

    customer_list = fetch_all(
        "SELECT * FROM Customer ORDER BY customer_id DESC"
    )

    return render_template(
        "customers.html",
        customers=customer_list
    )


@app.route("/customers/delete/<int:customer_id>", methods=["POST"])
@login_required
def delete_customer(customer_id):
    try:
        execute_query(
            "DELETE FROM Customer WHERE customer_id = %s",
            (customer_id,)
        )
        flash("Customer deleted.", "success")
    except Exception as e:
        flash(f"Unable to delete customer: {e}", "error")

    return redirect(url_for("customers"))


# ---------------- VEHICLES ----------------

@app.route("/vehicles", methods=["GET", "POST"])
@login_required
def vehicles():

    if request.method == "POST":
        vehicle_number = request.form.get(
            "vehicle_number", ""
        ).strip().upper()

        vehicle_type = request.form.get("vehicle_type")
        customer_id = request.form.get("customer_id")

        try:
            execute_query("""
                INSERT INTO Vehicle
                (vehicle_number, vehicle_type, customer_id)
                VALUES (%s, %s, %s)
            """, (vehicle_number, vehicle_type, customer_id))

            flash("Vehicle registered successfully.", "success")

        except Exception as e:
            flash(f"Unable to register vehicle: {e}", "error")

        return redirect(url_for("vehicles"))

    vehicle_list = fetch_all("""
        SELECT
            v.vehicle_id,
            v.vehicle_number,
            v.vehicle_type,
            v.customer_id,
            c.name AS customer_name
        FROM Vehicle v
        JOIN Customer c ON v.customer_id = c.customer_id
        ORDER BY v.vehicle_id DESC
    """)

    customer_list = fetch_all(
        "SELECT * FROM Customer ORDER BY name"
    )

    return render_template(
        "vehicles.html",
        vehicles=vehicle_list,
        customers=customer_list
    )


@app.route("/vehicles/delete/<int:vehicle_id>", methods=["POST"])
@login_required
def delete_vehicle(vehicle_id):
    try:
        execute_query(
            "DELETE FROM Vehicle WHERE vehicle_id = %s",
            (vehicle_id,)
        )
        flash("Vehicle deleted.", "success")
    except Exception as e:
        flash(f"Unable to delete vehicle: {e}", "error")

    return redirect(url_for("vehicles"))


# ---------------- PARKING SLOTS ----------------

@app.route("/slots", methods=["GET", "POST"])
@login_required
def slots():

    if request.method == "POST":
        slot_number = request.form.get(
            "slot_number", ""
        ).strip().upper()

        vehicle_type = request.form.get("vehicle_type")
        location = request.form.get("location", "").strip()

        try:
            execute_query("""
                INSERT INTO Parking_Slot
                (slot_number, vehicle_type, location, status)
                VALUES (%s, %s, %s, 'Available')
            """, (slot_number, vehicle_type, location))

            flash("Parking slot added.", "success")

        except Exception as e:
            flash(f"Unable to add slot: {e}", "error")

        return redirect(url_for("slots"))

    slot_list = fetch_all("""
        SELECT * FROM Parking_Slot
        ORDER BY slot_id DESC
    """)

    return render_template("slots.html", slots=slot_list)


@app.route("/slots/update/<int:slot_id>", methods=["POST"])
@login_required
def update_slot(slot_id):

    status = request.form.get("status")

    if status not in ["Available", "Occupied", "Maintenance"]:
        flash("Invalid slot status.", "error")
        return redirect(url_for("slots"))

    try:
        active = fetch_one("""
            SELECT parking_id
            FROM Parking_Record
            WHERE slot_id = %s AND parking_status = 'Active'
        """, (slot_id,))

        if active and status != "Occupied":
            flash("This slot has an active parking record.", "error")
        elif active and status == "Occupied":
            flash("Slot is already occupied by an active vehicle.", "error")
        else:
            execute_query("""
                UPDATE Parking_Slot
                SET status = %s
                WHERE slot_id = %s
            """, (status, slot_id))

            flash("Slot status updated.", "success")

    except Exception as e:
        flash(f"Unable to update slot: {e}", "error")

    return redirect(url_for("slots"))


# ---------------- PARKING RECORDS ----------------

@app.route("/parking", methods=["GET", "POST"])
@login_required
def parking():

    if request.method == "POST":
        vehicle_id = request.form.get("vehicle_id")
        slot_id = request.form.get("slot_id")

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        try:
            conn.start_transaction()

            cursor.execute("""
                SELECT * FROM Vehicle
                WHERE vehicle_id = %s
                FOR UPDATE
            """, (vehicle_id,))
            vehicle = cursor.fetchone()

            cursor.execute("""
                SELECT * FROM Parking_Slot
                WHERE slot_id = %s
                FOR UPDATE
            """, (slot_id,))
            slot = cursor.fetchone()

            if not vehicle or not slot:
                raise ValueError("Vehicle or slot does not exist.")

            if slot["status"] != "Available":
                raise ValueError("Selected slot is not available.")

            if vehicle["vehicle_type"] != slot["vehicle_type"]:
                raise ValueError(
                    "Vehicle type does not match the selected slot."
                )

            cursor.execute("""
                SELECT parking_id
                FROM Parking_Record
                WHERE vehicle_id = %s
                AND parking_status = 'Active'
            """, (vehicle_id,))

            if cursor.fetchone():
                raise ValueError("This vehicle is already parked.")

            cursor.execute("""
                INSERT INTO Parking_Record
                (vehicle_id, slot_id, entry_time, parking_status)
                VALUES (%s, %s, NOW(), 'Active')
            """, (vehicle_id, slot_id))

            cursor.execute("""
                UPDATE Parking_Slot
                SET status = 'Occupied'
                WHERE slot_id = %s
            """, (slot_id,))

            conn.commit()
            flash("Vehicle checked in successfully.", "success")

        except Exception as e:
            conn.rollback()
            flash(str(e), "error")

        finally:
            cursor.close()
            conn.close()

        return redirect(url_for("parking"))

    vehicle_list = fetch_all("""
        SELECT * FROM Vehicle ORDER BY vehicle_number
    """)

    available_slots = fetch_all("""
        SELECT * FROM Parking_Slot
        WHERE status = 'Available'
        ORDER BY slot_number
    """)

    records = fetch_all("""
        SELECT
            pr.parking_id,
            v.vehicle_number,
            ps.slot_number,
            pr.entry_time,
            pr.exit_time,
            pr.duration_hours,
            pr.parking_status
        FROM Parking_Record pr
        JOIN Vehicle v ON pr.vehicle_id = v.vehicle_id
        JOIN Parking_Slot ps ON pr.slot_id = ps.slot_id
        ORDER BY pr.parking_id DESC
    """)

    return render_template(
        "parking.html",
        vehicles=vehicle_list,
        slots=available_slots,
        records=records
    )


@app.route("/parking/checkout/<int:parking_id>", methods=["POST"])
@login_required
def checkout(parking_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        conn.start_transaction()

        cursor.execute("""
            SELECT * FROM Parking_Record
            WHERE parking_id = %s
            FOR UPDATE
        """, (parking_id,))
        record = cursor.fetchone()

        if not record:
            raise ValueError("Parking record not found.")

        if record["parking_status"] != "Active":
            raise ValueError("This parking session is already completed.")

        cursor.execute("""
            UPDATE Parking_Record
            SET
                exit_time = NOW(),
                duration_hours = GREATEST(
                    0,
                    TIMESTAMPDIFF(HOUR, entry_time, NOW())
                ),
                parking_status = 'Completed'
            WHERE parking_id = %s
        """, (parking_id,))

        cursor.execute("""
            UPDATE Parking_Slot
            SET status = 'Available'
            WHERE slot_id = %s
        """, (record["slot_id"],))

        conn.commit()
        flash("Vehicle checked out successfully.", "success")

    except Exception as e:
        conn.rollback()
        flash(str(e), "error")

    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("parking"))


# ---------------- PAYMENTS ----------------

@app.route("/payments", methods=["GET", "POST"])
@login_required
def payments():

    if request.method == "POST":
        parking_id = request.form.get("parking_id")
        amount = request.form.get("amount")
        payment_method = request.form.get("payment_method")
        payment_status = request.form.get("payment_status")

        try:
            record = fetch_one("""
                SELECT parking_status
                FROM Parking_Record
                WHERE parking_id = %s
            """, (parking_id,))

            if not record or record["parking_status"] != "Completed":
                raise ValueError(
                    "Payment can only be added for completed parking."
                )

            if payment_method not in ["Cash", "UPI", "Card"]:
                raise ValueError("Invalid payment method.")

            if payment_status not in ["Pending", "Paid"]:
                raise ValueError("Invalid payment status.")

            if float(amount) <= 0:
                raise ValueError("Amount must be greater than zero.")

            existing = fetch_one("""
                SELECT payment_id FROM Payment
                WHERE parking_id = %s AND payment_status = 'Paid'
            """, (parking_id,))

            if existing and payment_status == "Paid":
                raise ValueError("This parking record is already paid.")

            execute_query("""
                INSERT INTO Payment
                (parking_id, amount, payment_method,
                 payment_date, payment_status)
                VALUES (%s, %s, %s, NOW(), %s)
            """, (
                parking_id,
                amount,
                payment_method,
                payment_status
            ))

            flash("Payment recorded successfully.", "success")

        except Exception as e:
            flash(f"Unable to record payment: {e}", "error")

        return redirect(url_for("payments"))

    payment_list = fetch_all("""
        SELECT * FROM Payment
        ORDER BY payment_id DESC
    """)

    completed_records = fetch_all("""
        SELECT
            pr.parking_id,
            v.vehicle_number
        FROM Parking_Record pr
        JOIN Vehicle v ON pr.vehicle_id = v.vehicle_id
        WHERE pr.parking_status = 'Completed'
        AND NOT EXISTS (
            SELECT 1 FROM Payment p
            WHERE p.parking_id = pr.parking_id
            AND p.payment_status = 'Paid'
        )
        ORDER BY pr.parking_id DESC
    """)

    return render_template(
        "payments.html",
        payments=payment_list,
        completed_records=completed_records
    )


# ---------------- RUN APPLICATION ----------------

if __name__ == "__main__":
    app.run(debug=True)