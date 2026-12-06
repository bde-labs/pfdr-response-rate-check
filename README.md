# pfdr-response-rate-check

Work out each month's data-access API response rate the way 12 CFR 1033.311(c) defines it, from your own request log and downtime notices.

[![Checks](https://github.com/bde-labs/pfdr-response-rate-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/pfdr-response-rate-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

This is an arithmetic calculator, not a compliance check and not legal advice. It reads made-up request logs and announced maintenance windows and works out each calendar month's response rate the way 12 CFR 1033.311(c)(1) defines it. The compliance dates of that rule are stayed by a court (Forcht Bank, N.A. v. CFPB, Oct 29, 2025) and the rule is being reconsidered, so this tool never says anyone is or is not compliant. It never calls a bank or any API.

The rule text (as of the eCFR 2026-11-27 issue) says the number of proper responses divided by the total number of requests for covered data must be at least 99.5 percent in each calendar month; scheduled downtime is excluded from both counts; downtime is scheduled only with reasonable notice to all third parties with access; and a proper response is not a message provided during unscheduled downtime. This tool is written from that text and reproduces no CFPB guide text. All data in `samples/` is invented.

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/pfdr-response-rate-check pfdr-response-rate-check --requests requests.csv --downtime downtime.csv --min-notice-hours 48

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/pfdr-response-rate-check
pfdr-response-rate-check --requests requests.csv --downtime downtime.csv --min-notice-hours 48

# Or clone the repository and run the module on the bundled made-up samples
git clone https://github.com/bde-labs/pfdr-response-rate-check.git && cd pfdr-response-rate-check
python3 -B -m pfdr_response_rate_check --requests samples/requests.csv --downtime samples/downtime.csv --min-notice-hours 48
bash check
```

Output for the bundled samples (exit code 1, because 2026-11 fails):

```text
2026-10: proper=2 counted=2 excluded=0 rate=100.00% pass
2026-11: proper=3 counted=5 excluded=3 rate=60.00% FAIL
2026-12: proper=0 counted=0 excluded=2 rate=no-data
downtime-notice-missing-or-late: window on line 3 (2026-11-20T02:00:00Z to 2026-11-20T03:00:00Z): notice is less than 48 hours before start; requests inside: 2
downtime-notice-missing-or-late: window on line 5 (2026-12-15T01:00:00Z to 2026-12-15T02:00:00Z): notice_sent_utc is blank; requests inside: 0
months: 3, failing: 1
note: arithmetic only, not compliance; the 12 CFR 1033 compliance dates are stayed and the rule is being reconsidered; not legal advice.
```

## Use

    python3 -B -m pfdr_response_rate_check.cli --requests requests.csv --downtime downtime.csv --min-notice-hours N
    bash check

`--requests` and `--downtime` are paths, or `-` for standard input (for one of them only). `--min-notice-hours` is required, a whole number from 0 to 87600: the rule says only "reasonable notice" and gives no number, so you supply one. The options may come in any order and each is given once.

- `requests.csv`: header `timestamp_utc,outcome`; `outcome` is `proper`, `improper` or `downtime-message`. One row is one request (the rule does not define a request, so this is a choice).
- `downtime.csv`: header `start_utc,end_utc,notice_sent_utc`; a window is `[start, end)`; the notice may be blank. Windows must not overlap (touching is fine).
- Timestamps are exactly `YYYY-MM-DDThh:mm:ssZ` in UTC and must be real dates and times. Files are UTF-8 of at most 1,000,000 bytes, with no quoting; a blank line is an error.

## Output and exit codes

One line per UTC calendar month that has at least one request: `YYYY-MM: proper=P counted=T excluded=E rate=R% pass|FAIL`, or `rate=no-data` when nothing is left to count (such a month does not fail). The rate is shown truncated, never rounded, to two decimals using integers only. Then one `downtime-notice-missing-or-late` line per window whose notice is blank or too late (with the number of requests inside), then `months: M, failing: F`, then a fixed note line. Exit 1 if any month fails, 0 if none does (the window findings alone do not change the exit code), 2 for a usage problem or bad input. Bad input prints one stderr line per problem, `error: FILE:LINE: reason` (or `error: FILE: reason` for a file problem), and nothing on stdout; file names are shown as printable ASCII and cut to 60 characters.

## Rules

- A month passes when `proper * 1000 >= counted * 995`. Exactly 99.5 percent passes; one request short fails.
- A request inside a window (`start <= time < end`) whose `notice_sent_utc` is at least `--min-notice-hours` before `start_utc` is excluded from both counts (`excluded`). A request exactly at `end_utc` is outside; one exactly at `start_utc` is inside.
- A request inside a window with a blank, missing or too-late notice is counted. It stays in the total, and only an `outcome` of `proper` counts as proper, so a `downtime-message` is never proper. A `downtime-message` outside any window is also never proper.
- Requests are grouped by the month of their own timestamp, so a window that crosses midnight at a month boundary is clipped per month.

## Open facts and out of scope

Open: what counts as one request is not defined in 1033.311(c); whether the proposed rule will keep 99.5 percent or the monthly basis is unknown (the proposal was not public when this was written); the CFPB Small Entity Compliance Guide may add examples and was not read. Not modeled: whether total scheduled downtime in a month is reasonable (1033.311(c)(1)(iii)), "commercially reasonable time", latency thresholds, the reauthorization rule in 1033.421(b), FDX schemas, other 1033 sections.

## Contributing

Bug reports and new made-up edge cases (month boundaries, window edges, notice timing) are welcome. Open an issue at https://github.com/bde-labs/pfdr-response-rate-check/issues or start a conversation at https://github.com/bde-labs/pfdr-response-rate-check/discussions. Run `bash check` before you send a pull request.
