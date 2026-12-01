from dataclasses import dataclass


@dataclass
class SetSummary:
    team_a: str
    team_b: str
    number: int
    duration_ms: int
    scores: list

    @classmethod
    def from_timeline(cls, game, timeline, duration_ms):
        scores = {}
        for period in timeline:
            if period["start_time"] <= duration_ms:
                scores[period["start_time"]] = (period["score_a"], period["score_b"])
        return cls(
            game.team_a_name, game.team_b_name,
            game.team_a_sets_won + game.team_b_sets_won + 1,
            duration_ms, list(scores.items()),
        )

    @property
    def final_score(self):
        return self.scores[-1][1]

    def lead_chart_text(self):
        checkpoints = []
        previous_leader = 0
        for time_ms, (a, b) in self.scores[:-1]:
            leader = (a > b) - (b > a)
            if leader != previous_leader:
                team = self.team_a if leader == 1 else self.team_b
                score = f"{a}\u2013{b}"
                text = f"{team} lead {score} (+{abs(a - b)})" if leader else f"Tied {score}"
                checkpoints.append((time_ms, text))
            previous_leader = leader
        time_ms, (a, b) = self.scores[-1]
        checkpoints.append((time_ms, f"Final: {self.team_a} {a}\u2013{b} {self.team_b}"))
        return [f"{self.format_time(time_ms)} \u2014 {text}" for time_ms, text in checkpoints[-8:]]

    def format_time(self, time_ms):
        hours, remainder = divmod(time_ms // 1000, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"

    def youtube_description(self, checkpoints):
        a, b = self.final_score
        return (
            f"{self.team_a} vs. {self.team_b} | Set {self.number}\n\n"
            f"Final set score: {self.team_a} {a}\u2013{b} {self.team_b}\n\n"
            "Score timeline\n" + "\n".join(checkpoints) + "\n"
        )
