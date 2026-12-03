import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from break_timeline import edited_timeline, plan_cuts
from set_summary import SetSummary
from video_generator import SET_CARD_SECONDS, describe_export_settings

logger = logging.getLogger(__name__)


class VideoExport:
    """Stage FFmpeg files on the destination volume until the export succeeds."""

    def __init__(self, output_file):
        self.destination = Path(output_file)
        self.directory = TemporaryDirectory(
            prefix=".volleyball-scoreboard-", dir=self.destination.absolute().parent
        )
        work_directory = Path(self.directory.name)
        self.filter_file = work_directory / "scoreboard.filter"
        self.video_file = work_directory / "scored.mp4"
        self.description_summary = None
        self.break_report = ""
        self.duration_seconds = 0

    def prepare(
        self, generator, duration_ms, quality, *, nvidia_codec=None, bitrate_mbps=None,
        include_set_card=False, write_description=False, trim_breaks=False,
        show_break_cards=False, has_audio=False,
    ):
        game = generator.game_data
        timeline = generator.build_score_timeline(duration_ms)
        cuts, warnings = plan_cuts(game, duration_ms, show_break_cards) if trim_breaks else ([], [])
        edited_duration = duration_ms - sum(cut.removed_ms for cut in cuts)
        self.duration_seconds = edited_duration / 1000 + (SET_CARD_SECONDS if include_set_card else 0)
        count_report = f"{len(cuts)} break(s) trimmed." if trim_breaks and game.breaks else ""
        self.break_report = " ".join(filter(None, [count_report, *warnings]))
        if self.break_report:
            logger.info("Breaks for %s: %s", self.destination, self.break_report)

        scores = edited_timeline(timeline, cuts)
        summary = SetSummary.from_timeline(game, scores, edited_duration)
        score_filter = generator.build_ffmpeg_filter(timeline)
        if cuts:
            score_filter = generator.build_trim_filter(
                score_filter, timeline, scores, duration_ms, cuts,
                summary if include_set_card else None, has_audio=has_audio,
            )
        elif include_set_card:
            score_filter = generator.append_set_card(score_filter, summary)
        self.description_summary = summary if write_description else None
        self.filter_file.write_text(score_filter, encoding="utf-8")
        settings = describe_export_settings(
            quality, nvidia_codec=nvidia_codec, bitrate_mbps=bitrate_mbps
        )
        logger.info("Export settings for %s: %s", self.destination, settings)
        return generator.build_ffmpeg_command(
            str(self.video_file), self.filter_file, quality,
            nvidia_codec=nvidia_codec, bitrate_mbps=bitrate_mbps,
            include_set_card=include_set_card, trim_active=bool(cuts), has_audio=has_audio,
        )

    def publish(self, *, overwrite):
        if self.video_file.stat().st_size == 0:
            raise OSError("FFmpeg produced an empty video file.")
        if overwrite:
            self.video_file.replace(self.destination)
        elif os.name == "nt":
            # On Windows rename fails if another process created the destination.
            self.video_file.rename(self.destination)
        else:
            # A hard link also fails atomically if the destination exists.
            os.link(self.video_file, self.destination)
        return " ".join(filter(None, [self.break_report, self.write_description_files()]))

    def write_description_files(self):
        summary = self.description_summary
        if summary is None:
            return ""

        checkpoints = summary.lead_chart_text()
        files = {
            self.destination.with_suffix(".txt"): summary.youtube_description(checkpoints),
            self.destination.with_suffix(".summary.json"): json.dumps({
                "team_a_name": summary.team_a,
                "team_b_name": summary.team_b,
                "set_number": summary.number,
                "final_score": list(summary.final_score),
                "lead_chart_text": checkpoints,
            }, ensure_ascii=False, indent=2) + "\n",
        }
        warnings = []
        for path, text in files.items():
            try:
                with path.open("x", encoding="utf-8") as file:
                    file.write(text)
            except FileExistsError:
                warnings.append(f"{path.name} already exists and was kept.")
            except OSError:
                logger.exception("Could not save export summary file: %s", path)
                warnings.append(f"Could not save {path.name}.")
        return " ".join(warnings)

    def cleanup(self):
        try:
            self.directory.cleanup()
        except OSError:
            logger.exception("Could not clean up temporary export files.")
