import bisect
from typing import Dict, List, NamedTuple

from .model import Request, Window, show
from .rules import NOTE


class MonthResult(NamedTuple):
    month: str
    proper: int
    counted: int
    excluded: int


class WindowFinding(NamedTuple):
    window: Window
    inside: int
    reason: str


def is_scheduled(window: Window, hours: int) -> bool:
    return window.notice is not None and window.notice <= window.start - hours * 3600


def tally(requests: List[Request], windows: List[Window], hours: int) -> List[MonthResult]:
    ordered = sorted(windows, key=lambda w: w.start)
    starts = [w.start for w in ordered]
    months: Dict[str, List[int]] = {}
    for req in requests:
        row = months.setdefault(req.month, [0, 0, 0])
        at = bisect.bisect_right(starts, req.stamp) - 1
        if at >= 0 and req.stamp < ordered[at].end and is_scheduled(ordered[at], hours):
            row[2] += 1
            continue
        row[1] += 1
        if req.outcome == "proper":
            row[0] += 1
    return [MonthResult(m, v[0], v[1], v[2]) for m, v in sorted(months.items())]


def window_findings(requests: List[Request], windows: List[Window], hours: int) -> List[WindowFinding]:
    out: List[WindowFinding] = []
    for win in sorted(windows, key=lambda w: w.line):
        if is_scheduled(win, hours):
            continue
        inside = sum(1 for r in requests if win.start <= r.stamp < win.end)
        reason = "notice_sent_utc is blank" if win.notice is None else "notice is less than %d hours before start" % hours
        out.append(WindowFinding(win, inside, reason))
    return out


def passes(proper: int, counted: int) -> bool:
    return proper * 1000 >= counted * 995


def rate_text(proper: int, counted: int) -> str:
    hundredths = proper * 10000 // counted
    return "%d.%02d" % (hundredths // 100, hundredths % 100)


def month_line(res: MonthResult) -> str:
    head = "%s: proper=%d counted=%d excluded=%d" % (res.month, res.proper, res.counted, res.excluded)
    if res.counted == 0:
        return head + " rate=no-data"
    return "%s rate=%s%% %s" % (head, rate_text(res.proper, res.counted), "pass" if passes(res.proper, res.counted) else "FAIL")


def finding_line(item: WindowFinding) -> str:
    win = item.window
    return "downtime-notice-missing-or-late: window on line %d (%s to %s): %s; requests inside: %d" % (
        win.line, show(win.start_text), show(win.end_text), item.reason, item.inside)


def render(results: List[MonthResult], findings: List[WindowFinding]) -> str:
    failing = sum(1 for r in results if r.counted > 0 and not passes(r.proper, r.counted))
    lines = [month_line(r) for r in results] + [finding_line(f) for f in findings]
    lines.append("months: %d, failing: %d" % (len(results), failing))
    lines.append(NOTE)
    return "".join(x + chr(10) for x in lines)


def failing_months(results: List[MonthResult]) -> int:
    return sum(1 for r in results if r.counted > 0 and not passes(r.proper, r.counted))
