from datetime import UTC, date, datetime, timedelta

import pytest
import requests

from kiyosehaiji.__main__ import fetch_with_retry, modes, reason
from kiyosehaiji.report import (
    HALF,
    PLAN_START,
    _stats,
    plan,
    progress,
    run_report,
    suggestions,
    weekly,
)
from kiyosehaiji.runs import Run, merge, previous, totals

T0 = datetime(2026, 11, 30, 0, 0, tzinfo=UTC)  # 週一 08:00 台北
LAST = date(2026, 11, 30)  # 本週一
TODAY = date(2026, 12, 6)  # 週日


def run(minutes=0, km=5, sec=1800, hr=150.0, **kw):
    return Run(T0 + timedelta(minutes=minutes), km * 1000, sec, hr, **kw)


def test_merge_drops_duplicate_keeps_garmin_only():
    garmin, strava = [run(0)], [run(2), run(600)]
    assert merge(garmin, strava) == [garmin[0], strava[1]]


def test_totals_weighted_hr_pace_and_hard_share():
    t = totals(
        [
            run(km=5, sec=1500, hr=140, hard_seconds=300, load=100),
            run(600, km=10, sec=3500, hr=160, hard_seconds=1500, load=50),
        ]
    )
    assert (t.count, t.km, t.seconds, t.load, t.longest_km) == (2, 15, 5000, 150, 10)
    assert round(t.heartrate) == 154 and round(t.pace) == 333
    assert t.hard_share == 1800 / 5000


def test_build_empty_week_still_shows_countdown():
    text = weekly([], LAST, TODAY, [])
    assert "沒有跑步紀錄" in text and "10k（04/10）剩 125 天" in text


def test_build_flags_growth_hard_share_and_load():
    prev = run(-7 * 24 * 60, km=5)
    last = run(km=10, sec=3000, hard_seconds=2000, load=300)
    older = [run(-i * 7 * 24 * 60, km=5, load=100) for i in range(2, 5)]
    text = weekly([prev, last, *older], LAST, TODAY, [])
    assert "本週目標 16｜前週 5.0，+100%｜" in text and "Zone 4 以上：67%（目標 ≤20%） ⚠️" in text
    assert "訓練負荷：300，前 4 週平均的 3.0 倍 ⚠️" in text


def test_shoes_only_shown_at_80_percent():
    runs = [run(km=5)]
    assert "👟" not in weekly(runs, LAST, TODAY, [("A", 559)])
    assert "👟 A 已 560 km" in weekly(runs, LAST, TODAY, [("A", 560)])


def test_easy_heartrate_only_counts_easy_runs():
    t = totals(
        [run(hr=130, label="AEROBIC_BASE"), run(600, hr=160, label="TEMPO"), run(900, hr=140)]
    )
    assert (t.easy_count, t.easy_heartrate) == (1, 130)
    text = weekly([run(hr=130, label="AEROBIC_BASE")], LAST, TODAY, [])
    assert "輕鬆跑 1 次：平均心率 130（目標 ≤135） ✅" in text


def test_run_report_flags_easy_run_above_hr_target_and_low_cadence():
    r = run(hr=147, label="AEROBIC_BASE", hard_seconds=1000, sec=1800, cadence=146, te=3.6)
    text = run_report(r, *progress([r], LAST))
    assert (
        "Zone 4 以上：56%" in text and "高於輕鬆跑目標 135" in text and "步頻 146，往 155" in text
    )
    assert "有氧 3.6（有氧基礎）" in text
    assert "觸地" not in text  # 沒資料就不顯示


def test_run_report_shows_gct_oscillation_power_vo2max():
    r = run(cadence=152, gct_ms=288.2, vosc_cm=8.97, power=172.0, vo2max=45.0)
    text = run_report(r, *progress([r], LAST))
    assert "• 觸地 288 ms｜垂直振幅 9.0 cm｜功率 172 W｜VO2max 45" in text


def test_suggestions_cutback_week_every_fourth_plan_week():
    ws = PLAN_START + timedelta(weeks=6)  # 第 7 週結束 -> 下週是第 8 週，降量（第 4 週是比賽週）
    r = Run(datetime.combine(ws, datetime.min.time(), tzinfo=UTC), 10000, 3000, 140.0)
    assert any("降量週" in s for s in suggestions(_stats([r], ws), ws))


def test_progress_shows_remaining_km_and_runs_against_this_week_plan():
    last_week, today_run = run(-7 * 24 * 60, km=20), run(km=3)
    text = run_report(today_run, *progress([last_week, today_run], LAST))
    assert "本週進度：3.0 / 33 km｜1 / 3 次" in text  # 長跑 21 + 平日 2 × 6
    assert "還差：30.0 km、2 次（平均每次約 15.0 km）" in text
    done = [run(i * 60, km=11) for i in range(3)]
    assert "本週目標已達成 ✅" in run_report(done[0], *progress([last_week, *done], LAST))


def _week_runs(monday, *kms):
    start = datetime.combine(monday, datetime.min.time(), tzinfo=UTC)
    return [Run(start + timedelta(days=2 * i), km * 1000, 3600, 135.0) for i, km in enumerate(kms)]


def test_plan_long_run_plus_one_and_weekday_grows_with_it():
    ws = PLAN_START
    for kms, expected in [
        ((6,), (16, 8, 4)),
        ((4, 4, 11), (22, 12, 5)),
        ((6, 6, 17.6), (31, 19, 6)),
    ]:
        p = plan(_stats(_week_runs(ws, *kms), ws), ws)
        assert (p.km, p.long_run, p.weekday) == expected


def test_after_cutback_long_run_resumes_from_before_cutback():
    w3 = PLAN_START + timedelta(weeks=6)  # 第 7 週：長跑 9
    w4 = w3 + timedelta(weeks=1)  # 第 8 週降量：長跑 6
    runs = _week_runs(w3, 4, 4, 9) + _week_runs(w4, 3, 3, 6)
    cut = plan(_stats(runs[:3], w3), w3)
    assert cut.cutback and (cut.long_run, cut.weekday) == (6, 3)
    after = plan(_stats(runs, w4), w4)
    assert (after.km, after.long_run, after.weekday) == (18, 10, 4)


def test_season_reaches_21_km_in_early_may():
    """完全照建議跑：3 月中長跑到 18 km、5 月初到 21 km，五月維持再減量，不能卡在原地。"""
    runs, ws, longs = _week_runs(PLAN_START, 4.5, 4), PLAN_START, {}
    while ws < HALF - timedelta(days=HALF.weekday()):
        p = plan(_stats(runs, ws), ws)
        ws += timedelta(weeks=1)
        runs += _week_runs(ws, p.weekday, p.weekday, p.long_run)
        longs[ws] = p.long_run
    assert max(v for d, v in longs.items() if d <= date(2027, 3, 15)) == 18
    assert longs[date(2027, 4, 5)] == 10  # 10k 比賽週，比賽當長跑
    assert longs[date(2027, 4, 26)] == 21  # 賽前 3 週（5/1–5/2）跑一次 21 km
    assert [longs[date(2027, 5, d)] for d in (3, 10, 17)] == [17, 13, 21]  # 維持、減量、比賽


def test_weekly_flags_running_far_over_plan():
    prev = run(-7 * 24 * 60, km=5)
    cur = [run(i * 60, km=9) for i in range(3)]  # 27 km，目標 16
    assert "本週目標 16，超過太多 ⚠️" in weekly([prev, *cur], LAST, TODAY, [])


def test_suggestions_follow_half_marathon_plan():
    ws = PLAN_START
    r = Run(
        datetime.combine(ws, datetime.min.time(), tzinfo=UTC), 6000, 2400, 140.0, hard_seconds=2000
    )
    out = " ".join(suggestions(_stats([r], ws), ws))
    assert (
        "跑量約 16 km：平日 2 × 4 km 輕鬆跑 + 長跑 8 km" in out and "每 8–10 分鐘走 1 分鐘" in out
    )
    assert "超過就走" in out and "重訓維持 1–2 次" in out and "加速跑" not in out
    later = PLAN_START + timedelta(weeks=8)  # 下週是第 10 週
    r2 = Run(datetime.combine(later, datetime.min.time(), tzinfo=UTC), 6000, 2400, 140.0)
    assert any("加速跑" in s for s in suggestions(_stats([r2], later), later))


def test_may_maintain_then_taper_then_race_week():
    race_monday = HALF - timedelta(days=HALF.weekday())
    expected = {2: (27, 17, "維持跑量"), 1: (22, 13, "賽前減量"), 0: (27, 21, "比賽週")}
    for left, (km, long_run, note) in expected.items():
        ws = race_monday - timedelta(weeks=left + 1)  # 下週離半馬 left 週
        p = plan(_stats(_week_runs(ws - timedelta(weeks=1), 21) + _week_runs(ws, 6, 6), ws), ws)
        assert (p.km, p.long_run) == (km, long_run) and note in p.note


def test_run_report_goal_long_run_and_no_speed_early():
    tempo = Run(datetime(2026, 12, 9, tzinfo=UTC), 9000, 3600, 150.0, label="TEMPO")
    text = run_report(tempo, *progress([tempo], date(2026, 12, 7)))
    assert "前 8 週不練速度" in text and "每 8–10 分鐘走 1 分鐘" in text
    assert "🎯 完整、舒服、輕鬆地跑完半馬，並且越跑越快（半馬剩 23 週）" in text


def test_weekly_shows_easy_pace_vs_last_week():
    prev = run(minutes=-60 * 24 * 3, km=4, sec=2400, hr=135, label="AEROBIC_BASE")
    cur = run(minutes=60, km=4, sec=2200, hr=135, label="AEROBIC_BASE")
    text = weekly([prev, cur], LAST, TODAY, [])
    assert "輕鬆跑配速 9:10/km（前週 10:00/km）：快了 50 秒，心率沒有變高，越跑越快 ✅" in text
    slower = weekly(
        [cur, run(minutes=60 * 24 * 7 + 60, km=4, sec=2400, hr=135, label="AEROBIC_BASE")],
        LAST + timedelta(days=7),
        TODAY + timedelta(days=7),
        [],
    )
    assert "慢了 50 秒；天氣熱" in slower


def test_auto_adds_weekly_only_on_sunday_night():
    sun_night, sun_morning, wed_night = (
        datetime(2026, 12, 6, 21, 56, tzinfo=UTC),
        datetime(2026, 12, 6, 9, 56, tzinfo=UTC),
        datetime(2026, 12, 2, 21, 56, tzinfo=UTC),
    )
    assert modes(["auto"], sun_night) == (True, True)
    assert modes(["auto"], sun_morning) == (True, False)
    assert modes(["auto"], wed_night) == (True, False)
    assert modes(["run"], sun_night) == (True, False)
    assert modes([], sun_night) == (False, True)


def test_run_report_compares_with_previous_same_kind_run():
    before = run(minutes=0, label="AEROBIC_BASE", cadence=143, stride_m=0.94, gct_ms=288, hr=148)
    now = run(
        minutes=60 * 24 * 6,
        sec=2000,
        label="AEROBIC_BASE",
        cadence=159,
        stride_m=0.69,
        gct_ms=297,
        hr=139,
    )
    hard = run(minutes=60 * 24 * 3, label="TEMPO")
    assert previous([before, hard, now], now) is before
    text = run_report(now, *progress([before, now], LAST), before)
    assert "步頻 143 → 159（+16）｜步幅 0.94 → 0.69 m" in text
    assert "心率 148 → 139" in text and "觸地 288 → 297 ms" in text
    assert "步幅縮 27%" in text
    assert "跟上次" not in run_report(before, *progress([before], LAST))


def test_weekly_compares_form_with_previous_week():
    prev = run(minutes=-60 * 24 * 3, sec=1800, cadence=143, stride_m=0.94, gct_ms=288)
    cur = run(minutes=60, sec=1800, cadence=159, stride_m=0.69, gct_ms=297)
    text = weekly([prev, cur], LAST, TODAY, [])
    assert "步頻 159（前週 143）" in text and "觸地 297 ms（前週 288）" in text
    assert "平均配速 6:00/km（前週 6:00/km）" in text


def _http_error(code, url=""):
    resp = requests.Response()
    resp.status_code, resp.url = code, url
    return requests.HTTPError(response=resp)


def test_reason_is_short_and_readable():
    assert reason(_http_error(429)) == "429 請求過多"
    assert reason(_http_error(503)) == "503 伺服器錯誤"
    assert reason(_http_error(400)) == "400"
    assert reason(_http_error(504, "https://x/personal-api-key/token")) == "504 伺服器錯誤，登入時"
    assert reason(requests.Timeout()) == "逾時"
    assert reason(requests.ConnectionError()) == "連線失敗"
    assert reason(KeyError("GARMIN_API_KEY")) == "缺少 GARMIN_API_KEY"


def test_fetch_retries_then_succeeds_or_raises():
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise _http_error(503)
        return "ok"

    assert fetch_with_retry("Garmin", flaky, waits=(0, 0, 0)) == "ok" and len(calls) == 3

    def broken():
        raise _http_error(429)

    with pytest.raises(requests.HTTPError):
        fetch_with_retry("Garmin", broken, waits=(0, 0))


def test_plan_parts_add_up_to_weekly_km():
    for longest, cur_km in [(9.2, 8.5), (12, 20), (16, 27), (17, 40), (6, 14)]:
        ws = PLAN_START
        runs = [
            Run(datetime.combine(ws, datetime.min.time(), tzinfo=UTC), longest * 1000, 3600, 135.0),
            Run(
                datetime.combine(ws, datetime.min.time(), tzinfo=UTC) + timedelta(days=2),
                (cur_km - longest) * 1000,
                3600,
                135.0,
            ),
        ]
        p = plan(_stats(runs, ws), ws)
        assert p.km == 2 * p.weekday + p.long_run
        assert 4 <= p.weekday <= 6 and 8 <= p.long_run <= 21


def test_long_run_ignores_old_long_runs():
    """一個月前跑過 9.2 km、最近都只跑 3–6 km：這週長跑從 8 km 起，不是 10 km。"""
    old = _week_runs(PLAN_START - timedelta(weeks=2), 9.2)
    recent = _week_runs(PLAN_START - timedelta(weeks=1), 3.8, 6.4) + _week_runs(
        PLAN_START, 4.5, 3.9
    )
    p = plan(_stats(old + recent, PLAN_START), PLAN_START)
    assert (p.km, p.long_run, p.weekday) == (16, 8, 4)


def test_special_week_plan_reaches_stamp_distance():
    ws = date(2027, 6, 21)  # 下週是「富士」特別週
    p = plan(_stats(_week_runs(ws, 4, 4, 8), ws), ws)
    assert p.km >= 21.7 and p.long_run == 9 and "「富士」特別週" in p.note
    out = " ".join(suggestions(_stats(_week_runs(ws, 4, 4, 8), ws), ws))
    assert "下週是「富士」特別週（06/28–07/04）：跑滿 21.7 km 蓋特別印" in out


def test_cutback_keeps_stamp_distance_once_volume_is_high():
    ws = PLAN_START + timedelta(weeks=10)  # 下週是第 12 週降量週
    runs = _week_runs(ws - timedelta(weeks=1), 6, 6, 13) + _week_runs(ws, 6, 6, 14)
    p = plan(_stats(runs, ws), ws)
    assert p.cutback and p.long_run == 10 and p.km >= 21.7
    low = _week_runs(ws - timedelta(weeks=1), 4, 4, 8) + _week_runs(ws, 4, 4, 9)
    assert plan(_stats(low, ws), ws).km < 21.7  # 跑量還低時不硬拉


def test_stamp_lines_in_reports():
    ws = date(2027, 3, 29)  # 「櫻」特別週
    runs = _week_runs(ws, 6, 6)
    p = plan(_stats(runs, ws - timedelta(days=7)), ws - timedelta(days=7))
    text = run_report(runs[1], totals(runs), p)
    assert "🎌 「櫻」特別週（03/29–04/04）：12.0 / 21.7 km，還差 9.7 km" in text
    week = weekly(runs + _week_runs(ws, 0, 0, 0, 10), ws, ws + timedelta(days=6), [])
    assert "「櫻」特別週（03/29–04/04）：22.0 / 21.7 km，特別印到手 ✅" in week
    normal = weekly(_week_runs(date(2027, 1, 4), 5, 5), date(2027, 1, 4), date(2027, 1, 10), [])
    assert "錶面縣印：10.0 / 21.7 km，本週是「未」" in normal
    assert "錶面縣印" not in weekly([run(km=5)], LAST, TODAY, [])


def test_new_year_race_is_long_run_then_long_run_holds():
    ws = date(2026, 12, 21)  # 下週是 1/3 10.5k 的降量週
    runs = _week_runs(ws - timedelta(weeks=1), 3, 4, 7) + _week_runs(ws, 5, 3, 8)
    p = plan(_stats(runs, ws), ws)
    assert (p.km, p.long_run, p.weekday) == (16.5, 10.5, 3) and "10.5k 比賽週" in p.note
    out = " ".join(suggestions(_stats(runs, ws), ws))
    assert "跑量約 16.5 km：平日 2 × 3 km 輕鬆跑 + 長跑 10.5 km" in out
    race_week = date(2026, 12, 28)
    runs += _week_runs(race_week, 3, 3, 0) + _week_runs(race_week + timedelta(days=6), 10.5)
    after = plan(_stats(runs, race_week), race_week)  # 比賽後一週：不補到 22、長跑不加
    assert (after.km, after.long_run) == (18, 10) and "比賽後一週" in after.note
    nxt = race_week + timedelta(weeks=1)
    runs += _week_runs(nxt, 4, 4, 10)
    assert plan(_stats(runs, nxt), nxt).long_run == 11  # 從比賽後那週接著加，不重算比賽
