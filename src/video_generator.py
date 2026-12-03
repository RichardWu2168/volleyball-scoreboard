import os
from pathlib import Path

from break_timeline import BREAK_CARD_SECONDS, edited_time
from set_summary import SetSummary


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

    def build_card_filters(self, summary, heading, *, show_chart=True):
        a, b = summary.final_score
        font = self.font_option()
        our_blue = "0x82aaff"
        opponent_teal = "0x60e2ca"
        filters = ["drawbox=color=0x102033:t=fill"]

        def label(text, y, size, color="white", x="(w-text_w)/2"):
            escaped = self.escape_ffmpeg_text(" ".join(text.splitlines()))
            filters.append(
                f"drawtext=text='{escaped}':expansion=none:{font}"
                f"fontcolor={color}:fontsize='min(h*{size},w*{size}/2)':x='{x}':y=h*{y}"
            )

        def line(x, y, width, height, color):
            filters.append(
                f"drawbox=x=iw*{x:.7f}:y=ih*{y:.7f}:"
                f"w='max(2,iw*{width:.7f})':h='max(2,ih*{height:.7f})':color={color}:t=fill"
            )

        label(heading, .08, .055)
        label(f"{summary.team_a[:22]}  {a}  -  {b}  {summary.team_b[:22]}", .19, .075)
        if not show_chart:
            return ",".join(filters)

        label(f"{summary.team_a[:32]} leads", .33, .04, our_blue)
        label(f"{summary.team_b[:32]} leads", .80, .04, opponent_teal)
        plot_left, plot_width, zero = .12, .70, .58
        line(plot_left, zero, plot_width, .003, "0x7690aa")

        leads = [(time, a - b) for time, (a, b) in summary.scores]
        largest = max(1, max(abs(diff) for _, diff in leads))

        def chart_y(diff):
            return zero - .13 * diff / largest

        def lead_color(diff):
            return our_blue if diff > 0 else opponent_teal if diff < 0 else "white"
        for index, (time, (left, right)) in enumerate(summary.scores):
            end = (
                summary.scores[index + 1][0]
                if index + 1 < len(summary.scores)
                else summary.duration_ms
            )
            diff = left - right
            x = plot_left + plot_width * time / summary.duration_ms
            y = chart_y(diff)
            width = plot_width * (end - time) / summary.duration_ms
            color = lead_color(diff)
            line(x, y, width, .005, color)
            if index:
                old_left, old_right = summary.scores[index - 1][1]
                old_y = chart_y(old_left - old_right)
                line(x, min(y, old_y), .002, abs(y - old_y), color)

        final_diff = leads[-1][1]
        peaks = (
            (max(leads, key=lambda entry: entry[1]), 1, -.045),
            (min(leads, key=lambda entry: entry[1]), -1, .014),
        )
        for (time, diff), sign, offset in peaks:
            if diff * sign > 0 and diff != final_diff:
                x = plot_left + plot_width * time / summary.duration_ms
                label(f"{diff:+d}", chart_y(diff) + offset, .037, lead_color(diff),
                      x=f"max(w*0.08,min(w*0.81-text_w,w*{x:.7f}-text_w/2))")

        endpoint = plot_left + plot_width
        end_y = chart_y(final_diff)
        line(endpoint - .004, end_y - .007, .008, .014, lead_color(final_diff))
        label(f"{final_diff:+d}" if final_diff else "0", end_y - .018, .045,
              lead_color(final_diff), x=f"w*{endpoint + .018:.3f}")

        label("0:00", .89, .035, x="w*0.12")
        label(summary.format_time(summary.duration_ms), .89, .035, x=f"w*{endpoint:.2f}-text_w")
        return ",".join(filters)

    def append_set_card(self, score_filter, summary):
        # Render the card once and repeat that frame after the scored footage.
        card = self.build_card_filters(summary, f"FINAL  /  SET {summary.number}")
        return (
            "[0:v:0]split[match][still];"
            f"[match]{score_filter},setpts=PTS-STARTPTS[scored];"
            f"[still]trim=end_frame=1,setpts=PTS-STARTPTS,{card},"
            f"tpad=stop_mode=clone:stop_duration={SET_CARD_SECONDS}[card];"
            "[scored][card]concat=n=2:v=1:a=0"
        )

    def build_trim_filter(self, score_filter, timeline, edited_scores, duration_ms,
                          cuts, final_summary, *, has_audio):
        # Build the segments in output order. The overlay is generated on source time.
        segments = []
        cursor = 0
        for cut in cuts:
            if cut.start_ms > cursor:
                segments.append((cursor, cut.start_ms, None))
            if cut.card:
                original = [period for period in timeline if period["start_time"] <= cut.start_ms]
                adjusted = edited_scores[:len(original)]
                # The card's plot ends at the cut position on the edited timeline.
                at = max(1, edited_time(cut.start_ms, cuts))
                summary = SetSummary.from_timeline(self.game_data, adjusted, at)
                chart = len(original) > 1
                card = self.build_card_filters(summary, cut.label, show_chart=chart)
                segments.append((None, BREAK_CARD_SECONDS * 1000, card))
            cursor = cut.end_ms
        segments.append((cursor, duration_ms, None))
        if final_summary is not None:
            card = self.build_card_filters(final_summary, f"FINAL  /  SET {final_summary.number}")
            segments.append((None, SET_CARD_SECONDS * 1000, card))

        filters = ["[0:V:0]setpts=PTS-STARTPTS,split[source][card_source]"] if any(
            card is not None for _, _, card in segments
        ) else ["[0:V:0]setpts=PTS-STARTPTS[source]"]
        match_inputs = [f"source{index}" for index, (_, _, card) in enumerate(segments) if card is None]
        card_inputs = [f"card{index}" for index, (_, _, card) in enumerate(segments) if card is not None]
        filters.append(self.split_segments(f"[source]{score_filter}", match_inputs, "split"))
        if card_inputs:
            filters.append(self.split_segments("[card_source]trim=end_frame=1", card_inputs, "split"))
        if has_audio:
            audio_inputs = [name.replace("source", "audio") for name in match_inputs]
            audio = "[0:a:0]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo"
            filters.append(self.split_segments(audio, audio_inputs, "asplit"))

        outputs = []
        for index, (start, end, card) in enumerate(segments):
            if card is None:
                # Let the last source segment run to EOF rather than trusting rounded probe duration.
                trim = f"start={start / 1000:.3f}"
                if end != duration_ms:
                    trim += f":end={end / 1000:.3f}"
                filters.append(f"[source{index}]trim={trim},setpts=PTS-STARTPTS[v{index}]")
                if has_audio:
                    filters.append(f"[audio{index}]atrim={trim},asetpts=PTS-STARTPTS[a{index}]")
            else:
                length = end / 1000
                filters.append(
                    f"[card{index}]setpts=PTS-STARTPTS,{card},"
                    f"tpad=stop_mode=clone:stop_duration={length},trim=duration={length}[v{index}]"
                )
                if has_audio:
                    filters.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={length}[a{index}]")
            outputs.append(f"[v{index}]" + (f"[a{index}]" if has_audio else ""))
        filters.append("".join(outputs) + f"concat=n={len(segments)}:v=1:a={int(has_audio)}[video]"
                       + ("[audio]" if has_audio else ""))
        return ";".join(filters)

    @staticmethod
    def split_segments(source, labels, operation):
        split = f",{operation}={len(labels)}" if len(labels) > 1 else ""
        return source + split + "".join(f"[{label}]" for label in labels)

    def build_ffmpeg_command(
        self,
        output_file,
        filter_file,
        video_quality,
        *,
        nvidia_codec=None,
        bitrate_mbps=None,
        include_set_card=False,
        trim_active=False,
        has_audio=False,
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
        if trim_active:
            audio_args = ["-map", "[video]"]
            if has_audio:
                audio_args.extend(["-map", "[audio]", "-c:a", "aac", "-b:a", "192k"])
        else:
            audio_args = ["-c:a", "copy"]
        return [
            "-nostdin",
            "-y",
            *decoder_args,
            "-i",
            self.game_data.video_file,
            "-/filter_complex" if include_set_card or trim_active else "-/filter:v",
            str(filter_file),
            "-pix_fmt",
            "yuv420p",
            *encoder_args,
            "-metadata",
            f"comment=Volleyball Scoreboard export: {settings}",
            *audio_args,
            "-progress",
            "pipe:1",
            "-nostats",
            output_file
        ]
