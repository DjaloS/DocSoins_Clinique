# Iteration 104 : suppression des comptes TEST- (par id) et de leurs données créées pendant ce test. `python tests/iter104_cleanup.py`
import json
import os

from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
acc = json.load(open("/tmp/test_accounts.json"))
uids = [v["uid"] for v in acc.values()]
pat = acc["patient"]["uid"]
doc = acc["doctor"]["uid"]
print("consultations", db.consultations.delete_many({"doctor_user_id": doc}).deleted_count)
print("patient_records", db.patient_records.delete_many({"patient_id": pat}).deleted_count)
print("drafts", db.consult_drafts.delete_many({"doctor_user_id": {"$in": uids}}).deleted_count)
print("notifications", db.notifications.delete_many({"user_id": {"$in": uids}}).deleted_count)
print("access_log", db.record_access_log.delete_many({"$or": [{"patient_id": pat}, {"doctor_user_id": {"$in": uids}}]}).deleted_count)
print("appts", db.appointments.delete_many({"$or": [{"doctor_id": {"$in": ["TEST-doctor", "TEST-doctor2"]}}, {"patient_id": pat}]}).deleted_count)
print("subs", db.subscriptions.delete_many({"doctor_user_id": {"$in": uids}}).deleted_count)
print("sec opts", db.secretariat_options.delete_many({"owner_id": doc}).deleted_count)
print("doctors", db.doctors.delete_many({"id": {"$in": ["TEST-doctor", "TEST-doctor2"]}}).deleted_count)
print("users", db.users.delete_many({"_id": {"$in": [ObjectId(u) for u in uids]}}).deleted_count)
