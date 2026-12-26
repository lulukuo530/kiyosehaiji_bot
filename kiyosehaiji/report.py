"""訊息內容：單次跑步分析、週日總結與下週建議（條列式）。"""

import math
from dataclasses import dataclass, replace
from datetime import date, timedelta

from kiyosehaiji.runs import HARD_FROM_ZONE, TZ, Run, Totals, totals

PLAN_START = date(2026, 12, 7)  # 備戰第 1 週的週一；每 4 週一次降量週
TENK = date(2027, 4, 10)  # 10k 比賽
RACES = {  # 半馬之前的比賽日 → 距離（km）；比賽當那週的長跑，輕鬆跑完
    date(2027, 1, 3): 10.5,  # 新年 10.5k（限時 2:30），降量週
    TENK: 10,
}
HALF = date(2027, 5, 22)  # 半馬：星光馬拉松 21k（週六晚上）
GOAL = "完整、舒服、輕鬆地跑完半馬，並且越跑越快"
LONG_RUN_GOAL = 21  # km；賽前 3 週（5 月初）跑到一次 21 km，確認自己跑得完
LONG_RUN_MIN = 8  # km；長跑從 8 km 開始，每週加 1 km；達此距離的跑步提醒跑走
CUTBACK = 0.7  # 降量週長跑退回近 4 週最長的七成
OVER_PLAN = 1.15  # 實際週量超過目標這個倍數（且多 2 km 以上）才警告
SPEED_FROM_WEEK = 9  # 前 8 週不練速度，第 9 週起每週 1 次加速跑
RUNS_TARGET = 3  # 每週至少幾次
HARD_SHARE_GOAL = 0.20  # Zone 4 以上時間占比（輕鬆跑心率 135 落在 Zone 3，不算）
EASY_HR_TARGET = 135  # 輕鬆跑平均心率上限（計畫目標；Zone 2 為 111–129）
CADENCE_GOAL = 155  # 步頻低於此值提醒往 155–160 練
STRIDE_DROP = 0.15  # 步頻上升但步幅縮超過此比例時提醒
LOAD_MAX = 1.3  # 本週負荷 / 前 4 週平均
SHOE_LIMIT = 700  # km；達 80% 才提醒
SHOE_ALERT = 0.8
STAMP_KM = 21.7  # IRODORI 錶面：一週跑滿 21.7 km 蓋一縣（手錶存檔的跑步才算，走路不算）
STAMP_START = date(2027, 1, 1)  # 錶面集印從 2027 年開始
STAMP_PLAN = 22  # 特別週、降量週的跑量下限（比 21.7 多一點緩衝）
STAMP_FLOOR_FROM = 24  # 上週跑到這麼多，降量週／賽前減量週仍維持 STAMP_PLAN，不漏縣印
STAMP_GAP = 3  # 目標只差這麼多（約 15%）就到 STAMP_PLAN 時，直接補到 STAMP_PLAN
SPECIAL_WEEKS = {  # 週一 → 季節特別印；跑滿可蓋特別印並補回最早漏掉的一縣
    date(2027, 3, 29): "櫻",
    date(2027, 6, 28): "富士",
    date(2027, 9, 13): "月見",
    date(2027, 11, 8): "紅葉",
    date(2027, 12, 20): "聖夜",
}
LABELS = {
    "RECOVERY": "恢復",
    "AEROBIC_BASE": "有氧基礎",
    "TEMPO": "節奏跑",
    "LACTATE_THRESHOLD": "乳酸閾值",
    "VO2MAX": "最大攝氧量",
    "ANAEROBIC_CAPACITY": "無氧能力",
    "SPEED": "速度",
}


def _pace(sec_per_km: float | None) -> str:
    if sec_per_km is None:
        return "—"
    m, s = divmod(round(sec_per_km), 60)
    return f"{m}:{s:02d}/km"


def _duration(seconds: float) -> str:
    h, rem = divmod(round(seconds), 3600)
    return f"{h}:{rem // 60:02d}:{rem % 60:02d}"


def _form(cadence, stride_m, vratio) -> str | None:
    if not cadence:
        return None
    stride = f"｜步幅 {stride_m:.2f} m" if stride_m else ""
    vr = f"｜垂直比 {vratio:.1f}%" if vratio else ""
    return f"跑姿：步頻 {cadence:.0f}{stride}{vr}"


def _vs(name, before, now, fmt, unit=""):
    return f"{name} {before:{fmt}} → {now:{fmt}}{unit}" if before and now else None


def _compare(run: Run, prev: Run) -> list[str]:
    """這次跟上一次同類跑步比；缺資料的欄位略過。"""
    pace = lambda r: r.seconds / r.meters * 1000
    cad = _vs("步頻", prev.cadence, run.cadence, ".0f")
    if cad and run.cadence != prev.cadence:
        cad += f"（{run.cadence - prev.cadence:+.0f}）"
    rows = [
        [cad, _vs("步幅", prev.stride_m, run.stride_m, ".2f", " m")],
        [
            f"配速 {_pace(pace(prev))} → {_pace(pace(run))}",
            _vs("心率", prev.heartrate, run.heartrate, ".0f"),
        ],
        [_vs("觸地", prev.gct_ms, run.gct_ms, ".0f", " ms")],
    ]
    kind = "上次輕鬆跑" if run.is_easy else "上次"
    lines = ["• " + "｜".join(x for x in row if x) for row in rows if any(row)]
    local = prev.start.astimezone(TZ)
    return [f"📈 跟{kind}（{local:%m/%d}）比"] + lines


def _week(runs: list[Run], start: date) -> Totals:
    end = start + timedelta(days=7)
    return totals([r for r in runs if start <= r.start.astimezone(TZ).date() < end])


def _week_form(cur: Totals, prev: Totals) -> list[str]:
    items = (
        ("步頻", cur.cadence, prev.cadence, ".0f", ""),
        ("步幅", cur.stride_m, prev.stride_m, ".2f", " m"),
        ("垂直比", cur.vratio, prev.vratio, ".1f", "%"),
        ("觸地", cur.gct_ms, prev.gct_ms, ".0f", " ms"),
    )
    return [f"{n} {v:{f}}{u}" + (f"（前週 {b:{f}}）" if b else "") for n, v, b, f, u in items if v]


def _plan_week(d: date) -> int:
    """d 所在的計畫週數（PLAN_START 那週為第 1 週）。"""
    return (d - PLAN_START).days // 7 + 1


def _weeks_to_half(monday: date) -> int:
    """從 monday 那週算起，離半馬還有幾週（0 = 比賽週）。"""
    return (HALF - monday).days // 7


def _secs(sec: float) -> str:
    m, s = divmod(round(sec), 60)
    return f"{m} 分 {s} 秒" if m else f"{s} 秒"


def _easy_pace_line(cur: Totals, prev: Totals) -> str:
    """輕鬆跑配速跟前週比：同樣（或更低）心率下變快才算進步。"""
    head = f"輕鬆跑配速 {_pace(cur.easy_pace)}"
    if not prev.easy_pace:
        return head + "：之後跟這週比，同樣心率下變快 = 越跑越快"
    head += f"（前週 {_pace(prev.easy_pace)}）"
    diff = cur.easy_pace - prev.easy_pace
    hr_up = (cur.easy_heartrate or 0) > (prev.easy_heartrate or 0) + 2
    if diff <= -5:
        if hr_up:
            return head + f"：快了 {_secs(-diff)}，但心率也較高，還不算進步"
        return head + f"：快了 {_secs(-diff)}，心率沒有變高，越跑越快 ✅"
    if diff >= 5:
        return head + f"：慢了 {_secs(diff)}；天氣熱、坡多或刻意放慢都正常，看長期趨勢"
    return head + "：持平"


def _countdown(today: date) -> str | None:
    parts = []
    if (days := (TENK - today).days) >= 0:
        parts.append(f"10k（{TENK:%m/%d}）剩 {days} 天")
    if (days := (HALF - today).days) >= 0:
        parts.append(f"半馬目標（{HALF:%m/%d}）剩 {days // 7} 週")
    return "📅 " + "｜".join(parts) if parts else None


@dataclass(frozen=True)
class Week:
    cur: Totals
    prev: Totals
    base_km: float  # 前 4 週平均
    base_load: float | None
    longest: float  # 近 4 週（含本週）最長一跑
    recent_long: float  # 近 2 週（含本週）最長一跑：長跑從這裡接著加，降量週只有 1 週，跳得過

    @property
    def load_ratio(self) -> float | None:
        if self.cur.load is None or not self.base_load:
            return None
        return self.cur.load / self.base_load


def _stats(runs: list[Run], week_start: date) -> Week:
    back = lambda i: _week(runs, week_start - timedelta(days=7 * i))
    base = [back(i) for i in range(1, 5)]
    loads = [w.load for w in base if w.load is not None]
    return Week(
        cur=back(0),
        prev=back(1),
        base_km=sum(w.km for w in base) / 4,
        base_load=sum(loads) / len(loads) if loads else None,
        longest=max(back(i).longest_km for i in range(4)),
        recent_long=max(back(i).longest_km for i in range(2)),
    )


@dataclass(frozen=True)
class Plan:
    km: float | None  # 目標跑量；沒有歷史可參考時為 None
    long_run: float | None
    note: str
    cutback: bool
    weekday: float | None = None  # 平日輕鬆跑每次距離；km = 2 × weekday + long_run


def weekday_km(long_run: float) -> int:
    """平日輕鬆跑每次距離，隨長跑加長：長跑 <12 km 跑 4 km、<15 km 跑 5 km，之後 6 km。"""
    return 4 if long_run < 12 else 5 if long_run < 15 else 6


def _race_in(monday: date) -> tuple[date, float] | None:
    """monday 那週有比賽就回傳 (日期, 距離)。"""
    return next(
        ((d, km) for d, km in RACES.items() if monday <= d < monday + timedelta(days=7)), None
    )


def _special(monday: date) -> str | None:
    name = SPECIAL_WEEKS.get(monday)
    return name and f"「{name}」特別週（{monday:%m/%d}–{monday + timedelta(days=6):%m/%d}）"


def plan(w: Week, week_start: date) -> Plan:
    """week_start 是 w 那週的週一；回傳「下一週」的目標。

    特別週、上週已跑到 STAMP_FLOOR_FROM 的降量／減量週、或只差 STAMP_GAP 的週，
    平日加長讓週量至少 STAMP_PLAN，錶面縣印不漏蓋；長跑距離不變。
    """
    p = _base_plan(w, week_start)
    nxt = week_start + timedelta(days=7)
    special = nxt in SPECIAL_WEEKS
    if not (p.km and p.long_run and p.weekday) or p.km >= STAMP_PLAN:
        return p
    close = STAMP_PLAN - p.km <= STAMP_GAP and not _race_in(week_start)  # 剛比完賽不補
    if not special and w.cur.km < STAMP_FLOOR_FROM and not close:
        return p
    weekday = p.weekday + math.ceil(STAMP_PLAN - p.km) / 2  # 補到剛好，平日可到 0.5 km
    why = f"「{SPECIAL_WEEKS[nxt]}」特別週" if special else "錶面縣印"
    note = f"{p.note}；平日加到 {weekday:g} km，{why}要跑滿 {STAMP_KM} km"
    return replace(p, km=2 * weekday + p.long_run, weekday=weekday, note=note)


def _base_plan(w: Week, week_start: date) -> Plan:
    """week_start 是 w 那週的週一；回傳「下一週」的訓練目標（不含錶面縣印的調整）。

    長跑 = 近 2 週最長 + 1 km（至少 LONG_RUN_MIN、最多 LONG_RUN_GOAL），降量週之後
    從降量前的距離接著加；平日 2 次依長跑距離決定；週量 = 2 × 平日 + 長跑。
    """
    nxt = week_start + timedelta(days=7)
    next_no = _plan_week(nxt)
    cutback = next_no > 0 and next_no % 4 == 0
    if not w.cur.count and not w.longest:
        return Plan(w.base_km or None, None, "上週沒跑，先回到前 4 週平均", cutback)
    left = _weeks_to_half(nxt)
    if left == 0:  # 比賽週：平日 2 次很輕鬆的短跑，週六晚上比賽
        return Plan(2 * 3 + 21, 21, "比賽週，週六晚上就是半馬", cutback, 3)
    if left in (1, 2):  # 五月維持跑量，最後 1 週再減量
        ratio, weekday, note = (0.6, 4, "賽前減量") if left == 1 else (0.8, 5, "維持跑量")
        long_run = round(min(LONG_RUN_GOAL * ratio, w.recent_long))
        return Plan(2 * weekday + long_run, long_run, note, cutback, weekday)
    if race := _race_in(nxt):
        day, km = race
        weekday = 3 if cutback else weekday_km(w.recent_long)
        note = f"{day:%m/%d} {km:g}k 比賽週，比賽就是這週的長跑"
        return Plan(2 * weekday + km, km, note, cutback, weekday)
    if (race := _race_in(week_start)) and w.recent_long <= race[1] + 1:
        long_run = max(round(race[1]), LONG_RUN_MIN)  # 比賽是近期最長：下週長跑先不加
        weekday = weekday_km(long_run)
        note = "比賽後一週，長跑維持比賽距離"
        return Plan(2 * weekday + long_run, long_run, note, cutback, weekday)
    if cutback:
        long_run = round(w.recent_long * CUTBACK)
        weekday = 4 if long_run >= LONG_RUN_MIN else 3
        return Plan(2 * weekday + long_run, long_run, "降量週，長跑退回約七成", cutback, weekday)
    # 比賽後一週長跑已維持比賽距離，再下週從那週接著加，不再算上比賽
    after_race = _race_in(week_start - timedelta(days=7))
    ref = w.cur.longest_km if after_race and w.cur.longest_km else w.recent_long
    long_run = round(min(max(ref + 1, LONG_RUN_MIN), LONG_RUN_GOAL))
    weekday = weekday_km(long_run)
    note = f"長跑到 {LONG_RUN_GOAL} km" if long_run == LONG_RUN_GOAL else "長跑比近 2 週最長多 1 km"
    return Plan(2 * weekday + long_run, long_run, note, cutback, weekday)


def suggestions(w: Week, week_start: date) -> list[str]:
    """week_start 是剛結束那週的週一；回傳下週建議。"""
    cur = w.cur
    nxt = week_start + timedelta(days=7)
    stamp = [
        f"下週是{special}：跑滿 {STAMP_KM} km 蓋特別印，還能補回最早漏掉的一縣"
        for special in [_special(nxt)]
        if special
    ]
    if not cur.count:
        return [
            f"先恢復節奏：{RUNS_TARGET} 次輕鬆跑，每次 30–40 分鐘，心率 ≤{EASY_HR_TARGET}"
        ] + stamp
    p = plan(w, week_start)
    if p.long_run and p.weekday:
        out = [
            (
                f"跑量約 {p.km:g} km：平日 2 × {p.weekday:g} km 輕鬆跑"
                f" + 長跑 {p.long_run:g} km（{p.note}），間隔至少一天"
            ),
            f"長跑每 8–10 分鐘走 1 分鐘（最終長跑目標 {LONG_RUN_GOAL} km，每週加 1 km）",
        ]
    else:
        out = [f"跑量約 {p.km:.0f} km（{p.note}），{RUNS_TARGET} 次、間隔至少一天"]
    out += stamp
    if _weeks_to_half(nxt) == 3:
        out.append("這週的長跑是賽前最長的一次，之後開始減量")
    too_hard = cur.hard_share is not None and cur.hard_share > HARD_SHARE_GOAL
    if too_hard or (cur.easy_heartrate or 0) > EASY_HR_TARGET:
        out.append(f"輕鬆跑心率壓在 {EASY_HR_TARGET} 以下，超過就走；前 2 公里刻意最慢")
    if _plan_week(nxt) >= SPEED_FROM_WEEK and _weeks_to_half(nxt) > 1:
        out.append("挑 1 次輕鬆跑，尾段做 4–6 次 20 秒加速跑，中間慢走或慢跑休息")
    out.append("重訓維持 1–2 次")
    if cur.cadence and cur.cadence < CADENCE_GOAL:
        out.append(f"步頻 {cur.cadence:.0f}，往 {CADENCE_GOAL}–160 練：小步快落，可跟 160 BPM 音樂")
    if w.load_ratio and w.load_ratio > LOAD_MAX:
        out.append("訓練負荷偏高，多休 1 天或降低強度")
    return out


def progress(runs: list[Run], monday: date) -> tuple[Totals, Plan]:
    """本週到目前為止的累計，以及本週目標（依上週結果算）。runs 需涵蓋本週前 5 週。"""
    last = monday - timedelta(days=7)
    return _week(runs, monday), plan(_stats(runs, last), last)


def _progress_lines(done: Totals, p: Plan) -> list[str]:
    target = f" / {p.km:.0f}" if p.km else ""
    head = f"• 本週進度：{done.km:.1f}{target} km｜{done.count} / {RUNS_TARGET} 次"
    left_km = max(p.km - done.km, 0) if p.km else 0
    left_runs = max(RUNS_TARGET - done.count, 0)
    if not left_km and not left_runs:
        return [head, "• 本週目標已達成 ✅"]
    parts = ([f"{left_km:.1f} km"] if left_km else []) + ([f"{left_runs} 次"] if left_runs else [])
    each = f"（平均每次約 {left_km / left_runs:.1f} km）" if left_km and left_runs else ""
    return [head, f"• 還差：{'、'.join(parts)}{each}"]


def weekly(runs: list[Run], week_start: date, today: date, shoes: list[tuple[str, float]]) -> str:
    """週日晚上的總結：week_start 是本週一，runs 需涵蓋它之前 5 週（本週目標要用上週算）。"""
    w, cur = _stats(runs, week_start), _stats(runs, week_start).cur
    lines = [f"📊 本週總結（{week_start:%m/%d}–{week_start + timedelta(days=6):%m/%d}）"]
    if not cur.count:
        lines.append("• 本週沒有跑步紀錄")
    else:
        hr = f"{cur.heartrate:.0f}" if cur.heartrate else "—"
        growth = f"，{(cur.km - w.prev.km) / w.prev.km:+.0%}" if w.prev.km else ""
        target = plan(
            _stats(runs, week_start - timedelta(days=7)), week_start - timedelta(days=7)
        ).km
        goal = ""
        if target:
            over = cur.km > target * OVER_PLAN and cur.km - target > 2
            goal = f"本週目標 {target:.0f}{'，超過太多 ⚠️' if over else ''}｜"
        lines += [
            f"• 共 {cur.count} 次｜{cur.km:.1f} km｜{_duration(cur.seconds)}",
            f"• 平均配速 {_pace(cur.pace)}{f'（前週 {_pace(w.prev.pace)}）' if w.prev.pace else ''}｜平均心率 {hr}",
            f"• 週跑量：{cur.km:.1f} km（{goal}前週 {w.prev.km:.1f}{growth}｜前 4 週平均 {w.base_km:.1f}）",
            f"• 最長一跑：{w.longest:.1f} km（近 4 週，目標 {LONG_RUN_GOAL} km）",
        ]
        if cur.hard_share is not None:
            warn = " ⚠️" if cur.hard_share > HARD_SHARE_GOAL else ""
            lines.append(
                f"• Zone {HARD_FROM_ZONE} 以上：{cur.hard_share:.0%}（目標 ≤{HARD_SHARE_GOAL:.0%}）{warn}"
            )
        if cur.easy_heartrate:
            before = f"，前週 {w.prev.easy_heartrate:.0f}" if w.prev.easy_heartrate else ""
            ok = " ✅" if cur.easy_heartrate <= EASY_HR_TARGET else ""
            lines.append(
                f"• 輕鬆跑 {cur.easy_count} 次：平均心率 {cur.easy_heartrate:.0f}"
                f"（目標 ≤{EASY_HR_TARGET}{before}）{ok}"
            )
            if cur.easy_pace:
                lines.append("• " + _easy_pace_line(cur, w.prev))
        if cur.load is not None:
            ratio = f"，前 4 週平均的 {w.load_ratio:.1f} 倍" if w.load_ratio else ""
            warn = " ⚠️" if w.load_ratio and w.load_ratio > LOAD_MAX else ""
            lines.append(f"• 訓練負荷：{cur.load:.0f}{ratio}{warn}")
        if cur.cadence:
            lines.append("• 跑姿：" + "｜".join(_week_form(cur, w.prev)))
    if week_start + timedelta(days=6) >= STAMP_START:
        lines.append("• " + _stamp_line(cur.km, week_start))
    lines += ["", f"🎯 下週建議（目標：{GOAL}）"] + [f"• {s}" for s in suggestions(w, week_start)]
    lines += [
        f"👟 {name} 已 {km:.0f} km（上限 {SHOE_LIMIT} km）"
        for name, km in shoes
        if km >= SHOE_LIMIT * SHOE_ALERT
    ]
    if countdown := _countdown(today):
        lines += ["", countdown]
    return "\n".join(lines)


def _stamp_line(km: float, monday: date) -> str:
    special = _special(monday)
    head = f"{special}：" if special else "錶面縣印："
    if km >= STAMP_KM:
        return head + f"{km:.1f} / {STAMP_KM} km，{'特別印' if special else '本週縣印'}到手 ✅"
    if special:
        return head + f"{km:.1f} / {STAMP_KM} km，沒跑滿，這枚特別印錯過了"
    return head + f"{km:.1f} / {STAMP_KM} km，本週是「未」，之後跑滿特別週可以補回"


def run_report(run: Run, week_to_date: Totals, p: Plan, prev: Run | None = None) -> str:
    """單次跑步分析；week_to_date 含這次，p 是本週目標。"""
    local = run.start.astimezone(TZ)
    label = LABELS.get(run.label, run.label) if run.label else None
    hr = f"平均 {run.heartrate:.0f}" if run.heartrate else "—"
    if run.max_hr:
        hr += f"｜最高 {run.max_hr:.0f}"
    lines = [
        f"🏃 剛完成：{local:%m/%d %H:%M} 跑步",
        (
            f"• 距離與時間：{run.meters / 1000:.1f} km｜{_duration(run.seconds)}"
            f"（{_pace(run.seconds / run.meters * 1000)}）"
        ),
        f"• 心率：{hr}",
    ]
    if run.hard_seconds is not None:
        share = run.hard_seconds / run.seconds
        warn = " ⚠️" if share > HARD_SHARE_GOAL else ""
        lines.append(
            f"• Zone {HARD_FROM_ZONE} 以上：{share:.0%}（目標 ≤{HARD_SHARE_GOAL:.0%}）{warn}"
        )
    if run.te is not None:
        load = f"｜負荷 {run.load:.0f}" if run.load is not None else ""
        lines.append(f"• 訓練效果：有氧 {run.te:.1f}（{label}）{load}")
    if form := _form(run.cadence, run.stride_m, run.vratio):
        lines.append("• " + form)
    extra = [
        f"{name} {value:{fmt}}{unit}"
        for name, value, fmt, unit in (
            ("觸地", run.gct_ms, ".0f", " ms"),
            ("垂直振幅", run.vosc_cm, ".1f", " cm"),
            ("功率", run.power, ".0f", " W"),
            ("VO2max", run.vo2max, ".0f", ""),
        )
        if value
    ]
    if extra:
        lines.append("• " + "｜".join(extra))
    lines += _progress_lines(week_to_date, p)
    monday = local.date() - timedelta(days=local.weekday())
    if special := _special(monday):
        left = STAMP_KM - week_to_date.km
        status = "跑滿了，特別印到手 ✅" if left <= 0 else f"還差 {left:.1f} km 就能蓋特別印"
        lines.append(f"• 🎌 {special}：{week_to_date.km:.1f} / {STAMP_KM} km，{status}")
    if prev:
        lines += _compare(run, prev)

    tips = []
    week_no = _plan_week(local.date())
    if run.is_easy and run.heartrate:
        if run.heartrate > EASY_HR_TARGET:
            tips.append(
                f"平均心率 {run.heartrate:.0f} 高於輕鬆跑目標 {EASY_HR_TARGET}："
                "超過就走，前 2 公里刻意最慢"
            )
        else:
            tips.append(f"心率控制在輕鬆跑目標 {EASY_HR_TARGET} 以內 ✅")
    elif label and week_no < SPEED_FROM_WEEK:
        tips.append(
            f"這次屬於「{label}」：前 8 週不練速度，平日跑都維持輕鬆，下一次安排輕鬆跑或休息"
        )
    elif label:
        tips.append(f"這次屬於「{label}」，強度較高，下一次安排輕鬆跑或休息")
    if run.meters >= LONG_RUN_MIN * 1000:
        tips.append("長跑可以每 8–10 分鐘走 1 分鐘，舒服跑完比配速重要")
    if run.cadence and run.cadence < CADENCE_GOAL:
        tips.append(f"步頻 {run.cadence:.0f}，往 {CADENCE_GOAL}–160 練")
    if prev and run.cadence and prev.cadence and run.stride_m and prev.stride_m:
        shrink = 1 - run.stride_m / prev.stride_m
        if run.cadence > prev.cadence and shrink > STRIDE_DROP:
            tips.append(
                f"步頻 {run.cadence - prev.cadence:+.0f} 但步幅縮 {shrink:.0%}，維持步頻、步幅慢慢拉回"
            )
    if tips:
        lines += ["", "💡 重點"] + [f"• {t}" for t in tips]
    if (left := _weeks_to_half(local.date() - timedelta(days=local.weekday()))) >= 0:
        lines += ["", f"🎯 {GOAL}（半馬剩 {left} 週）"]
    return "\n".join(lines)
