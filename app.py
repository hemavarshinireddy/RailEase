import os, secrets, logging
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from db import init_db
from services import *
from services import reports, vacancy

app = Flask(__name__)
app.config.update(SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32), SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.getenv("HTTPS") == "1")

init_db()  # creates tables and sample data on first start, however the app is launched

@app.context_processor
def common():
    return dict(today=str(__import__("datetime").date.today()), classes=CLASSES, names=CLASS_NAMES)

@app.before_request
def csrf():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and not secrets.compare_digest(request.form.get("csrf",""), session["csrf"]):
        abort(400)

def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if "uid" not in session:
            flash("Please log in first.")
            return redirect(url_for("login"))
        return f(*a, **k)
    return w

@app.route("/")
def home(): return render_template("home.html", stations=TrainService.stations())

@app.route("/vacancy")
def chart():
    n, d = request.args.get("number","").strip(), request.args.get("date","")
    return render_template("vacancy.html", rows=vacancy(n, d), n=n, d=d)

@app.route("/info/<name>")
def info(name): return render_template("error.html", msg=f"{name.title()} is not part of this academic demo.")

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        f = request.form
        try:
            AuthService.register_user(f.get("username","").strip(), f.get("email","").strip(), f.get("password",""))
            flash("Account created. Please log in.")
            return redirect(url_for("login"))
        except Invalid as e: flash(str(e))
    return render_template("auth.html", register=True)

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        u = AuthService.login(request.form.get("username",""), request.form.get("password",""))
        if u:
            session.clear()
            session.update(uid=u["user_id"], name=u["username"], role=u["role"])
            return redirect(url_for("trains"))
        flash("Invalid username or password.")
    return render_template("auth.html", register=False)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/trains", methods=["GET","POST"])
def trains():
    f, results = request.values, None
    if f.get("source") or request.method == "POST":
        try: results = TrainService.search_trains(f.get("source"), f.get("destination"), f.get("journey_date"), f.get("travel_class"))
        except Invalid as e: flash(str(e))
    return render_template("trains.html", stations=TrainService.stations(), results=results, f=f)

@app.route("/book/<int:train_id>", methods=["GET","POST"])
@login_required
def book(train_id):
    sid = request.values.get("schedule_id", type=int)
    if request.method == "POST":
        f = request.form
        people = [dict(seat_number=s, full_name=f.get(f"name_{s}",""), age=f.get(f"age_{s}"), gender=f.get(f"gender_{s}"))
                  for s in f.getlist("seat")]
        if f.get("count") and len(people) != f.get("count", type=int):
            flash(f"Select exactly {f['count']} seat(s).")
            return redirect(url_for("book", train_id=train_id, schedule_id=sid, count=f["count"], travel_class=f.get("travel_class")))
        if f.get("step") != "confirm":
            return render_template("review.html", people=people, form=f, j=AvailabilityService.journey(train_id, sid))
        try: return redirect(url_for("payment", pnr=BookingService.create_booking(session["uid"], train_id, sid, people)))
        except Invalid as e: flash(str(e))
    return render_template("book.html", j=AvailabilityService.journey(train_id, sid, request.args.get("travel_class")))

def own(pnr):
    return TicketService.get_ticket_by_pnr(pnr, session["uid"], session.get("role") == "admin") or abort(404)

@app.route("/payment/<pnr>", methods=["GET","POST"])
@login_required
def payment(pnr):
    b = TicketService.get_ticket_by_pnr(pnr, session["uid"]) or abort(404)
    if request.method == "POST":
        try:
            PaymentService.record_payment(pnr, session["uid"], b["amount"], request.form.get("result"), request.form.get("method"))
        except Invalid as e: flash(str(e))
        return redirect(url_for("ticket", pnr=pnr))
    if b["status"] != "PENDING": return redirect(url_for("ticket", pnr=pnr))
    return render_template("ticket.html", b=b, pay=True)

@app.route("/ticket/<pnr>")
@login_required
def ticket(pnr): return render_template("ticket.html", b=own(pnr), pay=False)

@app.post("/cancel/<pnr>")
@login_required
def cancel(pnr):
    try:
        CancellationService.cancel_booking(pnr, own(pnr)["user_id"])
        flash("Booking cancelled.")
    except Invalid as e: flash(str(e))
    return redirect(url_for("ticket", pnr=pnr))

@app.post("/retry/<pnr>")
@login_required
def retry(pnr):
    try: BookingService.retry(pnr, session["uid"])
    except Invalid as e: flash(str(e))
    return redirect(url_for("payment", pnr=pnr))

@app.route("/my")
@login_required
def my():
    if request.args.get("pnr"): return redirect(url_for("ticket", pnr=request.args["pnr"].strip().upper()))
    bookings, notes = TicketService.history(session["uid"])
    return render_template("my.html", bookings=bookings, notes=notes)

@app.route("/admin/trains", methods=["GET","POST"])
@login_required
def admin():
    if session.get("role") != "admin": abort(403)
    if request.method == "POST":
        f = request.form
        try:
            tid, a = f.get("train_id", type=int), f["action"]
            if a == "remove": TrainService.remove_train(tid)
            elif a == "schedule": TrainService.add_schedule(tid, f.get("date"), f.get("departure"), f.get("arrival"))
            elif a == "coach": TrainService.save_coach(tid, f.get("code","").upper(), f.get("travel_class"), f.get("seats"), f.get("fare"))
            elif a.startswith("station"): TrainService.save_station(f.get("code"), f.get("name"), f.get("city"), f.get("station_id", type=int), a == "station_delete")
            else: TrainService.save_train(f, tid)
            flash("Saved.")
        except Invalid as e: flash(str(e))
        return redirect(url_for("admin"))
    return render_template("admin.html", stations=TrainService.stations(), **reports())

@app.errorhandler(NotFound)
@app.errorhandler(404)
def missing(e): return render_template("error.html", msg="404: Not found."), 404
@app.errorhandler(403)
def denied(e): return render_template("error.html", msg="403: Administrators only."), 403
@app.errorhandler(500)
def broken(e):
    logging.error("Server error: %s", getattr(e, "original_exception", e))
    return render_template("error.html", msg="Something went wrong. Please try again."), 500

if __name__ == "__main__":
    app.run(debug=False)
