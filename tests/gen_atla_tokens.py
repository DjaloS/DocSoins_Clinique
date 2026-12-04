# Generates access/refresh cookies for DEMO-ATLA accounts (preview tests only)
import asyncio, json, os, sys
from datetime import datetime, timezone
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from motor.motor_asyncio import AsyncIOMotorClient
import auth

EMAILS = ["kane@atlantique.gn", "sylla@atlantique.gn", "bah.infirmerie@atlantique.gn", "keita.labo@atlantique.gn", "sow.pharmacie@atlantique.gn",
          "barry.medecin@atlantique.gn", "soumah.medecin@atlantique.gn", "toure.secretariat@atlantique.gn", "conde.infirmerie@atlantique.gn", "camara.secretariat@atlantique.gn"]


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    out = {}
    for e in EMAILS:
        u = await db.users.find_one({"email": e})
        await db.users.update_one({"_id": u["_id"]}, {"$set": {"last_seen_at": datetime.now(timezone.utc).isoformat()}})
        v = u.get("token_version", 0)
        out[e] = {"access": auth.create_access_token(str(u["_id"]), e, u["role"], v), "refresh": auth.create_refresh_token(str(u["_id"]), v)}
    json.dump(out, open("/tmp/atla_tokens.json", "w"))
    print("ok", list(out))

asyncio.run(main())
