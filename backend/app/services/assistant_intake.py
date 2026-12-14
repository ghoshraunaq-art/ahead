import re
from datetime import datetime, time, timedelta, timezone
from typing import Protocol, Sequence

from app.schemas.assistant import AssistantDraftItem, AssistantDraftResponse


_BULLET_PREFIX = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s*")
_PRIORITY = re.compile(r"\b(priority\s*:\s*)?(urgent|high|low)\b", re.IGNORECASE)
_ISO_DATETIME = re.compile(
    r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?\b"
)
_SENTENCE_SPLIT = re.compile(r"(?:\r?\n|;|(?<=[.!?])\s+(?=[A-Z]))+")
_TIME = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", re.IGNORECASE)
_DURATION = re.compile(r"\bfor\s+(\d+(?:\.\d+)?|one|two|three|four)\s*(hours?|hrs?)\b", re.IGNORECASE)
_DAY_NUMBERS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}


class AssistantProvider(Protocol):
    def extract(
        self, message: str, history: Sequence[str] = (),
    ) -> AssistantDraftResponse:
        """Return validated, non-persistent structured suggestions."""


def _parse_due_at(value: str) -> tuple[datetime | None, str | None]:
    match = _ISO_DATETIME.search(value)
    if match is None:
        if re.search(r"\b(today|tomorrow|next week)\b", value, re.IGNORECASE):
            return None, "Please confirm an exact ISO date/time and timezone for this deadline."
        return None, None

    raw = match.group(0).replace(" ", "T")
    if len(raw) == 10:
        return None, "Please confirm the deadline time and timezone."
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        return None, "Please confirm the deadline timezone."
    return parsed.astimezone(timezone.utc), None


def _extract_item(source: str) -> AssistantDraftItem:
    title = _BULLET_PREFIX.sub("", source).strip()
    lowered = title.casefold()
    kind = "routine" if re.search(
        r"\b(every|daily|weekly|routine|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        lowered,
    ) else (
        "event" if re.search(r"\b(meet|meeting|appointment|event|call)\b", lowered) else "task"
    )
    priority_match = _PRIORITY.search(title)
    priority = "normal"
    if priority_match:
        priority = priority_match.group(2).lower()
        title = _PRIORITY.sub("", title).strip(" :-")
    due_at, clarification = _parse_due_at(title)
    title = _ISO_DATETIME.sub("", title).strip(" ,-:")
    if not title:
        title = source.strip()
        clarification = clarification or "Please provide a task title."
    if kind != "routine":
        return AssistantDraftItem(
            kind=kind, title=title[:200], priority=priority, due_at=due_at,
            starts_at=due_at if kind == "event" else None,
            clarification=clarification, source=source.strip(),
        )

    weekdays = _routine_weekdays(lowered)
    time_match = _TIME.search(source)
    start_time = _parse_clock(time_match) if time_match else None
    end_time = None
    duration = _DURATION.search(source)
    if start_time and duration:
        raw_amount = duration.group(1).casefold()
        amount = {"one": 1, "two": 2, "three": 3, "four": 4}.get(raw_amount)
        if amount is None:
            amount = float(raw_amount)
        minutes = int(amount * 60)
        end_time = (datetime.combine(datetime.today(), start_time) + timedelta(minutes=minutes)).time()
    routine_clarification = clarification
    if weekdays is None:
        routine_clarification = routine_clarification or "Which weekdays should this routine repeat on?"
    if start_time is None:
        routine_clarification = routine_clarification or "What start time and timezone should this routine use?"
    title = re.sub(
        r"\b(?:every|daily|weekly|from|to|on|at|for|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        " ", title, flags=re.IGNORECASE,
    )
    title = _TIME.sub(" ", title)
    title = _DURATION.sub(" ", title).strip(" ,:-")
    return AssistantDraftItem(
        kind=kind,
        title=title[:200],
        priority=priority,
        due_at=due_at,
        starts_at=due_at if kind == "event" else None,
        recurrence="recurring",
        clarification=routine_clarification,
        source=source.strip(),
        weekdays=weekdays,
        start_time=start_time,
        end_time=end_time,
        timezone="UTC" if start_time else None,
    )


def _routine_weekdays(value: str) -> list[int] | None:
    found = [_DAY_NUMBERS[name] for name in _DAY_NUMBERS if re.search(rf"\b{name}\b", value)]
    if found:
        if re.search(r"monday\s+(?:to|through|-)\s+friday", value):
            return list(range(5))
        return sorted(set(found))
    if re.search(r"\b(every day|daily)\b", value):
        return list(range(7))
    return None


def _parse_clock(match: re.Match[str]) -> time:
    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    if match.group(3).casefold() == "pm" and hour != 12:
        hour += 12
    if match.group(3).casefold() == "am" and hour == 12:
        hour = 0
    return time(hour, minute)


class DeterministicAssistantProvider:
    def extract(
        self, message: str, history: Sequence[str] = (),
    ) -> AssistantDraftResponse:
        del history
        sources = [part.strip() for part in _SENTENCE_SPLIT.split(message) if part.strip()]
        items = [_extract_item(source) for source in sources]
        clarifications = [
            item.clarification for item in items if item.clarification is not None
        ]
        return AssistantDraftResponse(
            items=items,
            clarifications=clarifications,
            requires_confirmation=bool(items),
        )


def build_assistant_draft(message: str) -> AssistantDraftResponse:
    return DeterministicAssistantProvider().extract(message)
