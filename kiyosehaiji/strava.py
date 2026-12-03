"""Strava API：用 refresh token 換 access token，抓指定期間的跑步。"""

import logging
from datetime import datetime

import requests

from kiyosehaiji.runs import Run

TIMEOUT = 30
log = logging.getLogger(__name__)
RUN_TYPES = {"Run", "TrailRun", "VirtualRun"}


def make_session(client_id: str, client_secret: str, refresh_token: str) -> requests.Session:
    resp = requests.post(
        "https://www.strava.com/oauth/token",
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    body = resp.json()
    if body.get("refresh_token") != refresh_token:
        # shortcut: Strava 換發新 refresh token 時不自動寫回 Secret Manager，要手動更新，見 README
        log.error("Strava refresh token 已更換，請更新 kiyosehaiji-strava-refresh-token")
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {body['access_token']}"
    return session


def fetch_runs(session: requests.Session, start: datetime, end: datetime) -> list[Run]:
    resp = session.get(
        "https://www.strava.com/api/v3/athlete/activities",
        params={"after": int(start.timestamp()), "before": int(end.timestamp()), "per_page": 100},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    return [
        Run(
            start=datetime.fromisoformat(a["start_date"]),
            meters=a["distance"],
            seconds=a["moving_time"],
            heartrate=a.get("average_heartrate"),
            gear_id=a.get("gear_id"),
            max_hr=a.get("max_heartrate"),
        )
        for a in resp.json()
        if a["type"] in RUN_TYPES
    ]


def fetch_shoes(session: requests.Session, runs: list[Run]) -> list[tuple[str, float]]:
    """回傳這些跑步用過的鞋子 (名稱, 累積公里)。"""
    shoes = []
    for gear_id in {r.gear_id for r in runs if r.gear_id}:
        resp = session.get(f"https://www.strava.com/api/v3/gear/{gear_id}", timeout=TIMEOUT)
        resp.raise_for_status()
        gear = resp.json()
        shoes.append((gear.get("name") or "跑鞋", gear["distance"] / 1000))
    return shoes
