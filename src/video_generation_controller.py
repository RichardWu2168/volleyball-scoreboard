import logging

from video_export import VideoExport

logger = logging.getLogger(__name__)

class VideoGenerationController:
    def __init__(
        self,
        media_player,
        video_generator,
        video_progress,
        ffmpeg_controller,
        progress_bar,
        status_label,
        generate_button,
        cancel_button,
    ):
        # Store the objects needed to coordinate video generation.
        self.media_player = media_player
        self.video_generator = video_generator
        self.video_progress = video_progress
        self.ffmpeg_controller = ffmpeg_controller

        # Store the UI elements that reflect generation status.
        self.progress_bar = progress_bar
        self.status_label = status_label
        self.generate_button = generate_button
        self.cancel_button = cancel_button

        # Track the current generation state.
        self.current_output_file = None
        self.export = None
        self.video_duration_seconds = 0
        self.generation_cancelled = False

    def start(
        self, output_file, quality, *, nvidia_codec=None, bitrate_mbps=None,
        include_set_card=False, write_description=False,
        trim_breaks=False, show_break_cards=False,
    ):
        logger.info(
            "Starting video generation. Output: %s, encoder: %s, quality: %s",
            output_file,
            f"{nvidia_codec}_nvenc" if nvidia_codec else "libx264",
            f"{bitrate_mbps} Mbps target" if bitrate_mbps is not None else quality,
        )
        if self.ffmpeg_controller.is_running():
            return False, "FFmpeg is already running."

        # Get the video duration in seconds.
        duration_ms = self.media_player.duration()
        video_duration_seconds = duration_ms / 1000

        if video_duration_seconds <= 0:
            logger.warning(
                "Cannot start video generation: video duration is unavailable."
            )
            return False, (
                "The video duration is not available. "
                "Please wait until the video loads."
            )

        self.current_output_file = output_file
        try:
            self.export = VideoExport(output_file)
            command = self.export.prepare(
                self.video_generator, duration_ms, quality,
                nvidia_codec=nvidia_codec, bitrate_mbps=bitrate_mbps,
                include_set_card=include_set_card, write_description=write_description,
                trim_breaks=trim_breaks, show_break_cards=show_break_cards,
                has_audio=self.media_player.hasAudio() if trim_breaks else False,
            )
        except (OSError, ValueError) as error:
            self.cleanup()
            return False, f"Could not prepare the export: {error}"

        # Reset the generation state.
        self.video_duration_seconds = self.export.duration_seconds
        self.generation_cancelled = False

        # Reset the progress tracking state.
        self.video_progress.reset()
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("Generating video: 0%")
        self.progress_bar.setVisible(True)
        self.status_label.setText("Status: Generating video...")

        # Start the elapsed-time timer.
        self.video_progress.start()

        # Update the generation buttons.
        self.generate_button.setEnabled(False)
        self.cancel_button.setEnabled(True)

        # Start FFmpeg asynchronously.
        started = self.ffmpeg_controller.start(command)

        if not started:
            self.cleanup()
            logger.warning(
                "Video generation was not started because FFmpeg is already running."
            )
            self.video_progress.stop_timer()
            self.generate_button.setEnabled(True)
            self.cancel_button.setEnabled(False)
            self.status_label.setText(
                "Status: Video generation failed"
            )
            self.progress_bar.setFormat("Generation failed")

            return False, "FFmpeg is already running."

        return True, None

    def publish_output(self):
        return self.export.publish(overwrite=True)

    def cleanup(self):
        if self.export is not None:
            self.export.cleanup()
            self.export = None
