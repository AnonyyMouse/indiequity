"""Why a screen's Period column cannot tell you what was known at the open.

Run with Python 3.10+ and no dependencies. These are small synthetic examples,
not a trading calendar or a data feed. All dates and times are local to India.
"""

from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def next_session(filed: date, sessions: list[date]) -> date:
    """For a date-only source, wait for a listed session strictly after filing."""
    return min(day for day in sessions if day > filed)


def received_by(
    receipts: dict[str, datetime], sources: set[str], cutoff: datetime
) -> bool:
    """Use only feeds the strategy subscribed to, including delivery delays."""
    return any(
        venue in sources and received <= cutoff for venue, received in receipts.items()
    )


def main() -> None:
    # Only the relevant windows are listed. NSE capital market circulars:
    # https://nsearchives.nseindia.com/content/circulars/CMTR71775.pdf (26 Jan closed)
    # https://nsearchives.nseindia.com/content/circulars/CMTR72349.pdf (1 Feb open)
    sessions = [
        date(2026, 1, 23),
        date(2026, 1, 27),
        date(2026, 1, 28),
        date(2026, 1, 29),
        date(2026, 1, 30),
        date(2026, 2, 1),
        date(2026, 2, 2),
    ]
    for filed, expected in [
        (date(2026, 1, 24), date(2026, 1, 27)),
        (date(2026, 1, 31), date(2026, 2, 1)),
        (date(2026, 2, 1), date(2026, 2, 2)),
    ]:
        usable = next_session(filed, sessions)
        assert usable == expected
        print(
            f"Filed {filed} ({filed:%a}) -> first later session {usable} ({usable:%a})"
        )

    # Both venues carry the same fictional filing. Suppose the NSE release was
    # public at 09:14 but reached this particular feed only at 09:17.
    receipts = {
        "BSE": datetime(2026, 1, 27, 9, 12, tzinfo=IST),
        "NSE": datetime(2026, 1, 27, 9, 17, tzinfo=IST),
    }
    cutoff = datetime(2026, 1, 27, 9, 15, tzinfo=IST)
    assert received_by(receipts, {"NSE", "BSE"}, cutoff)
    assert not received_by(receipts, {"NSE"}, cutoff)
    assert received_by(receipts, {"NSE"}, receipts["NSE"])
    print(
        "At 09:15 IST the two-feed reader has the filing. The NSE-only reader waits until 09:17."
    )


if __name__ == "__main__":
    main()
