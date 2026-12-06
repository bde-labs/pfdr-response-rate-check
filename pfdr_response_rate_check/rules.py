from typing import Tuple

MAX_BYTES: int = 1000000
MAX_SHOWN: int = 60
MAX_HOURS: int = 87600
OUTCOMES: Tuple[str, ...] = ("proper", "improper", "downtime-message")
REQUEST_HEADER: str = "timestamp_utc,outcome"
DOWNTIME_HEADER: str = "start_utc,end_utc,notice_sent_utc"
USAGE: str = "error: expected --requests FILE --downtime FILE --min-notice-hours N"
NEED_HOURS: str = "error: --min-notice-hours is required: the rule says only reasonable notice and gives no number"
NOTE: str = "note: arithmetic only, not compliance; the 12 CFR 1033 compliance dates are stayed and the rule is being reconsidered; not legal advice."
