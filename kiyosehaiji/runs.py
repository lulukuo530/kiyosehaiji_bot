"""跑步資料結構、跨來源去重與週統計。"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Taipei")
HARD_FROM_ZONE = 4  # 這個心率區間以上算「高強度」（輕鬆跑心率 135 在 Zone 3）
SAME_RUN = timedelta(minutes=5)  # 開始時間相差在此內視為同一次跑步
EASY_LABELS = {"RECOVERY", "AEROBIC_BASE"}  # Garmin 訓練效果標籤中算輕鬆跑的


@dataclass(frozen=True)
class Run:
    start: datetime  # aware
    meters: float
    seconds: float
    heartrate: float | None
    gear_id: str | None = None  # 只有 Strava 有
    load: float | None = None  # Garmin 訓練負荷
    hard_seconds: float | None = None  # 心率 HARD_FROM_ZONE 以上的秒數
    cadence: float | None = None  # 步/分
    stride_m: float | None = None
    vratio: float | None = None  # 垂直比 %
    label: str | None = None  # Garmin 訓練效果標籤
    max_hr: float | None = None
    te: float | None = None  # Garmin 有氧訓練效果
    vosc_cm: float | None = None  # 垂直振幅
    gct_ms: float | None = None  # 觸地時間
    power: float | None = None  # 平均功率 W
    vo2max: float | None = None  # 這次跑完後的 VO2max 估計

    @property
    def is_easy(self) -> bool:
        return self.label in EASY_LABELS


@dataclass(frozen=True)
class Totals:
    count: int
    km: float
    seconds: float
    heartrate: float | None  # 以下加權平均皆以時間加權
    load: float | None
    hard_share: float | None  # HARD_FROM_ZONE 以上時間 / 總時間，分母與 Garmin App 相同
    cadence: float | None
    stride_m: float | None
    vratio: float | None
    gct_ms: float | None
    longest_km: float
    easy_count: int
    easy_heartrate: float | None
    easy_km: float = 0
    easy_seconds: float = 0

    @property
    def pace(self) -> float | None:
        """秒/公里。"""
        return self.seconds / self.km if self.km else None

    @property
    def easy_pace(self) -> float | None:
        """輕鬆跑的秒/公里：同樣心率下變快代表進步。"""
        return self.easy_seconds / self.easy_km if self.easy_km else None


def merge(primary: list[Run], extra: list[Run]) -> list[Run]:
    """primary 優先；extra 中與 primary 同時段的視為重複丟掉。"""
    extras = [e for e in extra if all(abs(e.start - p.start) > SAME_RUN for p in primary)]
    return sorted(primary + extras, key=lambda r: r.start)


def previous(runs: list[Run], run: Run) -> Run | None:
    """run 之前最近一次同類（輕鬆／非輕鬆）的跑步；runs 需依時間排序。"""
    return next(
        (p for p in reversed(runs) if p.start < run.start and p.is_easy == run.is_easy), None
    )


def _wavg(runs: list[Run], attr: str) -> float | None:
    pairs = [(getattr(r, attr), r.seconds) for r in runs if getattr(r, attr) is not None]
    total = sum(s for _, s in pairs)
    return sum(v * s for v, s in pairs) / total if total else None


def totals(runs: list[Run]) -> Totals:
    hard = [r for r in runs if r.hard_seconds is not None]
    easy = [r for r in runs if r.is_easy]
    loads = [r.load for r in runs if r.load is not None]
    return Totals(
        count=len(runs),
        km=sum(r.meters for r in runs) / 1000,
        seconds=sum(r.seconds for r in runs),
        heartrate=_wavg(runs, "heartrate"),
        load=sum(loads) if loads else None,
        hard_share=sum(r.hard_seconds for r in hard) / sum(r.seconds for r in hard)
        if hard
        else None,
        cadence=_wavg(runs, "cadence"),
        stride_m=_wavg(runs, "stride_m"),
        vratio=_wavg(runs, "vratio"),
        gct_ms=_wavg(runs, "gct_ms"),
        longest_km=max((r.meters for r in runs), default=0) / 1000,
        easy_count=len(easy),
        easy_heartrate=_wavg(easy, "heartrate"),
        easy_km=sum(r.meters for r in easy) / 1000,
        easy_seconds=sum(r.seconds for r in easy),
    )
