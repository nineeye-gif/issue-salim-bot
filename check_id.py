import requests
token = input("IG_ACCESS_TOKEN: ").strip()
r = requests.get(
    "https://graph.facebook.com/v25.0/me",
    params={"fields": "username,media_count", "access_token": token},
    timeout=20,
)
print(r.status_code, r.text[:300])