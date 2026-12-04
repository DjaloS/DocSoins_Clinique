"""python _notif_email.py on|off — toggle the e-mail channel (admin token from /tmp/tokens.json); 'on' restores all defaults."""
import json
import sys

import requests

B = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split("\n")[0].rstrip("/")
T = json.load(open("/tmp/tokens.json"))
CH = {"email": {"enabled": sys.argv[1] == "on", "provider": "Brevo", "daily_quota": 300},
      "sms": {"enabled": False, "provider": "", "daily_quota": 100},
      "whatsapp": {"enabled": False, "provider": "", "daily_quota": 100}}
US = {"confirmation": True, "reminder": True, "cancellation": True, "documents": True}
r = requests.put(f"{B}/api/admin/notifications", json={"channels": CH, "usages": US}, headers={"Authorization": f"Bearer {T['admin']}"})
print(r.status_code, requests.get(f"{B}/api/config").json()["reminder_channels"])
