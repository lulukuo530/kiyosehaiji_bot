"""Garmin Connect Personal API：抓指定期間的跑步（與 Strava 重複的會在 merge 去掉）。"""

from datetime import UTC, date, datetime

import requests

from kiyosehaiji.runs import HARD_FROM_ZONE, Run

BASE = "https://personal.connectapi.garmin.com"
TIMEOUT = 30
RUN_TYPES = {"running", "treadmill_running", "trail_running"}


def make_session(api_key: str) -> requests.Session:
    # access token 24 小時有效且沒有 refresh，每次執行都用金鑰換新的
    resp = requests.post(
        f"{BASE}/personalapitoken-service/personal-api/personal-api-key/token",
        headers={"Authorization": f"ApiKey {api_key}"},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {resp.text.strip()}"
    return session


def _hard_seconds(a: dict) -> float | None:
    if a.get("hrTimeInZone_1") is None:
        return None
    return sum(a.get(f"hrTimeInZone_{i}") or 0 for i in range(HARD_FROM_ZONE, 6))


def fetch_runs(session: requests.Session, start: date, end: date) -> list[Run]:
    resp = session.get(
        BASE + "/activitylist-service/activities/search/activities",
        params={"start": 0, "limit": 100, "startDate": start, "endDate": end},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    return [
        Run(
            start=datetime.strptime(a["startTimeGMT"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC),
            meters=a["distance"],
            seconds=a["duration"],
            heartrate=a.get("averageHR"),
            load=a.get("activityTrainingLoad"),
            hard_seconds=_hard_seconds(a),
            cadence=a.get("averageRunningCadenceInStepsPerMinute"),
            stride_m=a["avgStrideLength"] / 100 if a.get("avgStrideLength") else None,
            vratio=a.get("avgVerticalRatio"),
            label=a.get("trainingEffectLabel"),
            max_hr=a.get("maxHR"),
            te=a.get("aerobicTrainingEffect"),
            vosc_cm=a.get("avgVerticalOscillation"),
            gct_ms=a.get("avgGroundContactTime"),
            power=a.get("avgPower"),
            vo2max=a.get("vO2MaxValue"),
        )
        for a in resp.json()
        if a["activityType"]["typeKey"] in RUN_TYPES
    ]
