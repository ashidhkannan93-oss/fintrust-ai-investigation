from app import database as d

if __name__ == "__main__":
    with d.Session(d.engine) as db:
        if not d.verify(db):
            raise SystemExit("Invalid audit chain")
        print("Audit chain verified")
