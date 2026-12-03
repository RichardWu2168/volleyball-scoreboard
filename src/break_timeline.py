from dataclasses import dataclass

MIN_BREAK_MS = 10_000
RESUME_BUFFER_MS = 3_000
BREAK_CARD_SECONDS = 5

CATEGORIES = {
    "team_timeout": "Team Timeout",
    "technical_timeout": "Technical Timeout",
    "injury_interruption": "Play Interrupted",
    "other_interruption": "Play Interrupted",
}


@dataclass(frozen=True)
class Cut:
    start_ms: int
    end_ms: int
    label: str
    card: bool

    @property
    def removed_ms(self):
        return self.end_ms - self.start_ms - (BREAK_CARD_SECONDS * 1000 if self.card else 0)


def plan_cuts(game, duration_ms, show_cards):
    """Accept safe intervals and explain the ones left in the footage."""
    cuts = []
    warnings = []
    if not isinstance(game.breaks, list):
        return cuts, ["Break markers were ignored because the breaks field is not a list."]
    candidates = []
    for index, item in enumerate(game.breaks, 1):
        if not isinstance(item, dict):
            warnings.append(f"Break {index} was kept because its marker is invalid.")
            continue
        start, end = item.get("start_ms"), item.get("end_ms")
        if type(start) is not int or type(end) is not int:
            warnings.append(f"Break {index} was kept because a marker is missing or invalid.")
            continue
        if not 0 <= start < end <= duration_ms:
            warnings.append(f"Break {index} was kept because it falls outside the video or ends before it starts.")
            continue
        if end - start < MIN_BREAK_MS:
            continue
        candidates.append((start, end, index, item))

    # Reject all overlapping candidates, including the first one in the group.
    candidates.sort(key=lambda item: (item[0], item[1]))
    groups = []
    for candidate in candidates:
        if groups and candidate[0] < groups[-1][0]:
            furthest_end, group = groups[-1]
            groups[-1] = (max(furthest_end, candidate[1]), group + [candidate])
        else:
            groups.append((candidate[1], [candidate]))

    points = [event["time"] for event in game.events if event["team"] in ("A", "B")]
    for _, group in groups:
        if len(group) > 1:
            labels = ", ".join(str(item[2]) for item in group)
            warnings.append(f"Breaks {labels} were kept because they overlap.")
            continue
        start, end, index, item = group[0]
        cut_end = end - RESUME_BUFFER_MS
        if any(start <= point < cut_end for point in points):
            warnings.append(f"Break {index} was kept because its cut contains a recorded point.")
            continue
        category = item.get("category")
        label = CATEGORIES.get(category, "Play Interrupted") if isinstance(category, str) else "Play Interrupted"
        if category == "team_timeout" and item.get("team") in ("A", "B"):
            name = game.team_a_name if item["team"] == "A" else game.team_b_name
            label = f"Timeout - {name[:30]}"
        cuts.append(Cut(start, cut_end, label, show_cards and item.get("pregame") is not True))
    return cuts, warnings


def edited_time(time_ms, cuts):
    return time_ms - sum(cut.removed_ms for cut in cuts if time_ms >= cut.end_ms)


def edited_timeline(timeline, cuts):
    return [
        dict(period, start_time=edited_time(period["start_time"], cuts))
        for period in timeline
    ]
