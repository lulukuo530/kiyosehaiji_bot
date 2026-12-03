"""一次性：瀏覽器授權 Strava（activity:read_all），印出 refresh token 給你貼進 .envrc。"""

import os
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import requests

PORT = 8000
REDIRECT = f"http://localhost:{PORT}"
code: list[str] = []
scopes: list[str] = []


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        query = parse_qs(urlparse(self.path).query)
        if "code" in query:
            code.append(query["code"][0])
            scopes.append(query.get("scope", [""])[0])
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write("授權完成，可以關閉這個分頁".encode() if code else b"missing code")

    def log_message(self, *args):
        pass


url = "https://www.strava.com/oauth/authorize?" + urlencode(
    {
        "client_id": os.environ["STRAVA_CLIENT_ID"],
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "scope": "activity:read_all",
        "approval_prompt": "auto",
    }
)
print("開啟瀏覽器授權：", url)
webbrowser.open(url)
HTTPServer(("localhost", PORT), Handler).handle_request()
if not code:
    raise SystemExit("沒收到授權碼（是否按了拒絕？）")

resp = requests.post(
    "https://www.strava.com/oauth/token",
    data={
        "client_id": os.environ["STRAVA_CLIENT_ID"],
        "client_secret": os.environ["STRAVA_CLIENT_SECRET"],
        "code": code[0],
        "grant_type": "authorization_code",
    },
    timeout=30,
)
resp.raise_for_status()
body = resp.json()
# Strava 授權頁可以取消勾選，要確認真的拿到 activity:read_all
if "activity:read_all" not in scopes[0]:
    raise SystemExit(f"授權範圍不足（{scopes[0]}），請重跑並勾選查看所有活動")
print("\n貼進 .envrc：\nexport STRAVA_REFRESH_TOKEN=" + body["refresh_token"])
