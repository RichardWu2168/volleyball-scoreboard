import os
from pathlib import Path


def describe_export_settings(quality, *, nvidia_codec=None, bitrate_mbps=None):
    if nvidia_codec is None:
        return f"CPU H.264 (libx264), CRF {quality}"

    codec = "H.265" if nvidia_codec == "hevc" else "H.264"
    rate = f"CQ {quality}" if bitrate_mbps is None else f"target bitrate {bitrate_mbps} Mbps"
    return f"NVIDIA {codec} ({nvidia_codec}_nvenc), {rate}"


SET_CARD_SECONDS = 6


class VideoGenerator:
    # Builds the scoreboard timeline and FFmpeg overlay filter.

    def __init__(self, game_data):
        self.game_data = game_data

    def build_score_timeline(self, video_duration_ms):
        timeline = []

        current_time = 0
        current_score_a = self.game_data.starting_score_a
        current_score_b = self.game_data.starting_score_b

        for event in sorted(
            self.game_data.events,
            key=lambda event: event["time"]
        ):
            if event["team"] == "START":
                current_score_a = event["score_a"]
                current_score_b = event["score_b"]
                continue

            timeline.append({
                "start_time": current_time,
                "end_time": event["time"],
                "score_a": current_score_a,
                "score_b": current_score_b,
            })

            current_time = event["time"]
            current_score_a = event["score_a"]
            current_score_b = event["score_b"]

        # Last score continues until the end of the video.
        timeline.append({
            "start_time": current_time,
            "end_time": video_duration_ms,
            "score_a": current_score_a,
            "score_b": current_score_b,
        })

        return timeline

    @staticmethod
    def escape_ffmpeg_text(text):
        """Escape text for use in FFmpeg's drawtext filter."""
        text = str(text)

        # Escape drawtext option syntax, then quote it for the filtergraph.
        text = text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
        return text.replace("'", "'\\''")

    def build_ffmpeg_filter(self, timeline):
        filters = []

        team_a_name = self.game_data.team_a_name
        team_b_name = self.game_data.team_b_name

        sets_a = self.game_data.team_a_sets_won
        sets_b = self.game_data.team_b_sets_won
        set_number = sets_a + sets_b + 1

        font_option = self.font_option()

        for i, period in enumerate(timeline):
            text = (
                f"Set {set_number}    "
                f"({sets_a}) {self.escape_ffmpeg_text(team_a_name)}    "
                f"{period['score_a']} - {period['score_b']}    "
                f"{self.escape_ffmpeg_text(team_b_name)} ({sets_b})"
            )

            start = period["start_time"] / 1000

            if i == len(timeline) - 1:
                enable = f"gte(t,{start:.3f})"
            else:
                end = period["end_time"] / 1000
                enable = f"gte(t,{start:.3f})*lt(t,{end:.3f})"

            filters.append(
                "drawtext="
                f"text='{text}':"
                "expansion=none:"
                f"{font_option}"
                "fontcolor=white:"
                "fontsize=72:"
                "box=1:"
                "boxcolor=black@0.6:"
                "boxborderw=20:"
                "x=(w-text_w)/2:"
                "y=h-text_h-30:"
                f"enable='{enable}'"
            )

        return ",".join(filters)

    def font_option(self):
        windows_directory = os.environ.get("SystemRoot")
        if os.name == "nt" and windows_directory:
            font_file = Path(windows_directory) / "Fonts" / "segoeui.ttf"
            if font_file.is_file():
                font_path = self.escape_ffmpeg_text(font_file.as_posix())
                return f"fontfile='{font_path}':"
        return ""

    def append_set_card(self, score_filter, summary):
        a, b = summary.final_score
        font = self.font_option()
        teal = "0x60e2ca"
        blue = "0x9dbbff"
        filters = ["drawbox=color=0x102033:t=fill"]

        def label(text, y, size, color="white", x="(w-text_w)/2"):
            escaped = self.escape_ffmpeg_text(" ".join(text.splitlines()))
            filters.append(
                f"drawtext=text='{escaped}':expansion=none:{font}"
                f"fontcolor={color}:fontsize='min(h*{size},w*{size}/2)':x={x}:y=h*{y}"
            )

        def line(x, y, width, height, color):
            filters.append(
                f"drawbox=x=iw*{x:.7f}:y=ih*{y:.7f}:"
                f"w='max(2,iw*{width:.7f})':h='max(2,ih*{height:.7f})':color={color}:t=fill"
            )

        label(f"FINAL  /  SET {summary.number}", .08, .055)
        label(f"{summary.team_a[:22]}  {a}  -  {b}  {summary.team_b[:22]}", .19, .075)
        label(f"{summary.team_a[:32]} leads", .35, .04, teal)
        label(f"{summary.team_b[:32]} leads", .76, .04, blue)
        line(.12, .58, .76, .003, "0x7690aa")

        largest = max(1, *(abs(a - b) for _, (a, b) in summary.scores))
        for index, (time, (left, right)) in enumerate(summary.scores):
            end = (
                summary.scores[index + 1][0]
                if index + 1 < len(summary.scores)
                else summary.duration_ms
            )
            diff = left - right
            x = .12 + .76 * time / summary.duration_ms
            y = .58 - .145 * diff / largest
            width = .76 * (end - time) / summary.duration_ms
            color = teal if diff > 0 else blue if diff < 0 else "white"
            line(x, y, width, .005, color)
            if index:
                old_left, old_right = summary.scores[index - 1][1]
                old_y = .58 - .145 * (old_left - old_right) / largest
                line(x, min(y, old_y), .002, abs(y - old_y), color)

        label("0:00", .85, .035, x="w*0.12")
        label(summary.format_time(summary.duration_ms), .85, .035, x="w*0.88-text_w")
        # Render the card once and repeat that frame after the scored footage.
        card = ",".join(filters)
        return (
            "[0:v:0]split[match][still];"
            f"[match]{score_filter},setpts=PTS-STARTPTS[scored];"
            f"[still]trim=end_frame=1,setpts=PTS-STARTPTS,{card},"
            f"tpad=stop_mode=clone:stop_duration={SET_CARD_SECONDS}[card];"
            "[scored][card]concat=n=2:v=1:a=0"
        )

    def build_ffmpeg_command(
        self,
        output_file,
        filter_file,
        video_quality,
        *,
        nvidia_codec=None,
        bitrate_mbps=None,
        include_set_card=False,
    ):
        if nvidia_codec:
            # Leave decoded frames in system memory for the drawtext filter.
            decoder_args = ["-hwaccel", "cuda"]
            encoder_args = ["-c:v", f"{nvidia_codec}_nvenc", "-preset", "p4", "-rc", "vbr"]
            if bitrate_mbps is None:
                encoder_args.extend(["-cq", str(video_quality), "-b:v", "0"])
            else:
                encoder_args.extend(["-b:v", f"{bitrate_mbps}M"])
            if nvidia_codec == "hevc":
                encoder_args.extend(["-tag:v", "hvc1"])
        else:
            decoder_args = []
            encoder_args = [
                "-c:v", "libx264", "-preset", "medium", "-crf", str(video_quality),
            ]

        settings = describe_export_settings(
            video_quality, nvidia_codec=nvidia_codec, bitrate_mbps=bitrate_mbps
        )
        return [
            "-nostdin",
            "-y",
            *decoder_args,
            "-i",
            self.game_data.video_file,
            "-/filter_complex" if include_set_card else "-/filter:v",
            str(filter_file),
            "-pix_fmt",
            "yuv420p",
            *encoder_args,
            "-metadata",
            f"comment=Volleyball Scoreboard export: {settings}",
            "-c:a",
            "copy",
            "-progress",
            "pipe:1",
            "-nostats",
            output_file
        ]
