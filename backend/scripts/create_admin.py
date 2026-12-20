"""Controlled CLI provisioning for Administrator accounts (never auto-maps Reviewer -> Admin)."""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import getpass
import os
from pathlib import Path
import re
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.database import close_mongo_connection, connect_to_mongo
from app.core.security import hash_password
from app.schemas.auth import UserRole


def _validate_password(pw: str) -> None:
    if len(pw) < 10 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise SystemExit("Admin password must be at least 10 characters and include both letters and numbers.")


async def provision_admin(email: str, full_name: str, password: str, department: str) -> None:
    clean_email = email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", clean_email):
        raise SystemExit(f"Invalid email address: {clean_email}")
    _validate_password(password)

    db = await connect_to_mongo()
    try:
        now = datetime.now(timezone.utc)
        existing = await db.users.find_one({"email": clean_email})
        if existing:
            if existing.get("role") == UserRole.REVIEWER.value:
                raise SystemExit(
                    "Refusing automatic promotion of an existing Reviewer account to Admin. "
                    "Provision a dedicated Admin email instead."
                )
            await db.users.update_one(
                {"_id": existing["_id"]},
                {
                    "$set": {
                        "full_name": full_name.strip(),
                        "password_hash": hash_password(password),
                        "role": UserRole.ADMIN.value,
                        "department": department.strip(),
                        "is_active": True,
                        "updated_at": now,
                    }
                },
            )
            action = "ADMIN_ACCOUNT_PROVISIONED_UPDATE"
            res_id = str(existing["_id"])
        else:
            res = await db.users.insert_one(
                {
                    "email": clean_email,
                    "full_name": full_name.strip(),
                    "password_hash": hash_password(password),
                    "role": UserRole.ADMIN.value,
                    "department": department.strip(),
                    "is_active": True,
                    "preferred_language": "en",
                    "voice_output_enabled": True,
                    "created_at": now,
                    "last_login_at": None,
                }
            )
            action = "ADMIN_ACCOUNT_PROVISIONED"
            res_id = str(res.inserted_id)

        await db.audit_logs.insert_one(
            {
                "actor_email": "cli:create_admin",
                "actor_role": "system",
                "action": action,
                "resource_type": "user",
                "resource_id": res_id,
                "details": {"email": clean_email, "role": UserRole.ADMIN.value},
                "timestamp": now,
            }
        )
        print(f"[OK] Admin account ready: {clean_email}")
    finally:
        await close_mongo_connection()


def main() -> int:
    parser = argparse.ArgumentParser(description="Controlled NYAYA VISION Administrator Provisioning")
    parser.add_argument("--email", default=os.getenv("NYAYA_ADMIN_EMAIL", ""))
    parser.add_argument("--full-name", default=os.getenv("NYAYA_ADMIN_NAME", "System Administrator"))
    parser.add_argument("--department", default="Legal Metrology Administration")
    parser.add_argument("--password", default=os.getenv("NYAYA_ADMIN_PASSWORD", ""))
    args = parser.parse_args()

    email = args.email or input("Admin email: ").strip()
    pw = args.password or getpass.getpass("Admin password (min 10 chars, letters + digits): ")
    asyncio.run(provision_admin(email=email, full_name=args.full_name, password=pw, department=args.department))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
