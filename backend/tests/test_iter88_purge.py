# Iter88: unit tests for seed._purge_orphans / seed._purge_demo_accounts on a TEMPORARY Mongo database (never the preview DB)
import asyncio
import os
import sys
import uuid

import pytest
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import seed  # noqa: E402
import demo  # noqa: E402

PREVIEW_DB = os.environ.get("DB_NAME", "keneya_sante_guinee")


def _run(coro_fn, demo_on=False):
    async def main():
        name = f"tmp_iter88_{uuid.uuid4().hex[:8]}"
        assert name != PREVIEW_DB
        client = AsyncIOMotorClient(os.environ["MONGO_URL"])
        tdb = client[name]
        orig_db, orig_demo = seed.db, demo.demo_enabled
        seed.db = tdb
        demo.demo_enabled = lambda request=None: demo_on
        try:
            return await coro_fn(tdb)
        finally:
            seed.db, demo.demo_enabled = orig_db, orig_demo
            await client.drop_database(name)
            client.close()
    return asyncio.run(main())


async def _fixture(tdb):
    admin = ObjectId(); real_doc_user = ObjectId(); real_patient = ObjectId()
    demo_doc_u = ObjectId(); demo_sec = ObjectId(); demo_pat = ObjectId()
    await tdb.users.insert_many([
        {"_id": admin, "email": "souleymaned441@gmail.com", "role": "admin"},
        {"_id": real_doc_user, "email": "real.doc@x.gn", "role": "doctor"},
        {"_id": real_patient, "email": "real.p@x.gn", "role": "patient"},
        {"_id": demo_doc_u, "email": "dr.diallo@keneya.gn", "role": "doctor"},
        {"_id": demo_sec, "email": "secretariat@keneya.gn", "role": "secretary"},
        {"_id": demo_pat, "email": "patient@keneya.gn", "role": "patient"},
    ])
    await tdb.doctors.insert_many([
        {"id": "real-doc", "user_id": str(real_doc_user), "name": "Real", "clinic_id": "clinic-admin"},
        {"id": "demo-doc", "user_id": str(demo_doc_u), "name": "Dr Mariama Diallo", "is_demo": True, "clinic_id": "clinic-kaloum"},
        {"id": "demo-orphan-doc", "user_id": None, "name": "Example", "is_demo": True},
    ])
    await tdb.clinics.insert_many([
        {"id": "clinic-admin", "name": "Clinique Admin"},
        {"id": "clinic-kaloum", "name": "Centre Médical de Kaloum"},
        {"id": "clinic-kaloum-used", "name": "Centre Médical de Kaloum"},
        {"id": "clinic-admin-unused", "name": "Clinique Admin 2"},
    ])
    await tdb.doctors.insert_one({"id": "real-doc-2", "user_id": str(real_doc_user), "name": "R2", "clinic_id": "clinic-kaloum-used"})
    ghost_user = str(ObjectId())
    await tdb.appointments.insert_many([
        {"id": "a-real", "patient_id": str(real_patient), "doctor_id": "real-doc"},
        {"id": "a-ghost-patient", "patient_id": ghost_user, "doctor_id": "real-doc"},
        {"id": "a-ghost-doctor", "patient_id": str(real_patient), "doctor_id": "ghost-doc"},
        {"id": "a-demo", "patient_id": str(demo_pat), "doctor_id": "demo-doc"},
        {"id": "a-null", "patient_id": None, "doctor_id": "real-doc"},
    ])
    await tdb.invoices.insert_many([
        {"id": "i-real", "doctor_id": "real-doc"}, {"id": "i-ghost", "doctor_id": "r1-cash-xyz"},
        {"id": "i-demo", "doctor_id": "demo-doc"},
    ])
    await tdb.daily_cash_journals.insert_many([{"id": "j-ghost", "doctor_user_id": ghost_user}, {"id": "j-real", "doctor_user_id": str(real_doc_user)}])
    await tdb.secretariat_options.insert_many([{"owner_id": str(demo_doc_u)}, {"owner_id": ghost_user}, {"owner_id": str(real_doc_user)}])
    await tdb.subscriptions.insert_many([{"user_id": ghost_user}, {"user_id": str(real_doc_user)}])
    await tdb.admin_audit_logs.insert_many([{"id": "al1", "actor_id": str(admin), "target_id": ghost_user}])
    await tdb.admin_users.insert_one({"user_id": str(admin), "role": "SUPER_ADMIN"})
    for c in ("drug_catalog", "icd10", "settings", "plan_settings", "app_settings"):
        await tdb[c].insert_one({"k": c, "user_id": ghost_user})
    return dict(admin=admin, demo_users=[demo_doc_u, demo_sec, demo_pat], ghost=ghost_user)


async def _ids(tdb, c, key="id"):
    return sorted([d.get(key) for d in await tdb[c].find({}).to_list(100)], key=str)


class TestPurgeOrphans:
    def test_orphans_removed_and_kept(self):
        async def body(tdb):
            await _fixture(tdb)
            await seed._purge_orphans()
            appts = await _ids(tdb, "appointments")
            assert appts == sorted(["a-real", "a-demo", "a-null"]) or appts == sorted(["a-real", "a-null"]), appts
            assert "a-ghost-patient" not in appts and "a-ghost-doctor" not in appts
            inv = await _ids(tdb, "invoices")
            assert "i-ghost" not in inv and "i-real" in inv
            # is_demo doctors removed
            assert await tdb.doctors.count_documents({"is_demo": True}) == 0
            assert await tdb.doctors.count_documents({"id": "real-doc"}) == 1
            # after demo doctor removal, its invoices/appts become orphans? check (same pass: valid computed after delete)
            assert "i-demo" not in inv, "invoice of deleted demo doctor should be purged"
            assert "a-demo" not in appts
            assert await _ids(tdb, "daily_cash_journals") == ["j-real"]
            assert await tdb.subscriptions.count_documents({}) == 1
            # clinics: unused Kaloum removed, used Kaloum + admin clinics kept
            cl = await _ids(tdb, "clinics")
            assert cl == sorted(["clinic-admin", "clinic-kaloum-used", "clinic-admin-unused"]), cl
            # reference collections kept
            for c in ("drug_catalog", "icd10", "settings", "plan_settings", "app_settings"):
                assert await tdb[c].count_documents({}) == 1, c
            assert await tdb.users.count_documents({}) == 6
            assert await tdb.admin_audit_logs.count_documents({}) == 1
            assert await tdb.admin_users.count_documents({}) == 1
        _run(body)

    def test_noop_when_demo_enabled(self):
        async def body(tdb):
            await _fixture(tdb)
            await seed._purge_orphans()
            await seed._purge_demo_accounts()
            assert await tdb.appointments.count_documents({}) == 5
            assert await tdb.doctors.count_documents({}) == 4
            assert await tdb.users.count_documents({}) == 6
            assert await tdb.clinics.count_documents({}) == 4
        _run(body, demo_on=True)


class TestPurgeDemoAccounts:
    def test_demo_accounts_and_linked_data_removed(self):
        async def body(tdb):
            f = await _fixture(tdb)
            await seed._purge_demo_accounts()
            emails = sorted([u["email"] for u in await tdb.users.find({}).to_list(20)])
            assert emails == sorted(["souleymaned441@gmail.com", "real.doc@x.gn", "real.p@x.gn"])
            assert await tdb.doctors.count_documents({"id": "demo-doc"}) == 0
            assert await tdb.appointments.count_documents({"id": "a-demo"}) == 0
            assert await tdb.invoices.count_documents({"id": "i-demo"}) == 0
            assert await tdb.secretariat_options.count_documents({"owner_id": str(f["demo_users"][0])}) == 0
            assert await tdb.clinics.count_documents({"id": "clinic-kaloum"}) == 0
            assert await tdb.clinics.count_documents({"id": "clinic-admin"}) == 1
            assert await tdb.appointments.count_documents({"id": "a-real"}) == 1
        _run(body)

    def test_full_sequence_like_seed_all(self):
        async def body(tdb):
            await _fixture(tdb)
            await seed._purge_demo_accounts()
            await seed._purge_orphans()
            assert await tdb.users.count_documents({"email": {"$regex": "@keneya.gn$"}}) == 0
            assert await _ids(tdb, "appointments") == sorted(["a-real", "a-null"])
            assert await _ids(tdb, "invoices") == ["i-real"]
            assert await tdb.doctors.count_documents({}) == 2
        _run(body)

    def test_preview_db_untouched(self):
        async def check():
            c = AsyncIOMotorClient(os.environ["MONGO_URL"])
            d = c[PREVIEW_DB]
            n = await d.users.count_documents({"email": {"$in": list(demo.DEMO_EMAILS)}})
            doc = await d.doctors.count_documents({"is_demo": True})
            names = await c.list_database_names()
            c.close()
            return n, doc, names
        n, doc, names = asyncio.run(check())
        assert n == 3
        assert doc >= 1
        assert not [x for x in names if x.startswith("tmp_iter88_")]
