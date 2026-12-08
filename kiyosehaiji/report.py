"""訊息內容：單次跑步分析、週日總結與下週建議（條列式）。"""

from dataclasses import dataclass
from datetime import date, timedelta

from kiyosehaiji.runs import TZ, Run, Totals, totals

PLAN_START = date(2026, 12, 7)  # 備戰第 1 週的週一；每 4 週一次降量週
TENK = date(2027, 4, 10)  # 10k 比賽
HALF = date(2027, 5, 9)  # 半馬目標
LONG_RUN_GOAL = 18  # km
RUNS_TARGET = 3  # 每週至少幾次
HARD_SHARE_GOAL = 0.25  # Zone 3 以上時間占比
EASY_HR_TARGET = 135  # 輕鬆跑平均心率目標（前期；Zone 2 上限約 127）
CADENCE_GOAL = 155  # 步頻低於此值提醒往 155–160 練
STRIDE_DROP = 0.15  # 步頻上升但步幅縮超過此比例時提醒
GROWTH_MAX = 0.10  # 週增幅警戒；不到 GROWTH_MIN_KM 的小量不警告
GROWTH_MIN_KM = 2
LOAD_MAX = 1.3  # 本週負荷 / 前 4 週平均
SHOE_LIMIT = 700  # km；達 80% 才提醒
SHOE_ALERT = 0.8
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

    @property
    def growth_over(self) -> bool:
        diff = self.cur.km - self.prev.km
        return bool(self.prev.km) and diff / self.prev.km > GROWTH_MAX and diff > GROWTH_MIN_KM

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
    )


@dataclass(frozen=True)
class Plan:
    km: float | None  # 目標跑量；沒有歷史可參考時為 None
    long_run: float | None
    note: str
    cutback: bool


def plan(w: Week, week_start: date) -> Plan:
    """week_start 是 w 那週的週一；回傳「下一週」的目標。"""
    next_no = (week_start - PLAN_START).days // 7 + 2
    cutback = next_no > 0 and next_no % 4 == 0
    if not w.cur.count:
        return Plan(w.base_km or None, None, "上週沒跑，先回到前 4 週平均", cutback)
    if cutback:
        return Plan(w.cur.km * 0.75, w.longest * 0.8, "降量週，量降約 25%", cutback)
    note = "上週增幅偏大，先維持" if w.growth_over else "增幅不超過 10%"
    km = w.cur.km if w.growth_over else w.cur.km * 1.1
    return Plan(km, min(w.longest + 1, LONG_RUN_GOAL), note, cutback)


def suggestions(w: Week, week_start: date) -> list[str]:
    """week_start 是剛結束那週的週一；回傳下週建議。"""
    cur = w.cur
    if not cur.count:
        return [f"先恢復節奏：{RUNS_TARGET} 次輕鬆跑，每次 30–40 分鐘，心率 ≤{EASY_HR_TARGET}"]
    p = plan(w, week_start)
    out = [
        f"跑量約 {p.km:.0f} km（{p.note}），至少 {RUNS_TARGET} 次",
        f"最長一跑約 {p.long_run:.0f} km（目標 {LONG_RUN_GOAL} km）",
    ]
    if cur.hard_share is not None and cur.hard_share > HARD_SHARE_GOAL:
        out.append(f"輕鬆跑心率壓在 {EASY_HR_TARGET} 以下，必要時跑 4 分走 1 分")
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
    """週日晚上的總結：week_start 是本週一，runs 需涵蓋它之前 4 週。"""
    w, cur = _stats(runs, week_start), _stats(runs, week_start).cur
    lines = [f"📊 本週總結（{week_start:%m/%d}–{week_start + timedelta(days=6):%m/%d}）"]
    if not cur.count:
        lines.append("• 本週沒有跑步紀錄")
    else:
        hr = f"{cur.heartrate:.0f}" if cur.heartrate else "—"
        growth = ""
        if w.prev.km:
            growth = f"，{(cur.km - w.prev.km) / w.prev.km:+.0%}{' ⚠️' if w.growth_over else ''}"
        lines += [
            f"• 共 {cur.count} 次｜{cur.km:.1f} km｜{_duration(cur.seconds)}",
            f"• 平均配速 {_pace(cur.pace)}{f'（前週 {_pace(w.prev.pace)}）' if w.prev.pace else ''}｜平均心率 {hr}",
            f"• 週跑量：{cur.km:.1f} km（前週 {w.prev.km:.1f}{growth}｜前 4 週平均 {w.base_km:.1f}）",
            f"• 最長一跑：{w.longest:.1f} km（近 4 週，目標 {LONG_RUN_GOAL} km）",
        ]
        if cur.hard_share is not None:
            warn = " ⚠️" if cur.hard_share > HARD_SHARE_GOAL else ""
            lines.append(
                f"• Zone 3 以上：{cur.hard_share:.0%}（目標 ≤{HARD_SHARE_GOAL:.0%}）{warn}"
            )
        if cur.easy_heartrate:
            before = f"，前週 {w.prev.easy_heartrate:.0f}" if w.prev.easy_heartrate else ""
            ok = " ✅" if cur.easy_heartrate <= EASY_HR_TARGET else ""
            lines.append(
                f"• 輕鬆跑 {cur.easy_count} 次：平均心率 {cur.easy_heartrate:.0f}"
                f"（目標 ≤{EASY_HR_TARGET}{before}）{ok}"
            )
        if cur.load is not None:
            ratio = f"，前 4 週平均的 {w.load_ratio:.1f} 倍" if w.load_ratio else ""
            warn = " ⚠️" if w.load_ratio and w.load_ratio > LOAD_MAX else ""
            lines.append(f"• 訓練負荷：{cur.load:.0f}{ratio}{warn}")
        if cur.cadence:
            lines.append("• 跑姿：" + "｜".join(_week_form(cur, w.prev)))
    lines += ["", "🎯 下週建議"] + [f"• {s}" for s in suggestions(w, week_start)]
    lines += [
        f"👟 {name} 已 {km:.0f} km（上限 {SHOE_LIMIT} km）"
        for name, km in shoes
        if km >= SHOE_LIMIT * SHOE_ALERT
    ]
    if countdown := _countdown(today):
        lines += ["", countdown]
    return "\n".join(lines)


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
        lines.append(f"• Zone 3 以上：{share:.0%}（目標 ≤{HARD_SHARE_GOAL:.0%}）{warn}")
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
    if prev:
        lines += _compare(run, prev)

    tips = []
    if run.is_easy and run.heartrate:
        if run.heartrate > EASY_HR_TARGET:
            tips.append(
                f"平均心率 {run.heartrate:.0f} 高於輕鬆跑目標 {EASY_HR_TARGET}，下次放慢或加走路"
            )
        else:
            tips.append(f"心率控制在輕鬆跑目標 {EASY_HR_TARGET} 以內 ✅")
    elif label:
        tips.append(f"這次屬於「{label}」，強度較高，下一次安排輕鬆跑或休息")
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
    return "\n".join(lines)
