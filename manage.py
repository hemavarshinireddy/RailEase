"""python manage.py reset --yes   |   python manage.py create-admin NAME EMAIL PASSWORD"""
import sys
from db import init_db, tx, lite

def reset():
    with tx() as q:
        for t in ["cancellations","notifications","payments","passengers","seats","bookings","schedules","coaches","trains","routes","stations","users"]:
            q.run(f"DROP TABLE IF EXISTS {t}")
    init_db()

if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["reset","--yes"]: reset(); print("Database reset and reseeded.")
    elif len(a) == 4 and a[0] == "create-admin":
        from services import AuthService
        init_db(); AuthService.register_user(*a[1:])
        with tx() as q: q.run("UPDATE users SET role='admin' WHERE username=%s", a[1])
        print("Admin created.")
    else: print(__doc__ + "\nWARNING: reset deletes ALL project data.")
