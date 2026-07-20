import requests, json
APP_ID = "cli_aa86faf8b6f91bb5"
APP_SECRET = "your_secret_here"
r = requests.post("https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal", json={"app_id": APP_ID, "app_secret": APP_SECRET}, timeout=10).json()
token = r["tenant_access_token"]

# Check what scopes/permissions the app has
print("=== App Scopes ===")
r = requests.get(
    f"https://open.feishu.cn/open-apis/auth/v3/app_access_token/internal",
    headers={"Authorization": f"Bearer {token}"},
).json()
print(json.dumps(r, indent=2, ensure_ascii=False)[:500])

# Check app info
print("\n=== App Info ===")
r = requests.get(
    "https://open.feishu.cn/open-apis/application/v3/app/list",
    headers={"Authorization": f"Bearer {token}"},
)
print(f"Status: {r.status_code}")
print(r.text[:800])

# Check bot management
print("\n=== Bot Management ===")
r = requests.get(
    "https://open.feishu.cn/open-apis/application/v6/applications/cli_aa86faf8b6f91bb5/app_version",
    headers={"Authorization": f"Bearer {token}"},
)
print(f"Status: {r.status_code}")
print(r.text[:800])
