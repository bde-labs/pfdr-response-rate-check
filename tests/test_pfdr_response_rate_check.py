import contextlib
import io
import os
import sys
import unittest
from typing import List, Optional, Tuple, Union

from pfdr_response_rate_check.checks import MonthResult, passes, rate_text, render, tally, window_findings
from pfdr_response_rate_check.cli import main
from pfdr_response_rate_check.model import parse_requests, parse_time, parse_windows

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RH = "timestamp_utc,outcome"
DH = "start_utc,end_utc,notice_sent_utc"
NOTE = "note: arithmetic only, not compliance; the 12 CFR 1033 compliance dates are stayed and the rule is being reconsidered; not legal advice."


def text(*rows: str) -> bytes:
    return (chr(10).join(rows) + chr(10)).encode("utf-8")


def requests_of(*rows: str) -> bytes:
    return text(RH, *rows)


def windows_of(*rows: str) -> bytes:
    return text(DH, *rows)


def month_results(req: bytes, win: bytes, hours: int) -> List[MonthResult]:
    requests, e1 = parse_requests(req, "r.csv")
    windows, e2 = parse_windows(win, "d.csv")
    assert e1 == [] and e2 == []
    return tally(requests, windows, hours)


def report(req: bytes, win: bytes, hours: int) -> str:
    requests, _ = parse_requests(req, "r.csv")
    windows, _ = parse_windows(win, "d.csv")
    return render(tally(requests, windows, hours), window_findings(requests, windows, hours))


def counts(res: List[MonthResult]) -> List[Tuple[str, int, int, int]]:
    return [(r.month, r.proper, r.counted, r.excluded) for r in res]


def run(args: List[str], stdin: Optional[Union[str, bytes]] = None) -> List[object]:
    out, err = io.StringIO(), io.StringIO()
    saved = sys.stdin
    if stdin is not None:
        raw = stdin if isinstance(stdin, bytes) else stdin.encode("utf-8")
        sys.stdin = io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8")
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(args)
    finally:
        sys.stdin = saved
    return [code, out.getvalue(), err.getvalue()]


def sample(name: str) -> str:
    return os.path.join("samples", name)


def many(proper: int, improper: int) -> bytes:
    rows = ["2026-11-02T10:00:00Z,proper"] * proper + ["2026-11-02T10:00:00Z,improper"] * improper
    return requests_of(*rows)


class PfdrResponseRateCheckTest(unittest.TestCase):
    def test_rate_boundary_uses_integers(self) -> None:
        self.assertTrue(passes(995, 1000))
        self.assertFalse(passes(994, 1000))
        self.assertTrue(passes(199, 200))
        self.assertFalse(passes(198, 200))
        self.assertTrue(passes(1, 1))
        self.assertEqual((rate_text(995, 1000), rate_text(994, 1000), rate_text(1, 3), rate_text(199, 200)), ("99.50", "99.40", "33.33", "99.50"))
        self.assertEqual(rate_text(99999, 100000), "99.99")
        self.assertEqual(rate_text(99499, 100000), "99.49")
        self.assertFalse(passes(99499, 100000))
        empty = windows_of()
        self.assertEqual(run(["--requests", "-", "--downtime", sample("downtime.csv"), "--min-notice-hours", "48"], many(995, 5).decode("utf-8"))[0], 0)
        self.assertEqual(run(["--requests", "-", "--downtime", sample("downtime.csv"), "--min-notice-hours", "48"], many(994, 6).decode("utf-8"))[0], 1)
        self.assertEqual(counts(month_results(many(995, 5), empty, 48)), [("2026-11", 995, 1000, 0)])

    def test_scheduled_downtime_is_excluded(self) -> None:
        win = windows_of("2026-11-10T02:00:00Z,2026-11-10T04:00:00Z,2026-11-08T02:00:00Z")
        reqs = requests_of("2026-11-10T02:30:00Z,downtime-message", "2026-11-10T03:00:00Z,improper", "2026-11-10T05:00:00Z,proper")
        self.assertEqual(counts(month_results(reqs, win, 48)), [("2026-11", 1, 1, 2)])
        self.assertEqual(window_findings(parse_requests(reqs, "r")[0], parse_windows(win, "d")[0], 48), [])

    def test_missing_or_late_notice_is_counted_and_reported(self) -> None:
        reqs = requests_of("2026-11-10T02:30:00Z,downtime-message", "2026-11-10T03:00:00Z,improper", "2026-11-10T03:30:00Z,proper")
        late = windows_of("2026-11-10T02:00:00Z,2026-11-10T04:00:00Z,2026-11-08T02:00:01Z")
        self.assertEqual(counts(month_results(reqs, late, 48)), [("2026-11", 1, 3, 0)])
        blank = windows_of("2026-11-10T02:00:00Z,2026-11-10T04:00:00Z,")
        self.assertEqual(counts(month_results(reqs, blank, 48)), [("2026-11", 1, 3, 0)])
        after = windows_of("2026-11-10T02:00:00Z,2026-11-10T04:00:00Z,2026-11-10T03:00:00Z")
        self.assertEqual(counts(month_results(reqs, after, 0)), [("2026-11", 1, 3, 0)])
        self.assertEqual(counts(month_results(reqs, late, 47)), [("2026-11", 0, 0, 3)])
        self.assertEqual(counts(month_results(reqs, windows_of("2026-11-10T02:00:00Z,2026-11-10T04:00:00Z,2026-11-10T02:00:00Z"), 0)), [("2026-11", 0, 0, 3)])
        out = report(reqs, late, 48)
        self.assertIn("downtime-notice-missing-or-late: window on line 2 (2026-11-10T02:00:00Z to 2026-11-10T04:00:00Z): notice is less than 48 hours before start; requests inside: 3", out)
        self.assertIn("window on line 2 (2026-11-10T02:00:00Z to 2026-11-10T04:00:00Z): notice_sent_utc is blank; requests inside: 3", report(reqs, blank, 48))
        outside = requests_of("2026-11-11T02:30:00Z,downtime-message", "2026-11-11T02:30:01Z,proper")
        self.assertEqual(counts(month_results(outside, blank, 48)), [("2026-11", 1, 2, 0)])

    def test_window_edges_and_month_clipping(self) -> None:
        win = windows_of("2026-11-10T02:00:00Z,2026-11-10T04:00:00Z,2026-11-01T00:00:00Z")
        edge = requests_of("2026-11-10T01:59:59Z,proper", "2026-11-10T02:00:00Z,proper", "2026-11-10T03:59:59Z,proper", "2026-11-10T04:00:00Z,proper")
        self.assertEqual(counts(month_results(edge, win, 48)), [("2026-11", 2, 2, 2)])
        cross = windows_of("2026-11-30T22:00:00Z,2026-12-01T02:00:00Z,2026-11-20T00:00:00Z")
        reqs = requests_of("2026-11-30T21:59:59Z,improper", "2026-11-30T23:00:00Z,improper", "2026-12-01T01:59:59Z,improper", "2026-12-01T02:00:00Z,proper", "2026-12-01T09:00:00Z,improper")
        self.assertEqual(counts(month_results(reqs, cross, 48)), [("2026-11", 0, 1, 1), ("2026-12", 1, 2, 1)])

    def test_no_data_month_does_not_fail(self) -> None:
        win = windows_of("2026-11-10T02:00:00Z,2026-11-10T04:00:00Z,2026-11-01T00:00:00Z")
        reqs = requests_of("2026-11-10T02:30:00Z,downtime-message")
        out = report(reqs, win, 48)
        self.assertEqual(out, "2026-11: proper=0 counted=0 excluded=1 rate=no-data" + chr(10) + "months: 1, failing: 0" + chr(10) + NOTE + chr(10))
        code, _, err = run(["--requests", "-", "--downtime", sample("downtime.csv"), "--min-notice-hours", "48"], requests_of("2026-12-01T00:30:00Z,downtime-message").decode("utf-8"))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(report(requests_of(), windows_of(), 0), "months: 0, failing: 0" + chr(10) + NOTE + chr(10))

    def test_notice_hours_and_usage_errors(self) -> None:
        req, win = sample("requests.csv"), sample("downtime.csv")
        need = "error: --min-notice-hours is required: the rule says only reasonable notice and gives no number" + chr(10)
        self.assertEqual(run(["--requests", req, "--downtime", win]), [2, "", need])
        usage = "error: expected --requests FILE --downtime FILE --min-notice-hours N" + chr(10)
        for args in ([], ["--bogus"], ["--requests", req], ["--downtime", win], ["--requests", req, "--downtime", win, "--requests", req],
                     ["--requests", "-", "--downtime", "-", "--min-notice-hours", "1"], ["--requests", req, "--downtime"],
                     ["--requests", "", "--downtime", win], ["--requests", "--downtime", win]):
            with self.subTest(args=args):
                self.assertEqual(run(args), [2, "", usage])
        bad = "error: --min-notice-hours: expected a whole number from 0 to 87600" + chr(10)
        for value in ("", "-1", "1.5", "abc", "87601", "000001", "1 ", "--x", "9" * 6, chr(1635)):
            with self.subTest(value=value):
                self.assertEqual(run(["--requests", req, "--downtime", win, "--min-notice-hours", value])[0], 2)
        self.assertEqual(run(["--requests", req, "--downtime", win, "--min-notice-hours", "abc"]), [2, "", bad])
        self.assertEqual(run(["--requests", req, "--downtime", win, "--min-notice-hours", "0"])[0], 1)
        self.assertEqual(run(["--requests", req, "--downtime", win, "--min-notice-hours", "87600"])[0], 1)
        self.assertEqual(run(["--min-notice-hours", "48", "--downtime", win, "--requests", req])[0], 1)

    def test_bad_request_rows(self) -> None:
        def errs(*rows: str) -> List[str]:
            return parse_requests(requests_of(*rows), "r.csv")[1]
        self.assertEqual(errs("2026-11-03T09:00:00Z,proper"), [])
        self.assertEqual(errs("2026-11-03 09:00:00,proper"), ["error: r.csv:2: bad timestamp_utc"])
        self.assertEqual(errs("2026-02-30T09:00:00Z,proper"), ["error: r.csv:2: bad timestamp_utc"])
        self.assertEqual(errs("2026-11-03T09:00:00Z,PROPER"), ["error: r.csv:2: unknown outcome"])
        self.assertEqual(errs("2026-11-03T09:00:00Z"), ["error: r.csv:2: expected 2 fields"])
        self.assertEqual(errs("2026-11-03T09:00:00Z,proper,x"), ["error: r.csv:2: expected 2 fields"])
        self.assertEqual(errs("", "x,y"), ["error: r.csv:2: blank line", "error: r.csv:3: bad timestamp_utc"])
        self.assertEqual(errs("2026-11-03T09:00:00.5Z,proper", "2026-11-03T09:00:00+00:00,proper"), ["error: r.csv:2: bad timestamp_utc", "error: r.csv:3: bad timestamp_utc"])
        self.assertEqual(parse_requests(text("a,b", "2026-11-03T09:00:00Z,proper"), "r.csv")[1], ["error: r.csv:1: header must be timestamp_utc,outcome"])
        crlf = ("timestamp_utc,outcome" + chr(13) + chr(10) + "2026-11-03T09:00:00Z,proper" + chr(13) + chr(10)).encode("utf-8")
        self.assertEqual(parse_requests(crlf, "r.csv")[1], [])
        self.assertEqual(parse_time("2026-11-03T09:00:00Z"), parse_time("2026-11-03T09:00:00Z"))
        self.assertEqual(parse_time("2026-11-03T09:00:01Z") - parse_time("2026-11-03T09:00:00Z"), 1)
        self.assertEqual(parse_time("2026-11-04T00:00:00Z") - parse_time("2026-11-03T00:00:00Z"), 86400)
        self.assertEqual(parse_time("0000-01-01T00:00:00Z"), None)
        self.assertEqual(parse_time("2026-11-03T09:00:00" + chr(233)), None)

    def test_bad_downtime_rows(self) -> None:
        def errs(*rows: str) -> List[str]:
            return parse_windows(windows_of(*rows), "d.csv")[1]
        good = "2026-11-10T02:00:00Z,2026-11-10T04:00:00Z,2026-11-03T02:00:00Z"
        self.assertEqual(errs(good, "2026-11-10T04:00:00Z,2026-11-10T05:00:00Z,"), [])
        self.assertEqual(errs("2026-11-10T04:00:00Z,2026-11-10T04:00:00Z,"), ["error: d.csv:2: end_utc must be after start_utc"])
        self.assertEqual(errs("2026-11-10T05:00:00Z,2026-11-10T04:00:00Z,"), ["error: d.csv:2: end_utc must be after start_utc"])
        self.assertEqual(errs(good, "2026-11-10T03:00:00Z,2026-11-10T05:00:00Z,"), ["error: d.csv:3: overlaps the window on line 2"])
        self.assertEqual(errs("2026-11-10T03:00:00Z,2026-11-10T05:00:00Z,", good), ["error: d.csv:3: overlaps the window on line 2"])
        self.assertEqual(errs("2026-11-10T02:00:00Z,2026-11-10T09:00:00Z,", "2026-11-10T03:00:00Z,2026-11-10T04:00:00Z,"), ["error: d.csv:3: overlaps the window on line 2"])
        self.assertEqual(errs("x,2026-11-10T04:00:00Z,"), ["error: d.csv:2: bad start_utc"])
        self.assertEqual(errs("2026-11-10T04:00:00Z,x,"), ["error: d.csv:2: bad end_utc"])
        self.assertEqual(errs("2026-11-10T02:00:00Z,2026-11-10T04:00:00Z,soon"), ["error: d.csv:2: bad notice_sent_utc"])
        self.assertEqual(errs("2026-11-10T02:00:00Z,2026-11-10T04:00:00Z"), ["error: d.csv:2: expected 3 fields"])
        self.assertEqual(errs("", good), ["error: d.csv:2: blank line"])
        self.assertEqual(parse_windows(text("a,b,c", good), "d.csv")[1], ["error: d.csv:1: header must be start_utc,end_utc,notice_sent_utc"])

    def test_file_errors_exit_two(self) -> None:
        win = sample("downtime.csv")
        base = ["--downtime", win, "--min-notice-hours", "48"]
        cases = [(b"", "empty"), (b"x" * 1000001, "over 1,000,000 bytes"), (b"timestamp_utc,outcome" + bytes([10, 233]), "not UTF-8")]
        for blob, reason in cases:
            with self.subTest(reason=reason):
                self.assertEqual(run(["--requests", "-"] + base, blob), [2, "", "error: -: %s%s" % (reason, chr(10))])
        self.assertEqual(run(["--requests", sample("missing.csv")] + base), [2, "", "error: %s: cannot read the file%s" % (sample("missing.csv"), chr(10))])
        self.assertEqual(run(["--requests", ROOT] + base)[0], 2)
        self.assertEqual(run(["--requests", sample("requests.csv"), "--downtime", sample("missing.csv"), "--min-notice-hours", "48"])[0], 2)
        long_name = "x" * 70
        self.assertEqual(run(["--requests", long_name + ".csv"] + base)[2], "error: %s...: cannot read the file%s" % ("x" * 60, chr(10)))
        self.assertEqual(run(["--requests", sample("requests.csv"), "--downtime", "-", "--min-notice-hours", "48"], windows_of("x,y,z"))[2], "error: -:2: bad start_utc" + chr(10))

    def test_samples_and_exact_output(self) -> None:
        req, win = sample("requests.csv"), sample("downtime.csv")
        code, out, err = run(["--requests", req, "--downtime", win, "--min-notice-hours", "48"])
        want = [
            "2026-10: proper=2 counted=2 excluded=0 rate=100.00% pass",
            "2026-11: proper=3 counted=5 excluded=3 rate=60.00% FAIL",
            "2026-12: proper=0 counted=0 excluded=2 rate=no-data",
            "downtime-notice-missing-or-late: window on line 3 (2026-11-20T02:00:00Z to 2026-11-20T03:00:00Z): notice is less than 48 hours before start; requests inside: 2",
            "downtime-notice-missing-or-late: window on line 5 (2026-12-15T01:00:00Z to 2026-12-15T02:00:00Z): notice_sent_utc is blank; requests inside: 0",
            "months: 3, failing: 1",
            NOTE,
        ]
        self.assertEqual((code, err, out), (1, "", chr(10).join(want) + chr(10)))
        code, out, err = run(["--requests", req, "--downtime", win, "--min-notice-hours", "0"])
        self.assertEqual((code, err), (1, ""))
        self.assertIn("2026-11: proper=2 counted=3 excluded=5 rate=66.66% FAIL", out)
        bad = run(["--requests", sample("requests_bad.csv"), "--downtime", sample("downtime_bad.csv"), "--min-notice-hours", "48"])
        lines = ["error: %s:3: bad timestamp_utc", "error: %s:4: unknown outcome", "error: %s:5: expected 2 fields", "error: %s:6: blank line"]
        more = ["error: %s:4: end_utc must be after start_utc", "error: %s:5: bad notice_sent_utc", "error: %s:3: overlaps the window on line 2"]
        expected = [x % sample("requests_bad.csv") for x in lines] + [x % sample("downtime_bad.csv") for x in more]
        self.assertEqual(bad, [2, "", chr(10).join(expected) + chr(10)])
        self.assertEqual(run(["--requests", sample("requests_bad.csv"), "--downtime", win, "--min-notice-hours", "48"])[0], 2)
        self.assertEqual(run(["--bogus"])[0], 2)
