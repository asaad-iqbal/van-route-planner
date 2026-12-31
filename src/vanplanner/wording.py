"""Turning times and rules into plain sentences."""

from __future__ import annotations

from .model import MINUTE, clock
from .question import Question
from .verdicts import VanReason


def minutes(seconds: int) -> str:
    n = -(-seconds // MINUTE)
    return f"{n} minute{'' if n == 1 else 's'}"


def round_up(seconds: int) -> int:
    """Up to a whole minute."""
    return -(-seconds // MINUTE) * MINUTE


def listed(parts: list[str]) -> str:
    if len(parts) < 2:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def span_words(start: int | None, end: int | None) -> str:
    if start is None or end is None:
        return "when it could come"
    return f"from {clock(start // MINUTE * MINUTE)} to {clock(round_up(end))}"


def cause(case: Question, vans: tuple[VanReason, ...], unable: list[bool]) -> str:
    problem, rider = case.problem, case.problem.riders[case.r]
    if not vans:
        return "there are no vans"
    able = [reason for reason, out in zip(vans, unable, strict=True) if not out]
    if not able:
        return _cause_when_empty(case, vans)

    names = [problem.van(reason.van).name for reason in able]
    chairs_only = rider.wheelchair and all(
        reason.rule == "no wheelchair place"
        for reason, out in zip(vans, unable, strict=True)
        if out
    )
    if len(able) == 1:
        subject = names[0]
        if chairs_only and len(vans) > 1:
            subject = f"{names[0]}, the only van with a wheelchair place,"
    elif len(able) == len(vans):
        subject = "every van"
    elif chairs_only:
        subject = "every van with a wheelchair place"
    else:
        subject = "every van that could make the trip"

    rules = {reason.rule for reason in able}
    starts = [reason.start for reason in able if reason.start is not None]
    ends = [reason.end for reason in able if reason.end is not None]
    span = span_words(min(starts, default=None), max(ends, default=None))
    # "Every van is full from A to B" is only true when each of them is, all that time.
    alike = len({reason.text for reason in able}) == 1
    between = span.replace("from ", "between ").replace(" to ", " and ")
    if rules == {"full"}:
        if alike:
            return f"{subject} is {able[0].text}"
        return f"{subject} fills up {between}"
    if rules == {"wheelchair taken"}:
        if len(able) == 1:
            only = ", the only one," if chairs_only and len(vans) > 1 else ""
            taken = able[0].text.removeprefix("wheelchair place taken ")
            return f"the wheelchair place in {names[0]}{only} is taken {taken}"
        if alike:
            return f"every wheelchair place is taken {span}"
        return f"every wheelchair place is in use for part of the time {between}"
    if rules == {"busy"}:
        return f"{subject} is busy with other riders then"
    if rules == {"shift over"}:
        return f"{subject} would have to work outside its shift"
    if rules == {"others late"}:
        harmed = sorted({problem.rider(i).name for reason in able for i in reason.riders})
        if len(able) == 1:
            return f"taking {rider.name} would make {listed(harmed)} late in {names[0]}"
        return f"taking {rider.name} would let down a booked rider in {subject}"

    parts = []
    for reason, name in zip(able, names, strict=True):
        if reason.rule == "others late":
            harmed = [problem.rider(i).name for i in reason.riders]
            parts.append(f"{name} would make {listed(harmed)} late")
        elif reason.rule == "busy":
            parts.append(f"{name} is busy then")
        elif reason.rule == "wheelchair taken":
            parts.append(f"{name} has its wheelchair place taken")
        elif reason.rule == "shift over":
            parts.append(f"{name} would work past its shift")
        else:
            parts.append(f"{name} is {reason.rule}")
    if len(parts) > 3:
        return f"{subject} is either full or busy then"
    return listed(parts)


def _cause_when_empty(case: Question, vans: tuple[VanReason, ...]) -> str:
    """No van could make the trip even when empty."""
    problem, rider = case.problem, case.problem.riders[case.r]
    direct = case.inst.travel[rider.pickup][rider.dropoff]
    rules = {reason.rule for reason in vans}
    if rules == {"no wheelchair place"}:
        return "no van has a wheelchair place"
    if rules == {"too few seats"}:
        return f"no van has {rider.seats} seats"
    if direct > rider.max_ride:
        return (
            f"the direct drive takes {minutes(direct)}, longer than the "
            f"{minutes(rider.max_ride)} accepted on board"
        )
    soonest = rider.earliest + problem.boarding.seconds(rider) + direct
    if soonest > rider.arrive_by:
        return f"even going straight, the trip cannot end before {clock(round_up(soonest))}"
    subject = "no van"
    if rider.wheelchair and "no wheelchair place" in rules:
        subject = "no van with a wheelchair place"
    elif "too few seats" in rules:
        subject = "no van with enough seats"
    rules -= {"no wheelchair place", "too few seats"}
    if rules == {"cannot reach"}:
        return f"{subject} can reach the pickup by {clock(rider.latest)}"
    if rules == {"outside shift"}:
        return f"{subject} can make this trip inside its shift"
    return f"{subject} can make this trip in time"
