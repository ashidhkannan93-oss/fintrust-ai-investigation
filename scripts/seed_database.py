import argparse
import json
import os
import secrets
from getpass import getpass
from pathlib import Path
from app import database as d, knowledge
from app.security import hash_password

ROLES = ("customer", "analyst", "auditor", "admin")
FIXTURES = Path(__file__).resolve().parents[1] / "data" / "fixtures"


def seed(hashes):
    d.initialize()
    with d.write() as db:
        for model, key in [
            (d.Customer, "customer_id"),
            (d.Transaction, "transaction_id"),
            (d.DeviceEvidence, "transaction_id"),
            (d.AuthenticationEvent, "transaction_id"),
            (d.CustomerDisputeHistory, "customer_id"),
            (d.CustomerConfirmation, "case_id"),
        ]:
            for item in json.loads((FIXTURES / f"{model.__tablename__}.json").read_text()):
                if not db.get(model, item[key]):
                    db.add(model(id=item[key], data=item))
        for doc in knowledge.documents():
            db.merge(d.PolicyDocument(id=doc["document_id"], data=doc))
        for role in ROLES:
            if not db.get(d.User, role):
                db.add(
                    d.User(
                        username=role,
                        role=role,
                        customer_id="CUST-1024" if role == "customer" else None,
                        password_hash=hashes[role],
                    )
                )
        for case in json.loads((FIXTURES / "cases.json").read_text()):
            if not db.get(d.FraudDisputeCase, case["case_id"]):
                d.create_case(db, case, {"username": "fixture", "role": "system"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--generate", action="store_true", help="Create private local-only demo passwords (POSIX)"
    )
    args = parser.parse_args()
    d.initialize()
    with d.Session(d.engine) as db:
        missing = [r for r in ROLES if not db.get(d.User, r)]
    generated = {}
    if args.generate and missing:
        if os.name != "posix":
            raise SystemExit("Use interactive seeding on Windows")
        generated = {role: secrets.token_urlsafe(24) for role in missing}
        with os.fdopen(
            os.open("data/local-demo.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
        ) as file:
            json.dump(generated, file, indent=2)
        print("Local demo only: credentials stored privately in data/local-demo.json")
    hashes = {}
    for role in missing:
        password = generated.get(role) or getpass(
            f"New local {role} password (12-256 characters): "
        )
        if not 12 <= len(password) <= 256 or password.strip() != password:
            raise SystemExit("Invalid length or surrounding whitespace")
        hashes[role] = hash_password(password)
    seed(hashes)
    print("Fictional cases and demo users initialized.")
