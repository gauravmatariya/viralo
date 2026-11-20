# Viralo Studio

Viralo is a personal clip editor for mobile and desktop browsers. Open [Viralo Studio](https://viralo-personal-studio.vercel.app/) and paste a public video link or choose a video file. The hosted studio starts a private Vercel Sandbox with FFmpeg and Whisper on demand. Visitors can start without an account or subscription.

## Open your studio online

Keep the tab open until a file upload finishes. Each new cloud project has one hour from the start of its import to download the finished clips, including processing time. The studio shows the deadline before export. A server-side check closes access at expiry, and a scheduled cleanup removes the project's files even if the browser is closed. Projects created before this policy keep their original terms. The browser stores a random workspace key, and clearing site data loses that browser's access. Processing is subject to the owner's Vercel Hobby quotas and a 45-minute session limit.

Paste a YouTube video or a Mix link containing a video ID. If YouTube asks the cloud server to sign in, the project waits for a source. In that project, choose **Choose original video** for a device file or **Use a file link** for a downloadable HTTPS video, a shared Google Drive file, or a Dropbox file. The replacement keeps the project's ID and editing preferences. Sharing permissions must allow download.

## Run locally on Windows

Double-click **Start Viralo.cmd** and open **http://127.0.0.1:8766/**. Keep the local engine running while a project processes. You can close a browser tab and reopen the studio to find your projects.

Paste a supported public YouTube, Instagram, Twitch or other platform video URL into Overview, or choose **Upload video**. A pasted link starts a project automatically. Direct video file URLs require a host that allows browser downloads. Some social platforms restrict automated access or require sign-in. Upload a copy of the source file when this occurs.

## Make and export clips

Editing presets include a resolution ceiling from 480p through 2160p. Selecting 4K for a 1080p source produces a 1080p-class export in the selected aspect ratio. The 720p default favors speed. Automatic framing follows concentrated motion or preserves the full picture. Clean, punch and cinema styles control subtitle presentation.

When Groq is configured, the hosted studio sends audio chunks to Groq for transcription. It sends the clip transcript and source title to Groq to choose a caption style and backing track and draft the title, description and tags. When Groq is unavailable, the workspace uses faster-whisper and Qwen2.5-1.5B-Instruct when installed. The editor also checks Google Trends in India for topics that match the clip. Clip review shows the rendered resolution and the source of its post copy.

**Fast link analysis** uses YouTube replay peaks on eligible long recordings. It downloads distinct sections concurrently and inspects their audio, speech and visuals before rendering. The transcript and highlight scores cover those sections. Source timestamps reference the original video. Choose **Full video** in Editing presets for complete coverage. A topic search, missing replay data or an unsupported section download also uses full-video analysis.

1. Open **Editing presets** to set the maximum number of highlights, target length, language, aspect ratio, background music and captions. Optional topic keywords help rank moments.
2. Import the source. The engine uses speech recognition, audio energy, visual changes and dialogue cues to select distinct moments. The source length and requested duration determine how many clips fit.
3. In **My projects**, review each highlight, its score and the selection reason. Scores compare moments in the source. Captions depend on audible speech.
4. Choose **Download project ZIP** to save all clips, original post copy, subtitle files and the available full transcript together. You can also export individual MP4 files, SRT subtitles and post text. Edit titles, descriptions and tags in the clip editor. **Trim and reframe** exports another cut from the rendered clip. Added music mixes with the existing audio.

FFmpeg renders H.264 MP4 files. The browser editor uses its available recording codec for secondary edits. The three six-second sample projects contain original animated stills for trying the controls.

## Data and setup

Generated videos and project records live in `.viralo`. Preferences and edits to post copy are stored in the current browser profile. Original inputs and generated projects use local disk space. The service binds to the loopback interface.

The installed environment is in `.venv`. Local speech recognition uses multilingual Whisper Tiny in `models/whisper-tiny`. Uploaded files can be processed offline after installation. Link imports need internet access. The launcher can install missing Python packages on another Windows PC with Python 3.12. Copy the model directory as well, and install Node.js for supported YouTube extraction. To start the server directly, run `.venv\Scripts\python.exe local_engine.py`.

## Research and feature scope

The design follows the source-to-multiple-clips workflow, clip scoring, automatic captions, format presets and manual review shown by [OpusClip](https://www.opus.pro/) and [ScaleReach](https://www.scalereach.ai/). The local implementation adds synthesized backing music, offline speech recognition and editable post copy.

Platform scheduling, connected social accounts, generative B-roll and tracked subject reframing are outside this build. Reframing uses the configured aspect ratio. The highlight ranker combines measured signals and transcript cues. Post copy is extracted from the transcript and source title.

Media import uses [yt-dlp](https://github.com/yt-dlp/yt-dlp), transcription uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper), and video rendering uses [FFmpeg](https://ffmpeg.org/).



