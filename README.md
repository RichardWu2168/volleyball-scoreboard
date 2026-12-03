# Volleyball Scoreboard

A Windows desktop application for adding an accurate score timeline to recorded volleyball game videos.

## Run on Windows

Version 1.3.0 is a source-code release. Follow [Run from Source](#run-from-source) to set up Python and launch the application. Video exports require FFmpeg on your Windows PATH. See [Installing FFmpeg on Windows](#installing-ffmpeg-on-windows).

## Problem

Volleyball games are often recorded on an action camera and uploaded to YouTube for players, coaches, and parents to review. However, the recorded video usually does not contain the game score.

Without a score displayed on the video, it can be difficult to determine the game situation when reviewing a particular rally or play.

This application allows users to record scores while reviewing a video and then automatically overlay the correct score onto a generated video.

## Goals

The application is designed to allow users to:

1. Open a recorded volleyball game video.
2. Play, pause, seek, rewind, and fast-forward through the video.
3. Manually record a score change while watching the video.
4. Automatically capture the video timestamp when a score change is recorded.
5. Maintain the score for both teams throughout the game.
6. Review, edit, and remove previously recorded score events.
7. Save the score timeline and reopen it later.
8. Generate a new video with the current score displayed on the screen.
9. Preserve the original video file without modification during video generation.

## Application

![Volleyball Scoreboard](screenshots/scoreboard.png)

## Scoreboard Overlay

Example of a generated volleyball video with the score displayed on the video.

![Example of scored video](screenshots/scored-video.png)

## Basic Workflow

### 1. Open Video

The user selects a recorded video file, such as an MP4 file from an action camera.

The application displays the video and provides playback controls for reviewing the game.

### 2. Record Scores

While watching the video, the user clicks a button whenever a team wins a point.

For example:

```text
Team A +1
Team B +1
```

The application records the video timestamp and the resulting score.

Example:

```text
00:13:04.250    Team A    13 - 12
00:13:27.800    Team B    13 - 13
00:13:51.420    Team A    14 - 13
```

The score timeline is based on the video's playback position, allowing the score to be displayed at the corresponding time during video generation.

### 3. Review Score Events

The recorded events are displayed in a timeline so the user can review and correct the scoring history.

The application currently supports:

* Adding a score event for either team
* Selecting a recorded event
* Deleting a selected event
* Undoing scoring events added during the current session
* Editing the timestamp of a recorded event
* Recalculating scores after an event is edited or deleted
* Changing team names
* Configuring the starting score before scoring begins
* Tracking the number of sets won by each team

### 4. Save Game Data

The score timeline is saved separately from the video in JSON format.

The saved game data contains:

* Video file information
* Team names
* Starting scores
* Sets won
* Timestamped scoring events
* The team associated with each scoring event
* Resulting scores after each event

When a saved game is opened, the application validates the game data before loading it.

If the original video file is no longer available, the saved game can still be opened. The scoring information and event history are preserved, and the user can select a replacement video without losing the recorded scores.

### 5. Generate Scored Video

After the score timeline is complete, the user can generate a new video.

The application uses the recorded timestamps to determine which score should be displayed at each point in the video.

For example:

```text
00:00:00 - 00:13:04    12 - 12
00:13:04 - 00:13:27    13 - 12
00:13:27 - 00:13:51    13 - 13
00:13:51 - ...         14 - 13
```

The scoreboard displays both team names and their current scores. FFmpeg renders the overlay onto the video and copies the audio track it selects without re-encoding. If that audio codec is incompatible with MP4, generation fails.

Select **Export Encoder** and **Video Quality** before generation. The default is **NVIDIA GPU (H.265)** with **High Quality (CQ 18)**. **CPU** uses x264 with CRF. **NVIDIA GPU (H.264)** and **NVIDIA GPU (H.265)** use CUDA decoding on supported inputs and NVENC encoding. Both use CQ by default. Select **Target Bitrate** to use an average video bitrate instead of CQ. The starting targets are 55 Mbps for H.264 and 40 Mbps for H.265. Actual file size also depends on duration and audio bitrate. The scoreboard overlay still runs on the CPU. NVIDIA mode requires a compatible GPU, driver, and FFmpeg build. If a source or system cannot use NVIDIA mode, select CPU and retry. CQ and CRF use different quality controls, and GPU output may be substantially larger. The application also displays generation progress and elapsed time and allows the user to cancel an ongoing operation.

Choose an output path different from the source video. The app writes the new video to the chosen path after generation succeeds. Cancelling an export preserves any existing file at the destination.

Enable **Include Final Set Card** to append a six-second card with the final set score and a chart of which team led over time. Enable **Write Summary Files** to save a plain-text description and a separate summary JSON beside the MP4. The summary JSON includes the timestamped checkpoints in the lead_chart_text field. Both options are also available in the batch window. Existing summary files are kept, so move them out of the output folder before regenerating them.

**Trim Breaks** optionally removes breaks recorded by Volley Keeper. Breaks under 10 seconds are kept, and three seconds before each recorded restart are preserved. Missing, overlapping, or invalid intervals and cuts containing a scoring event stay in the video and are reported. **Show Break Cards** adds a five-second score and lead chart to each cut made during play. Pre-game cuts have no card. Trimmed exports re-encode the first audio track as stereo AAC. Summary timestamps and the final lead chart follow the edited video.

### 6. Batch Generate Videos

Use **Batch Generate Videos** to export several saved games unattended. The batch uses the encoder and the quality preset or bitrate target selected in the main window when you start it. The batch window shows the active setting as **Video Quality** or **Target Bitrate**.

1. In the batch window, click **Add JSON Files…**. Use **Ctrl+click** to pick individual files or **Shift+click** to pick a range. Use **Add JSON Files…** again to add files from another folder.
2. Review the queue. The app uses the source video stored in each JSON file. When opening a saved game or running a batch, a filename or relative video path is resolved from the JSON file's folder. Each output has the JSON file's name and an `.mp4` extension. The output folder defaults to the first selected JSON file's folder. Use **Choose Output Folder…** to change it.
3. Click **Start Batch**. The app exports one video at a time, keeps Windows awake, and records results in the same window. It skips invalid games, missing videos, duplicate output names, and any output path that matches a source video in the batch. Existing outputs are skipped unless you select **Overwrite existing outputs**.
4. Review the completed, failed, skipped, and cancelled counts and the status of each file. Completed rows show the export time when available. **Cancel Batch** stops the active export and leaves previously completed files in place. After a failure or cancellation, click **Restart Batch** to check the same queue and retry eligible files. Keep **Overwrite existing outputs** unchecked to skip files already completed.

Batch export requires `ffmpeg.exe` on `PATH`. It can also use `ffprobe.exe` to read video metadata when available, and falls back to FFmpeg if FFprobe cannot run. The game open in the main window stays open while the batch runs.

## Troubleshooting and Logs

Single and batch exports record the destination, encoder, and selected CQ, CRF, or bitrate target in the application log. The finished MP4 also stores the encoder and rate setting in its comment metadata. To read that comment, run:

```powershell
ffprobe -v error -show_entries format_tags=comment -of default=noprint_wrappers=1 "scored-video.mp4"
```

The application writes log messages to help diagnose errors and troubleshoot problems.

The log file is located at:

```text
%LOCALAPPDATA%\VolleyballScoreboard\logs\volleyball_scoreboard.log
```

### How to Find the Log File

Click **Open Log Folder** in the main window to open the folder directly.

1. Press `Win + R` to open the Windows Run dialog.
2. Enter `%LOCALAPPDATA%\VolleyballScoreboard\logs`.
3. Press Enter.
4. Open `volleyball_scoreboard.log` with a text editor, such as Notepad or Notepad++.

If you encounter a problem, check the log file for error messages. When reporting an issue, you can include the log file to help with troubleshooting.

## Installing FFmpeg on Windows

**FFmpeg is required for generating videos with scoreboard overlays.** It is not required for ordinary video playback within the application.

### 1. Download FFmpeg

Download a Windows build of FFmpeg from a trusted source.

### 2. Extract the Files

Extract the downloaded archive to a folder on your computer.

For example:

```text
C:\FFmpeg\
```

The FFmpeg executable should be located inside the `bin` subfolder:

```text
C:\FFmpeg\bin\ffmpeg.exe
```

The actual folder may differ depending on the build you download.

### 3. Add FFmpeg to PATH

Add the folder containing `ffmpeg.exe` to your Windows user or system `PATH` environment variable.

For the example above, add:

```text
C:\FFmpeg\bin
```

Do not add the path to `ffmpeg.exe` itself; add the folder containing the executable.

After updating `PATH`, open a new PowerShell window.

### 4. Verify the Installation

Run:

```powershell
ffmpeg -version
```

If FFmpeg is installed and configured correctly, the command displays version information.

If Windows reports that `ffmpeg` is not recognized, check the installation directory and your `PATH` configuration.

**Important:** Make sure `ffmpeg.exe` is accessible through `PATH` before launching the application if you intend to generate videos.

## Functional Requirements

### Video Playback

* Open a video file
* Play and pause
* Seek to a specific position
* Rewind and fast-forward
* Display the current video time and total duration

### Score Management

* Support two teams
* Configure team names
* Configure starting scores before scoring begins
* Add one point to either team
* Display the current score
* Record the video timestamp for each score change
* Display scoring events in a timeline
* Select a recorded score event
* Undo scoring events added during the current session
* Delete a selected score event
* Edit the timestamp of a recorded score event
* Recalculate scores after event changes
* Track sets won by each team

### Project Management

* Create a new game
* Save game data in JSON format
* Open an existing saved game
* Associate a saved game with a video file
* Validate saved game data before loading it
* Open a saved game even when its original video file is missing
* Select a replacement video without clearing the saved scoring events
* Keep score data separate from the video file

### Video Generation and Scoreboard Overlay

* Generate a new video containing a scoreboard overlay
* Display both team names and their current scores
* Update the displayed score according to the video timestamp
* Copy the selected audio track when its codec is compatible with MP4
* Select the output video quality
* Display video-generation progress
* Display elapsed generation time
* Cancel video generation
* Use FFmpeg for video processing

## Non-Functional Requirements

* Windows desktop application
* Simple and easy-to-use interface
* Works offline, with FFmpeg available locally
* Score recording should be fast enough to use while reviewing a game
* Support long video files, subject to available system resources and video format
* Validate saved game data and report invalid data
* Handle video-processing errors and cancellation
* Keep the original video separate from the generated output by using a different output path

## Technology

The current implementation uses:

* **Python** — Application programming language
* **PySide6** — Desktop GUI framework
* **FFmpeg** — Video processing and scoreboard overlay
* **JSON** — Game and score data storage
* **PyInstaller** — Packaging the application for Windows

Technology choices may evolve as the project develops.

## Project Structure

```text
volleyball-scoreboard/
├── src/
│   ├── app_logging.py
│   ├── batch_video_dialog.py
│   ├── ffmpeg_controller.py
│   ├── game.py
│   ├── main.py
│   ├── project.py
│   ├── scoreboard.py
│   ├── video_controller.py
│   ├── video_export.py
│   ├── video_generation_controller.py
│   ├── video_generator.py
│   └── video_progress.py
├── examples/
│   └── sample_game.json
├── screenshots/
│   ├── scoreboard.png
│   └── scored-video.png
├── Volleyball.ico
├── Volleyball.png
├── VolleyballScoreboard.spec
├── .gitignore
├── LICENSE
├── README.md
└── requirements.txt
```

The `.venv/`, `build/`, and `dist/` directories are used for local development and packaging. They are not required in the source repository.

## Run from Source

Use these steps to run Volleyball Scoreboard on Windows.

### Prerequisites

* Windows
* Python
* Git, if cloning the repository
* FFmpeg, if exporting videos

### 1. Clone the Repository

```powershell
git clone https://github.com/RichardWu2168/volleyball-scoreboard.git
cd volleyball-scoreboard
```

### 2. Create a Virtual Environment

```powershell
python -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 4. Install FFmpeg for Video Export

Before launching the app for single or batch exports, follow [Installing FFmpeg on Windows](#installing-ffmpeg-on-windows). Open a new PowerShell window after updating PATH and run the following to verify the installation:

```powershell
ffmpeg -version
```

For playback and score editing only, you can skip this step.

### 5. Run the Application

If you opened a new PowerShell window, return to the project folder and activate the virtual environment again.

```powershell
python src/main.py
```

## Optional Local Windows Build

Developers can build a local executable with PyInstaller.

### 1. Install PyInstaller

Activate the project's virtual environment and run:

```powershell
python -m pip install pyinstaller
```

### 2. Build the Application

From the project root, activate your virtual environment and run:

```powershell
python -m PyInstaller --noconfirm --clean VolleyballScoreboard.spec
```

PyInstaller creates:

* `build/` — Temporary build files.
* `dist/VolleyballScoreboard/` — The packaged Windows application.

The `.spec` file configures the build, including the application icon and image resource.

### 3. Test the Local Build

Run the executable in the build output folder. Windows Smart App Control may block unsigned local builds.

Test video playback, score recording, saving and loading games, and single and batch exports.

## Future Improvements

The following features are outside the current version but may be considered later:

* More advanced editing of scoring events, including changing the team or score associated with an event
* Multiple sets with automatic set transitions and set-specific scoring
* Configurable scoreboard position
* Scoreboard themes and styling
* Keyboard shortcuts for playback and score entry
* Export score data to CSV
* Generate YouTube chapters
* Volleyball-specific statistics
* Player information and jersey numbers
* Rally and rotation tracking
* Automatic rally detection using computer vision or AI
* Player recognition
* Automatic score recognition from the original video

## Initial Scope

The first version is intentionally simple:

**Manual score entry + video playback + score timeline + FFmpeg video overlay.**

AI and automatic score recognition are not part of Version 1.

## Status

**Version 1.3.0**

Version 1.3.0 adds unattended batch exports and NVIDIA GPU encoding with H.264 or H.265. Batch exports show elapsed time and let you retry failed or cancelled jobs.

### Current Features

* Video playback and manual score recording.
* Timestamped score events with editing and deletion.
* Saving and loading game data in JSON format.
* Validation of saved game data before loading.
* Recovery of saved games when the original video is missing.
* Selection of a replacement video without losing saved scoring events.
* Scoreboard overlays showing team names and scores.
* Video quality selection, generation progress, and elapsed-time display.
* Video generation cancellation.
* Improved handling and reporting of video-generation errors.
* Application logging to help diagnose errors and troubleshoot problems.
* Prevention of Windows system sleep during video generation.

For release notes and source archives, visit the [GitHub Releases page](https://github.com/RichardWu2168/volleyball-scoreboard/releases).

Future improvements may include more advanced scoring-event editing, automatic set transitions, keyboard shortcuts, and volleyball statistics.

