"""Data-access layer: MySQL (default) or SQLite (DB=sqlite, quick demo)."""
import os, sqlite3, datetime as dt
from contextlib import contextmanager
from werkzeug.security import generate_password_hash
from dotenv import load_dotenv
load_dotenv()
try:
    import mysql.connector as mysql
    IntegrityError = (sqlite3.IntegrityError, mysql.IntegrityError)
except ImportError:
    mysql, IntegrityError = None, (sqlite3.IntegrityError,)

def lite(): return os.getenv("DB", "sqlite") == "sqlite"
NAME = os.getenv("MYSQL_DATABASE", "train_db")

def connect(with_db=True):
    if lite():
        c = sqlite3.connect(os.getenv("SQLITE_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "railease_v3.db")), timeout=10, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return c
    cfg = dict(host=os.getenv("MYSQL_HOST", "localhost"), user=os.getenv("MYSQL_USER", "root"),
               password=os.getenv("MYSQL_PASSWORD", ""))
    if with_db: cfg["database"] = NAME
    return mysql.connect(**cfg)

class Q:
    def __init__(self, cur): self.cur = cur
    def run(self, sql, *a):
        if lite(): sql = sql.replace("%s", "?").replace(" FOR UPDATE", "")
        self.cur.execute(sql, a)
        return self.cur
    def all(self, sql, *a): return [dict(r) for r in self.run(sql, *a).fetchall()]
    def one(self, sql, *a):
        r = self.all(sql, *a)
        return r[0] if r else None

@contextmanager
def tx():
    """One transaction: commit on success, roll back on any error."""
    c = connect()
    try:
        if lite():
            c.execute("BEGIN IMMEDIATE")
            cur = c.cursor()
        else:
            cur = c.cursor(dictionary=True, buffered=True)
        yield Q(cur)
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()

def init_db():
    if not lite():
        c = connect(False); c.cursor().execute(f"CREATE DATABASE IF NOT EXISTS `{NAME}`"); c.close()
    text = open(os.path.join(os.path.dirname(__file__), "schema.sql")).read()
    if lite(): text = text.replace("INT AUTO_INCREMENT PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
    with tx() as q:
        for s in text.split(";"):
            if s.strip(): q.run(s)
        if q.one("SELECT 1 AS x FROM users LIMIT 1"): return
        q.run("INSERT INTO users(username,email,password_hash,role) VALUES(%s,%s,%s,'admin')",
              "admin", "admin@example.com", generate_password_hash(os.getenv("ADMIN_PASSWORD", "Admin@123")))
        for code, name, city in [("SBC","KSR Bengaluru","Bengaluru"),("MYS","Mysuru Junction","Mysuru"),("MAS","MGR Chennai Central","Chennai"),
                ("HYB","Hyderabad Deccan","Hyderabad"),("CSMT","Mumbai CSMT","Mumbai"),("NDLS","New Delhi","Delhi"),("PUNE","Pune Junction","Pune"),("HWH","Howrah","Kolkata"),("CBE","Coimbatore Junction","Coimbatore"),("MAQ","Mangaluru Central","Mangaluru")]:
            q.run("INSERT INTO stations(station_code,station_name,city) VALUES(%s,%s,%s)", code, name, city)
    from services import TrainService
    DAY, NIGHT = [("C1","CC",40,1),("C2","CC",40,1),("E1","EC",20,2.2)], [("S1","SL",32,1),("B1","3A",24,2.4),("B2","3A",24,2.4),("A1","2A",18,3.4),("H1","1A",8,5.6)]
    rows = """SBC MYS 12614 Wodeyar_Express 15:15 17:45 180 D
SBC MYS 20660 Mysuru_Vande_Bharat 06:00 07:45 410 D
MYS SBC 12613 Tippu_Express 11:30 14:00 180 D
SBC MAS 12008 Shatabdi_Express 06:00 11:00 785 D
MAS SBC 12639 Brindavan_Express 07:40 13:40 190 D
SBC HYB 12786 Kacheguda_Express 18:20 05:40 420 N
HYB SBC 12785 Bengaluru_Express 19:05 06:25 420 N
MAS HYB 12603 Hyderabad_Express 16:45 05:25 450 N
SBC CSMT 11302 Udyan_Express 20:10 19:50 560 N
CSMT SBC 11301 Bengaluru_Udyan 08:10 08:00 560 N
CSMT PUNE 12127 Intercity_Express 06:40 09:57 140 D
CSMT NDLS 12951 Rajdhani_Express 17:00 08:35 900 N
NDLS CSMT 12952 Mumbai_Rajdhani 16:55 08:35 900 N
SBC NDLS 12627 Karnataka_Express 19:20 09:00 850 N
NDLS HWH 12302 Howrah_Rajdhani 16:50 09:55 880 N
SBC CBE 12677 Ernakulam_Intercity 06:10 12:35 210 D
CBE SBC 12678 Coimbatore_Intercity 14:20 20:50 210 D
MAS CBE 12675 Kovai_Express 06:10 13:50 240 D
SBC MAQ 16511 Mangaluru_Express 20:15 06:55 330 N
MAQ SBC 16512 Bengaluru_Night_Express 19:00 05:30 330 N
HWH MAS 12839 Chennai_Mail 23:55 03:45 640 N"""
    for line in rows.split("\n"):
        src, dst, num, name, dep, arr, base, kind = line.split()
        tid = TrainService.save_train(dict(train_number=num, train_name=name.replace("_"," "), source=src, destination=dst))
        for code, cls, seats, mult in (DAY if kind == "D" else NIGHT):
            TrainService.save_coach(tid, code, cls, seats, int(base)*mult)
        for n in range(30):
            TrainService.add_schedule(tid, str(dt.date.today() + dt.timedelta(n+1)), dep, arr)
