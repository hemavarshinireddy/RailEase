import os, sys, datetime as dt, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ["DB"] = "sqlite"
from db import init_db
from services import *
from app import app
DAY = str(dt.date.today() + dt.timedelta(2))

@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path/"t.db")); init_db()

def user(name="asha"):
    AuthService.register_user(name, name+"@x.com", "secret123")
    return AuthService.login(name, "secret123")["user_id"]
def train(): return next(t for t in TrainService.search_trains("SBC", "MYS", DAY, "CC") if t["train_number"]=="12614")
def book(uid, seat=1):
    t = train()
    return BookingService.create_booking(uid, t["train_id"], t["schedule_id"], [dict(full_name="Asha R", age=20, gender="Female", seat_number=f"C1-{seat}")])

def test_auth():
    user()
    assert AuthService.login("asha", "wrong") is None
    with pytest.raises(Invalid): user()

def test_search_and_validation():
    assert TrainService.search_trains("HYB", "MAS") == []
    with pytest.raises(Invalid): TrainService.search_trains("SBC", "SBC")
    t = train()
    with pytest.raises(Invalid): BookingService.create_booking(user(), t["train_id"], t["schedule_id"], [dict(full_name="", age=-1, gender="x", seat_number="C1-1")])

def test_pay_cancel_once_and_ownership():
    a, b = user(), user("ravi"); p = book(a)
    with pytest.raises(Invalid): book(b)
    assert TicketService.get_ticket_by_pnr(p, b) is None
    PaymentService.record_payment(p, a, "180", "SUCCESS")
    assert train()["available"] == 79
    CancellationService.cancel_booking(p, a)
    with pytest.raises(Invalid): CancellationService.cancel_booking(p, a)
    assert train()["available"] == 80

def test_failed_payment_releases_seat():
    a = user(); p = book(a)
    PaymentService.record_payment(p, a, "180", "FAILED")
    assert TicketService.get_ticket_by_pnr(p, a)["status"] == "PAYMENT_FAILED" and train()["available"] == 80

def test_pages_and_admin_protection():
    uid = user(); c = app.test_client(); t = train()
    assert c.get("/").status_code == 200 and c.get("/my").status_code == 302
    with c.session_transaction() as s: s.update(uid=uid, name="asha", role="customer")
    assert c.get("/admin/trains").status_code == 403
    for u in ["/trains?source=SBC&destination=MYS", f"/book/{t['train_id']}?schedule_id={t['schedule_id']}", "/my"]:
        assert c.get(u).status_code == 200
    p = book(uid)
    assert b"PAYMENT PENDING" in c.get(f"/payment/{p}").data
    with c.session_transaction() as s: s["role"] = "admin"
    assert c.get("/admin/trains").status_code == 200

def test_dropdowns_no_match_past_date_retry_and_review():
    assert len(TrainService.stations()) == 10
    assert b"KSR Bengaluru" in app.test_client().get("/").data
    assert TrainService.search_trains("SBC", "MYS", "2099-01-01") == []
    with pytest.raises(Invalid): TrainService.search_trains("SBC", "MYS", "2000-01-01")
    a = user(); p = book(a)
    PaymentService.record_payment(p, a, "180", "FAILED"); BookingService.retry(p, a)
    PaymentService.record_payment(p, a, "180", "SUCCESS")
    assert TicketService.get_ticket_by_pnr(p, a)["status"] == "CONFIRMED"
    c = app.test_client(); t = train()
    with c.session_transaction() as s: s.update(uid=a, name="asha", role="customer", csrf="k")
    r = c.post(f"/book/{t['train_id']}", data=dict(csrf="k", schedule_id=t["schedule_id"], seat="C1-2", **{"name_C1-2":"Ravi","age_C1-2":"30","gender_C1-2":"Male"}))
    assert b"Review booking" in r.data
    assert c.get(f"/vacancy?number=12614&date={DAY}").status_code == 200

def test_used_station_cannot_be_deleted():
    with pytest.raises(Invalid): TrainService.save_station(None, None, None, TrainService.stations()[0]["station_id"], True)
    import manage; manage.reset()
    assert len(TrainService.stations()) == 10

def test_coach_layout_depends_on_class():
    t = TrainService.search_trains("SBC", "HYB", DAY, "3A")[0]
    j = AvailabilityService.journey(t["train_id"], t["schedule_id"], "3A")
    assert list(j["coaches"]) == ["B1", "B2"]
    assert [s["berth"] for s in j["coaches"]["B1"][:8]] == ["LB","MB","UB","LB","MB","UB","SL","SU"]
