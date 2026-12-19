import requests
token = input("IG_ACCESS_TOKEN: ").strip()
for base in ["https://graph.instagram.com/v25.0", "https://graph.facebook.com/v25.0"]:
    r = requests.get(f"{base}/me", params={"fields": "user_id,username", "access_token": token}, timeout=20)
    print(base, r.status_code, r.text[:200])