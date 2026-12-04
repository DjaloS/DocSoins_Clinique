# Iteration 105 : RDV TEST_ aujourd'hui 23:30 pour le médecin démo (bouton « Annoncer un retard »). `add|clean`
import os, sys
from datetime import datetime, timezone
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from pymongo import MongoClient
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
d = db.doctors.find_one({'user_id': str(db.users.find_one({'email': 'dr.diallo@keneya.gn'})['_id'])})
t = datetime.now(timezone.utc).strftime('%Y-%m-%d')
if sys.argv[1] == 'add':
    p = db.users.find_one({'email': 'test_iter105_pat1@docsoins.test'})
    db.appointments.insert_one({'id': 'TEST105-today', 'doctor_id': d['id'], 'patient_id': str(p['_id']), 'patient_name': 'TEST_Pat Un Iter105',
                                'date': t, 'start_time': '23:30', 'end_time': '23:59', 'status': 'CONFIRMED', 'mode': 'IN_PERSON', 'iter105': True,
                                'created_at': datetime.now(timezone.utc).isoformat()})
else:
    print(db.appointments.delete_many({'id': 'TEST105-today'}).deleted_count)
    print(db.cabinet_live.find_one({'doctor_id': d['id']}, {'_id': 0}) if 'cabinet_live' in db.list_collection_names() else 'no coll')
