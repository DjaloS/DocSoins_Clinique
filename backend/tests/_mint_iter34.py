import sys
from dotenv import load_dotenv
load_dotenv('/app/backend/.env')
sys.path.insert(0, '/app/backend')
import os
from pymongo import MongoClient
from auth import create_access_token
db = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
for e in sys.argv[1:]:
    u = db.users.find_one({"email": e})
    print(e, create_access_token(str(u['_id']), u['email'], u['role'], u.get('token_version', 0)))
