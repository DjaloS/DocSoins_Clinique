# Peek at documents list for UI test ids
import requests
from dotenv import dotenv_values
B = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
P = dotenv_values("/app/backend/.env")["SEED_USER_PASSWORD"]
for e in ["dr.diallo@keneya.gn", "secretariat@keneya.gn"]:
    s = requests.Session()
    s.post(f"{B}/api/auth/login", json={"email": e, "password": P})
    d = s.get(f"{B}/api/documents").json()
    print(e, "todo", d["todo"], [(i["id"], i["type"], i["state"], i["ref"], i["patient_name"], i["date"]) for i in d["items"]])
    print(s.get(f"{B}/api/documents/nav").json())
    print([(i.get("id"), i.get("name"), i.get("phone_masked"), i.get("birth_date"), i.get("next_appointment")) for i in s.get(f"{B}/api/patients/mine", params={"q": "bah", "limit": 5}).json()["items"]])
