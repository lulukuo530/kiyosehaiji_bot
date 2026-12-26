"""python -m kiyosehaiji [auto|weekly|run] [--hours=12] [--dry-run] [--now=YYYY-MM-DD[THH:MM]]

run：這次執行前 --hours 小時內結束的跑步各一則分析。weekly：本週總結與下週建議（預設）。
auto：排程用，一律做 run；週日 22:00 之後再加 weekly。
"""

import logging
import os
import sys
import time as clock
from datetime import date, datetime, time, timedelta

import requests

from kiyosehaiji import garmin, report, strava, telegram
from kiyosehaiji.runs import TZ, merge, previous

log = logging.getLogger(__name__)
RETRY_WAITS = (10, 30, 60)  # 讀取失敗後每次重試前等幾秒；整點常遇到 Garmin 504，拉長到約 2 分鐘
HTTP_REASONS = {401: "金鑰失效", 403: "沒有權限", 429: "請求過多"}


def reason(exc: Exception) -> str:
    """讀取失敗的簡短原因，附在 Telegram 警告後面。"""
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        code = exc.response.status_code
        text = HTTP_REASONS.get(code, "伺服器錯誤" if code >= 500 else "")
        step = "，登入時" if "token" in (exc.response.url or "") else ""
        return f"{code} {text}".strip() + step
    if isinstance(exc, requests.Timeout):
        return "逾時"
    if isinstance(exc, requests.ConnectionError):
        return "連線失敗"
    if isinstance(exc, KeyError):
        return f"缺少 {exc.args[0]}"
    return type(exc).__name__


def fetch_with_retry(name, fetch, waits=RETRY_WAITS):
    """失敗就依 waits 等一段時間再試；全部失敗則丟出最後一次的例外。"""
    for wait in (*waits, None):
        try:
            return fetch()
        except Exception as exc:
            if wait is None or isinstance(exc, KeyError):
                raise
            log.warning("%s 讀取失敗（%s），%d 秒後重試", name, reason(exc), wait)
            clock.sleep(wait)


def _strava(env, start, end):
    session = strava.make_session(
        env["STRAVA_CLIENT_ID"], env["STRAVA_CLIENT_SECRET"], env["STRAVA_REFRESH_TOKEN"]
    )
    runs = strava.fetch_runs(session, start, end)
    return runs, strava.fetch_shoes(session, runs)


def collect(first: date, last: date, only: str | None):
    """抓 first~last（含）的跑步；單一來源失敗不影響另一個。回傳 (runs, shoes, failed)。"""
    env = os.environ
    start = datetime.combine(first, time.min, TZ)
    end = datetime.combine(last + timedelta(days=1), time.min, TZ)
    sources = {
        "Strava": lambda: _strava(env, start, end),
        "Garmin": lambda: garmin.fetch_runs(
            garmin.make_session(env["GARMIN_API_KEY"]), first, last
        ),
    }
    results, failed = {}, []
    for name, fetch in sources.items():
        if only and name.lower() != only:
            continue
        try:
            results[name] = fetch_with_retry(name, fetch)
        except Exception as exc:
            log.exception("%s 讀取失敗", name)
            failed.append(f"{name}（{reason(exc)}）")
    if not results:
        raise RuntimeError("Strava、Garmin 都讀取失敗")
    strava_runs, shoes = results.get("Strava", ([], []))
    runs = merge(results.get("Garmin", []), strava_runs)
    return [r for r in runs if start <= r.start < end], shoes, failed


def weekly_message(today: date, only: str | None = None) -> str:
    monday = today - timedelta(days=today.weekday())
    runs, shoes, failed = collect(monday - timedelta(days=35), monday + timedelta(days=6), only)
    text = report.weekly(runs, monday, today, shoes)
    return text + ("\n\n⚠️ 讀取失敗：" + "、".join(failed) if failed else "")


def run_messages(now: datetime, hours: int, only: str | None = None) -> list[str]:
    today = now.date()
    monday = today - timedelta(days=today.weekday())
    runs, _, failed = collect(monday - timedelta(days=35), today, only)  # 目標要用上週結果算
    since = now - timedelta(hours=hours)
    week, p = report.progress(runs, monday)
    texts = [
        report.run_report(r, week, p, previous(runs, r))
        for r in runs
        if since <= r.start + timedelta(seconds=r.seconds) < now
    ]
    return [t + ("\n\n⚠️ 讀取失敗：" + "、".join(failed) if failed else "") for t in texts]


def modes(args: list[str], now: datetime) -> tuple[bool, bool]:
    """回傳 (要不要做 run, 要不要做 weekly)。"""
    if "auto" in args:
        return True, now.weekday() == 6 and now.hour >= 21  # 排程 21:56，避開整點
    return "run" in args, "run" not in args


def main() -> None:
    args = sys.argv[1:]
    flag = lambda name: next((a[len(name) + 3 :] for a in args if a.startswith(f"--{name}=")), None)
    now = datetime.now(TZ)
    if demo := flag("now"):
        now = datetime.fromisoformat(demo).replace(tzinfo=TZ)
    only = flag("source")  # 比對用：只用單一來源
    do_run, do_weekly = modes(args, now)
    texts = run_messages(now, int(flag("hours") or 12), only) if do_run else []
    if do_weekly:
        texts.append(weekly_message(now.date(), only))  # 放最後，內容才含剛跑完的那次
    if not texts:
        print("沒有新的跑步")
    for text in texts:
        if "--dry-run" in args:
            print(text, end="\n\n")
        else:
            telegram.send(os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"], text)


if __name__ == "__main__":
    main()
