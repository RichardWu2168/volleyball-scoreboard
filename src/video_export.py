import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from set_summary import SetSummary
from video_generator import describe_export_settings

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

    def prepare(
        self, generator, duration_ms, quality, *, nvidia_codec=None, bitrate_mbps=None,
        include_set_card=False, write_description=False,
    ):
        timeline = generator.build_score_timeline(duration_ms)
        score_filter = generator.build_ffmpeg_filter(timeline)
        if include_set_card or write_description:
            summary = SetSummary.from_timeline(generator.game_data, timeline, duration_ms)
            if include_set_card:
                score_filter = generator.append_set_card(score_filter, summary)
            if write_description:
                self.description_summary = summary
        self.filter_file.write_text(score_filter, encoding="utf-8")
        settings = describe_export_settings(
            quality, nvidia_codec=nvidia_codec, bitrate_mbps=bitrate_mbps
        )
        logger.info("Export settings for %s: %s", self.destination, settings)
        return generator.build_ffmpeg_command(
            str(self.video_file), self.filter_file, quality,
            nvidia_codec=nvidia_codec, bitrate_mbps=bitrate_mbps,
            include_set_card=include_set_card,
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
        return self.write_description_files()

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
