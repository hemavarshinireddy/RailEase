"""Business rules. Routes call these; only these call the data layer."""
import re, secrets, datetime as dt
from decimal import Decimal, InvalidOperation
from werkzeug.security import generate_password_hash, check_password_hash
from db import tx, IntegrityError

HOLD_SECONDS = 300
class Invalid(Exception): pass
class NotFound(Exception): pass
def now(): return dt.datetime.now().replace(microsecond=0)
def money(v): return Decimal(str(v)).quantize(Decimal("0.01"))
def notify(q, uid, msg): q.run("INSERT INTO notifications(user_id,message) VALUES(%s,%s)", uid, msg)

class AuthService:
    @staticmethod
    def register_user(username, email, password):
        err = []
        if not re.fullmatch(r"\w{3,30}", username): err.append("Username: 3-30 letters, digits or _.")
        if len(email) > 120 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): err.append("Enter a valid email.")
        if len(password) < 8 or not re.search(r"\d", password) or not re.search(r"[A-Za-z]", password):
            err.append("Password: 8+ characters with a letter and a digit.")
        if err: raise Invalid(" ".join(err))
        try:
            with tx() as q:
                q.run("INSERT INTO users(username,email,password_hash) VALUES(%s,%s,%s)",
                      username, email.lower(), generate_password_hash(password))
        except IntegrityError:
            raise Invalid("Username or email is already registered.")

    @staticmethod
    def login(username, password):
        with tx() as q: u = q.one("SELECT * FROM users WHERE username=%s", username)
        return u if u and check_password_hash(u["password_hash"], password) else None

TRAIN_SQL = """SELECT t.*, a.station_code AS source, b.station_code AS destination, a.city AS from_city, b.city AS to_city
 FROM trains t JOIN routes r ON r.route_id=t.route_id JOIN stations a ON a.station_id=r.source_station_id JOIN stations b ON b.station_id=r.destination_station_id"""
CLASSES = ("1A","2A","3A","SL","CC","EC")
CLASS_NAMES = {"1A":"First AC","2A":"Second AC","3A":"Third AC","SL":"Sleeper","CC":"Chair Car","EC":"Executive Chair"}
# berth name, grid column (3 is the aisle), grid row: one bay or cabin
BAY8 = [("LB",1,1),("MB",1,2),("UB",1,3),("LB",2,1),("MB",2,2),("UB",2,3),("SL",4,1),("SU",4,3)]
LAYOUT = {"SL":BAY8, "3A":BAY8, "2A":[("LB",1,1),("UB",1,2),("LB",2,1),("UB",2,2),("SL",4,1),("SU",4,2)],
          "1A":[("LB",1,1),("UB",1,2),("LB",2,1),("UB",2,2)],
          "CC":[("Window",1,1),("Aisle",2,1),("Aisle",4,1),("Window",5,1)]}
LAYOUT["EC"] = LAYOUT["CC"]

class TrainService:
    @staticmethod
    def stations():
        with tx() as q: return q.all("SELECT * FROM stations ORDER BY city")

    @staticmethod
    def search_trains(source, destination, journey_date=None, travel_class=None):
        if not source or not destination or source == destination: raise Invalid("Choose two different stations.")
        if journey_date:
            try: day = dt.date.fromisoformat(journey_date)
            except ValueError: raise Invalid("Invalid date.")
            if day < dt.date.today(): raise Invalid("Journey date cannot be in the past.")
        BookingService.expire()
        with tx() as q:
            if len(q.all("SELECT 1 AS x FROM stations WHERE station_code IN (%s,%s)", source, destination)) != 2: raise Invalid("Unknown station.")
            sql = TRAIN_SQL.replace("SELECT t.*,", "SELECT t.*, s.schedule_id, s.journey_date, s.departure_time, s.arrival_time, c.travel_class, MIN(c.fare) AS fare, SUM(CASE WHEN x.status='AVAILABLE' THEN 1 ELSE 0 END) AS available,")
            sql += " JOIN schedules s ON s.train_id=t.train_id JOIN seats x ON x.schedule_id=s.schedule_id JOIN coaches c ON c.coach_id=x.coach_id WHERE t.active=1 AND a.station_code=%s AND b.station_code=%s AND s.departure_time>%s"
            args = [source, destination, str(now())]
            if journey_date: sql += " AND s.journey_date=%s"; args.append(journey_date)
            if travel_class: sql += " AND c.travel_class=%s"; args.append(travel_class)
            rows = q.all(sql + " GROUP BY s.schedule_id, t.train_id, c.travel_class, a.station_code, b.station_code, a.city, b.city ORDER BY s.departure_time LIMIT 60", *args)
        for r in rows:
            mins = int((dt.datetime.fromisoformat(str(r["arrival_time"])) - dt.datetime.fromisoformat(str(r["departure_time"]))).total_seconds()//60)
            r["duration"] = f"{mins//60}h {mins%60:02d}m"
        return rows

    @staticmethod
    def save_train(data, train_id=None):
        num, name = data.get("train_number","").strip(), data.get("train_name","").strip()
        if not num or not name or data.get("source") == data.get("destination"): raise Invalid("Number, name and two different stations are required.")
        try:
            with tx() as q:
                ids = [q.one("SELECT station_id FROM stations WHERE station_code=%s", data.get(k)) for k in ("source","destination")]
                if not all(ids): raise Invalid("Unknown station.")
                pair = [i["station_id"] for i in ids]
                r = q.one("SELECT route_id FROM routes WHERE source_station_id=%s AND destination_station_id=%s", *pair)
                rid = r["route_id"] if r else q.run("INSERT INTO routes(source_station_id,destination_station_id) VALUES(%s,%s)", *pair).lastrowid
                if train_id:
                    q.run("UPDATE trains SET train_number=%s,train_name=%s,route_id=%s WHERE train_id=%s", num, name, rid, train_id)
                    return train_id
                return q.run("INSERT INTO trains(train_number,train_name,route_id) VALUES(%s,%s,%s)", num, name, rid).lastrowid
        except IntegrityError: raise Invalid("Train number already exists.")

    @staticmethod
    def save_coach(train_id, code, cls, seats, fare):
        """Add or update a coach. Seat count and class apply to schedules created afterwards."""
        try:
            seats, fare = int(seats), money(fare)
            assert 0 < seats <= 72 and 0 <= fare < 100000 and cls in CLASSES and re.fullmatch(r"[A-Z0-9]{1,4}", code or "")
        except (ValueError, TypeError, AssertionError, InvalidOperation): raise Invalid("Check coach code, class, seats (1-72) and fare.")
        with tx() as q:
            old = q.one("SELECT coach_id,travel_class FROM coaches WHERE train_id=%s AND code=%s", train_id, code)
            if old:
                if old["travel_class"] != cls: raise Invalid("Use a new coach code for a different class.")
                q.run("UPDATE coaches SET seat_count=%s,fare=%s WHERE coach_id=%s", seats, str(fare), old["coach_id"])
            else: q.run("INSERT INTO coaches(train_id,code,travel_class,seat_count,fare) VALUES(%s,%s,%s,%s,%s)", train_id, code, cls, seats, str(fare))

    @staticmethod
    def save_station(code, name, city, station_id=None, delete=False):
        try:
            with tx() as q:
                if delete: q.run("DELETE FROM stations WHERE station_id=%s", station_id); return
                if not (code and name and city): raise Invalid("All station fields are required.")
                if station_id: q.run("UPDATE stations SET station_code=%s,station_name=%s,city=%s WHERE station_id=%s", code.upper(), name, city, station_id)
                else: q.run("INSERT INTO stations(station_code,station_name,city) VALUES(%s,%s,%s)", code.upper(), name, city)
        except IntegrityError: raise Invalid("Station code already exists, or the station is used by a route.")

    @staticmethod
    def add_schedule(train_id, date, dep, arr):
        """Create a date's timing and its seats; if the date exists, update the timing."""
        try:
            start = dt.datetime.fromisoformat(f"{date} {dep}"); end = dt.datetime.fromisoformat(f"{date} {arr}")
        except ValueError: raise Invalid("Invalid date or time.")
        if end <= start: end += dt.timedelta(days=1)
        with tx() as q:
            coaches = q.all("SELECT c.* FROM coaches c JOIN trains t ON t.train_id=c.train_id WHERE c.train_id=%s AND t.active=1", train_id)
            if not coaches: raise Invalid("Add a coach before adding a schedule.")
            old = q.one("SELECT schedule_id FROM schedules WHERE train_id=%s AND journey_date=%s", train_id, date)
            if old:
                q.run("UPDATE schedules SET departure_time=%s,arrival_time=%s WHERE schedule_id=%s", str(start), str(end), old["schedule_id"])
                return
            sid = q.run("INSERT INTO schedules(train_id,journey_date,departure_time,arrival_time) VALUES(%s,%s,%s,%s)", train_id, date, str(start), str(end)).lastrowid
            for c in coaches:
                for n in range(1, c["seat_count"]+1):
                    q.run("INSERT INTO seats(train_id,schedule_id,coach_id,seat_number) VALUES(%s,%s,%s,%s)", train_id, sid, c["coach_id"], f"{c['code']}-{n}")

    @staticmethod
    def remove_train(train_id):
        with tx() as q: q.run("UPDATE trains SET active=0 WHERE train_id=%s", train_id)  # keeps old tickets valid

class AvailabilityService:
    @staticmethod
    def journey(train_id, schedule_id, travel_class=None):
        BookingService.expire()
        with tx() as q:
            j = q.one(TRAIN_SQL.replace("SELECT t.*,", "SELECT t.*, s.schedule_id, s.journey_date, s.departure_time,")
                      + " JOIN schedules s ON s.train_id=t.train_id WHERE t.active=1 AND t.train_id=%s AND s.schedule_id=%s AND s.departure_time>%s", train_id, schedule_id, str(now()))
            if not j: raise NotFound()
            rows = q.all("SELECT x.seat_number,x.status,c.code,c.travel_class,c.fare FROM seats x JOIN coaches c ON c.coach_id=x.coach_id WHERE x.schedule_id=%s ORDER BY x.seat_id", schedule_id)
            j["coaches"] = {}
            for r in rows:
                if travel_class and r["travel_class"] != travel_class: continue
                plan, i = LAYOUT[r["travel_class"]], int(r["seat_number"].split("-")[1]) - 1
                r["berth"], r["col"], r["row"] = plan[i % len(plan)]
                r["bay"] = i // len(plan)
                j["coaches"].setdefault(r["code"], []).append(r)
            return j

    @staticmethod
    def get_available_seats(train_id, journey_date):
        BookingService.expire()
        with tx() as q:
            s = q.one("SELECT schedule_id FROM schedules WHERE train_id=%s AND journey_date=%s", train_id, str(journey_date))
            if not s: raise NotFound()
            return q.one("SELECT COUNT(*) AS n FROM seats WHERE schedule_id=%s AND status='AVAILABLE'", s["schedule_id"])["n"]

def release(q, booking_id, status):
    q.run("UPDATE bookings SET status=%s WHERE booking_id=%s", status, booking_id)
    q.run("UPDATE seats SET status='AVAILABLE', booking_id=NULL WHERE booking_id=%s", booking_id)

class BookingService:
    @staticmethod
    def expire():
        with tx() as q:
            for b in q.all("SELECT booking_id FROM bookings WHERE status='PENDING' AND booking_time<=%s FOR UPDATE", str(now()-dt.timedelta(seconds=HOLD_SECONDS))):
                release(q, b["booking_id"], "EXPIRED")

    @staticmethod
    def create_booking(user_id, train_id, schedule_id, passengers):
        if not 1 <= len(passengers) <= 6: raise Invalid("Select 1 to 6 seats.")
        clean = []
        for p in passengers:
            name, gender = p.get("full_name","").strip(), p.get("gender")
            try: age, seat = int(p.get("age")), str(p.get("seat_number"))
            except (TypeError, ValueError): raise Invalid("Age must be a whole number.")
            if not 2 <= len(name) <= 80 or not 0 <= age <= 120 or gender not in ("Female","Male","Other"):
                raise Invalid("Each passenger needs a name, age 0-120 and gender.")
            clean.append((name, age, gender, seat))
        if len({c[3] for c in clean}) != len(clean): raise Invalid("A seat was chosen twice.")
        AvailabilityService.journey(train_id, schedule_id)
        with tx() as q:
            q.one("SELECT schedule_id FROM schedules WHERE schedule_id=%s FOR UPDATE", schedule_id)  # row lock
            for _ in range(5):
                pnr = "PNR" + secrets.token_hex(5).upper()
                try:
                    bid = q.run("INSERT INTO bookings(user_id,train_id,schedule_id,pnr,booking_time,amount,status) VALUES(%s,%s,%s,%s,%s,%s,'PENDING')",
                                user_id, train_id, schedule_id, pnr, str(now()), 0).lastrowid
                    break
                except IntegrityError: continue
            else: raise Invalid("Could not create a PNR. Try again.")
            for name, age, gender, seat in clean:
                if q.run("UPDATE seats SET status='HELD', booking_id=%s WHERE schedule_id=%s AND seat_number=%s AND status='AVAILABLE'", bid, schedule_id, seat).rowcount != 1:
                    raise Invalid(f"Seat {seat} is no longer available. Please choose another.")
                q.run("INSERT INTO passengers(booking_id,full_name,age,gender,seat_number) VALUES(%s,%s,%s,%s,%s)", bid, name, age, gender, seat)
            total = q.one("SELECT SUM(c.fare) AS t FROM seats x JOIN coaches c ON c.coach_id=x.coach_id WHERE x.booking_id=%s", bid)["t"]
            q.run("UPDATE bookings SET amount=%s WHERE booking_id=%s", str(money(total)), bid)
            return pnr

    @staticmethod
    def retry(pnr, user_id):
        """After a failed payment, hold the same seats again if still free."""
        with tx() as q:
            b = q.one("SELECT * FROM bookings WHERE pnr=%s AND user_id=%s FOR UPDATE", pnr, user_id)
            if not b: raise NotFound()
            d = q.one("SELECT departure_time FROM schedules WHERE schedule_id=%s", b["schedule_id"])
            if b["status"] != "PAYMENT_FAILED" or str(d["departure_time"]) <= str(now()): raise Invalid("This booking cannot be retried.")
            for p in q.all("SELECT seat_number FROM passengers WHERE booking_id=%s", b["booking_id"]):
                if q.run("UPDATE seats SET status='HELD', booking_id=%s WHERE schedule_id=%s AND seat_number=%s AND status='AVAILABLE'", b["booking_id"], b["schedule_id"], p["seat_number"]).rowcount != 1:
                    raise Invalid("A seat has since been taken. Please search again.")
            q.run("UPDATE bookings SET status='PENDING', booking_time=%s WHERE booking_id=%s", str(now()), b["booking_id"])

class TicketService:
    @staticmethod
    def get_ticket_by_pnr(pnr, user_id, admin=False):
        BookingService.expire()
        with tx() as q:
            b = q.one("""SELECT b.*, t.train_number, t.train_name, a.city AS from_city, c.city AS to_city, s.journey_date, s.departure_time, s.arrival_time
 FROM bookings b JOIN trains t ON t.train_id=b.train_id JOIN schedules s ON s.schedule_id=b.schedule_id
 JOIN routes r ON r.route_id=t.route_id JOIN stations a ON a.station_id=r.source_station_id JOIN stations c ON c.station_id=r.destination_station_id WHERE b.pnr=%s AND (b.user_id=%s OR %s=1)""", pnr, user_id, int(admin))
            if b:
                b["passengers"] = q.all("SELECT * FROM passengers WHERE booking_id=%s ORDER BY seat_number", b["booking_id"])
                b["amount"] = money(b["amount"])
                p = q.one("SELECT payment_status FROM payments WHERE booking_id=%s ORDER BY payment_id DESC LIMIT 1", b["booking_id"])
                b["payment"] = p["payment_status"] if p else "NOT PAID"
                left = dt.datetime.fromisoformat(str(b["booking_time"])) + dt.timedelta(seconds=HOLD_SECONDS) - now()
                b["seconds_left"] = max(0, int(left.total_seconds()))
            return b

    @staticmethod
    def history(user_id):
        BookingService.expire()
        with tx() as q:
            return (q.all("SELECT pnr,status,amount,booking_time FROM bookings WHERE user_id=%s ORDER BY booking_id DESC", user_id),
                    q.all("SELECT message FROM notifications WHERE user_id=%s ORDER BY notification_id DESC LIMIT 10", user_id))

class PaymentService:
    @staticmethod
    def record_payment(pnr, user_id, amount, payment_status, method="DEMO"):
        if payment_status not in ("SUCCESS","FAILED") or method not in ("DEMO-UPI","DEMO-CARD","DEMO"):
            raise Invalid("Invalid payment request.")
        BookingService.expire()
        with tx() as q:
            b = q.one("SELECT * FROM bookings WHERE pnr=%s AND user_id=%s FOR UPDATE", pnr, user_id)
            if not b: raise NotFound()
            if b["status"] != "PENDING": raise Invalid("This booking is not awaiting payment.")
            try:
                if money(amount) != money(b["amount"]): raise Invalid("Amount does not match the booking.")
            except InvalidOperation: raise Invalid("Invalid amount.")
            q.run("INSERT INTO payments(booking_id,amount,payment_method,payment_status,transaction_reference) VALUES(%s,%s,%s,%s,%s)",
                  b["booking_id"], str(money(amount)), method, payment_status, "DEMO-"+secrets.token_hex(6))
            if payment_status == "SUCCESS":
                q.run("UPDATE bookings SET status='CONFIRMED' WHERE booking_id=%s", b["booking_id"])
                q.run("UPDATE seats SET status='RESERVED' WHERE booking_id=%s", b["booking_id"])
                notify(q, user_id, f"{pnr}: payment successful, ticket CONFIRMED.")
            else:
                release(q, b["booking_id"], "PAYMENT_FAILED")
                notify(q, user_id, f"{pnr}: payment FAILED, seats released.")

class CancellationService:
    @staticmethod
    def cancel_booking(pnr, user_id):
        with tx() as q:
            b = q.one("SELECT * FROM bookings WHERE pnr=%s AND user_id=%s FOR UPDATE", pnr, user_id)
            if not b: raise NotFound()
            if b["status"] != "CONFIRMED": raise Invalid("Only a confirmed booking can be cancelled.")
            release(q, b["booking_id"], "CANCELLED")
            q.run("INSERT INTO cancellations(booking_id,refund_amount) VALUES(%s,%s)", b["booking_id"], str(money(b["amount"])))
            q.run("INSERT INTO payments(booking_id,amount,payment_method,payment_status,transaction_reference) VALUES(%s,%s,'DEMO','REFUNDED',%s)", b["booking_id"], str(money(b["amount"])), "DEMO-"+secrets.token_hex(6))
            notify(q, user_id, f"{pnr}: booking CANCELLED, demo refund recorded.")
            return True

def reports():
    BookingService.expire()
    with tx() as q:
        return dict(trains=q.all(TRAIN_SQL + " WHERE t.active=1 ORDER BY t.train_number"),
            coaches=q.all("SELECT * FROM coaches ORDER BY train_id,code"),
            bookings=q.all("""SELECT b.pnr,b.user_id,b.status,b.amount,u.username,(SELECT payment_status FROM payments p WHERE p.booking_id=b.booking_id ORDER BY payment_id DESC LIMIT 1) AS payment
              FROM bookings b JOIN users u ON u.user_id=b.user_id ORDER BY b.booking_id DESC LIMIT 100"""))

def vacancy(number, date):
    BookingService.expire()
    with tx() as q:
        return q.all("""SELECT c.code,c.travel_class,COUNT(*) AS total,SUM(CASE WHEN x.status='AVAILABLE' THEN 1 ELSE 0 END) AS free FROM seats x
          JOIN coaches c ON c.coach_id=x.coach_id JOIN trains t ON t.train_id=x.train_id JOIN schedules s ON s.schedule_id=x.schedule_id
          WHERE t.active=1 AND t.train_number=%s AND s.journey_date=%s GROUP BY c.code,c.travel_class ORDER BY c.code""", number, date)
