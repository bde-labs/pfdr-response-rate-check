import datetime
from typing import List, NamedTuple, Optional, Tuple

from .rules import DOWNTIME_HEADER, MAX_BYTES, MAX_SHOWN, OUTCOMES, REQUEST_HEADER


class Request(NamedTuple):
    stamp: int
    month: str
    outcome: str


class Window(NamedTuple):
    line: int
    start: int
    end: int
    notice: Optional[int]
    start_text: str
    end_text: str


def show(name: str) -> str:
    text = "".join(c if 32 <= ord(c) < 127 else "?" for c in name)
    return text if len(text) <= MAX_SHOWN else text[:MAX_SHOWN] + "..."


def parse_time(text: str) -> Optional[int]:
    if len(text) != 20 or not text.isascii():
        return None
    try:
        moment = datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None
    return moment.toordinal() * 86400 + moment.hour * 3600 + moment.minute * 60 + moment.second


def lines_of(data: bytes, name: str) -> Tuple[List[Tuple[int, str]], List[str]]:
    label = show(name)
    if len(data) == 0:
        return [], ["error: %s: empty" % label]
    if len(data) > MAX_BYTES:
        return [], ["error: %s: over 1,000,000 bytes" % label]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return [], ["error: %s: not UTF-8" % label]
    rows = text.split(chr(10))
    if rows[-1] == "":
        rows.pop()
    return [(i + 1, row[:-1] if row.endswith(chr(13)) else row) for i, row in enumerate(rows)], []


def parse_requests(data: bytes, name: str) -> Tuple[List[Request], List[str]]:
    rows, errors = lines_of(data, name)
    if errors:
        return [], errors
    label = show(name)
    out: List[Request] = []
    if rows[0][1] != REQUEST_HEADER:
        errors.append("error: %s:1: header must be %s" % (label, REQUEST_HEADER))
    for number, row in rows[1:]:
        fields = row.split(",")
        if row == "":
            errors.append("error: %s:%d: blank line" % (label, number))
        elif len(fields) != 2:
            errors.append("error: %s:%d: expected 2 fields" % (label, number))
        elif parse_time(fields[0]) is None:
            errors.append("error: %s:%d: bad timestamp_utc" % (label, number))
        elif fields[1] not in OUTCOMES:
            errors.append("error: %s:%d: unknown outcome" % (label, number))
        else:
            stamp = parse_time(fields[0])
            out.append(Request(stamp if stamp is not None else 0, fields[0][:7], fields[1]))
    return out, errors


def parse_windows(data: bytes, name: str) -> Tuple[List[Window], List[str]]:
    rows, errors = lines_of(data, name)
    if errors:
        return [], errors
    label = show(name)
    out: List[Window] = []
    if rows[0][1] != DOWNTIME_HEADER:
        errors.append("error: %s:1: header must be %s" % (label, DOWNTIME_HEADER))
    for number, row in rows[1:]:
        fields = row.split(",")
        if row == "":
            errors.append("error: %s:%d: blank line" % (label, number))
            continue
        if len(fields) != 3:
            errors.append("error: %s:%d: expected 3 fields" % (label, number))
            continue
        start, end = parse_time(fields[0]), parse_time(fields[1])
        notice = parse_time(fields[2]) if fields[2] != "" else None
        if start is None:
            errors.append("error: %s:%d: bad start_utc" % (label, number))
        elif end is None:
            errors.append("error: %s:%d: bad end_utc" % (label, number))
        elif fields[2] != "" and notice is None:
            errors.append("error: %s:%d: bad notice_sent_utc" % (label, number))
        elif end <= start:
            errors.append("error: %s:%d: end_utc must be after start_utc" % (label, number))
        else:
            out.append(Window(number, start, end, notice, fields[0], fields[1]))
    ordered = sorted(out, key=lambda w: (w.start, w.line))
    for before, after in zip(ordered, ordered[1:]):
        if after.start < before.end:
            errors.append("error: %s:%d: overlaps the window on line %d" % (label, max(before.line, after.line), min(before.line, after.line)))
    return out, errors
