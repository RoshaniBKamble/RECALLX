"""Create one-time Clerk sign-in tickets for the test users (headless browser checks). Prints JSON."""
import json, sys, urllib.parse
import httpx
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import live_smoke as s

H = {"Authorization": f"Bearer {s.SK}"}
out = {}
for n in sys.argv[1:] or ["alice", "carol"]:
    email = f"{n}+clerk_test@recallx.dev"
    uid = httpx.get(f"https://api.clerk.com/v1/users?email_address={urllib.parse.quote(email)}", headers=H).json()[0]["id"]
    out[n] = httpx.post("https://api.clerk.com/v1/sign_in_tokens", headers=H, json={"user_id": uid, "expires_in_seconds": 1800}).json()["token"]
print(json.dumps(out))
