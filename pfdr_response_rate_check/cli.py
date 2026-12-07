import sys
from typing import Dict, List, Optional

from .checks import failing_months, render, tally, window_findings
from .model import parse_requests, parse_windows, show
from .rules import MAX_BYTES, MAX_HOURS, NEED_HOURS, USAGE


def parse_args(argv: List[str]) -> Optional[Dict[str, str]]:
    opts: Dict[str, str] = {}
    i = 0
    while i < len(argv):
        name = argv[i]
        if name not in ("--requests", "--downtime", "--min-notice-hours") or name in opts or i + 1 >= len(argv):
            return None
        value = argv[i + 1]
        if value == "" or (value.startswith("--") and name != "--min-notice-hours"):
            return None
        opts[name] = value
        i += 2
    if "--requests" not in opts or "--downtime" not in opts:
        return None
    if opts["--requests"] == "-" and opts["--downtime"] == "-":
        return None
    return opts


def parse_hours(text: str) -> Optional[int]:
    if not text.isascii() or not text.isdigit() or len(text) > 5:
        return None
    value = int(text)
    return value if value <= MAX_HOURS else None


def read(path: str) -> Optional[bytes]:
    try:
        if path == "-":
            return sys.stdin.buffer.read(MAX_BYTES + 1)
        with open(path, "rb") as fh:
            return fh.read(MAX_BYTES + 1)
    except OSError:
        return None


def fail(lines: List[str]) -> int:
    sys.stderr.write("".join(x + chr(10) for x in lines))
    return 2


def main(argv: List[str]) -> int:
    opts = parse_args(argv)
    if opts is None:
        return fail([USAGE])
    if "--min-notice-hours" not in opts:
        return fail([NEED_HOURS])
    hours = parse_hours(opts["--min-notice-hours"])
    if hours is None:
        return fail(["error: --min-notice-hours: expected a whole number from 0 to %d" % MAX_HOURS])
    data = {"--requests": read(opts["--requests"]), "--downtime": read(opts["--downtime"])}
    for key, blob in data.items():
        if blob is None:
            return fail(["error: %s: cannot read the file" % show(opts[key])])
    requests, errors = parse_requests(data["--requests"] or b"", opts["--requests"])
    windows, more = parse_windows(data["--downtime"] or b"", opts["--downtime"])
    if errors or more:
        return fail(errors + more)
    results = tally(requests, windows, hours)
    sys.stdout.write(render(results, window_findings(requests, windows, hours)))
    return 1 if failing_months(results) else 0


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
