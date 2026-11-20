# Viralo Studio

Viralo makes reels on a 64-bit Windows PC. Download the [Windows ZIP](https://viralo-personal-studio.vercel.app/downloads/viralo-windows.zip), extract it and open **Start Viralo.cmd**. The first launch installs its runtime and caption model. The public site also provides access to previous cloud exports from the browser that created them.

## Run locally on Windows

Double-click **Start Viralo.cmd** and open **http://127.0.0.1:8766/**. Keep the local engine running while a project processes. Save new clips within one hour of starting the import. An expired project is removed while the engine is running or when you next launch it.

Paste a supported public YouTube, Instagram, Twitch or other platform video URL into Overview, or choose **Upload video**. A pasted link starts a project automatically. Direct video file URLs require a host that allows browser downloads. Some social platforms restrict automated access or require sign-in. Upload a copy of the source file when this occurs.

## Make and export clips

Editing presets include a resolution ceiling from 480p through 2160p. Selecting 4K for a 1080p source produces a 1080p-class export in the selected aspect ratio. The 720p default favors speed. Automatic framing follows concentrated motion or preserves the full picture. Clean, punch and cinema styles control subtitle presentation.

If your Windows account has a GROQ_API_KEY, the desktop engine sends audio chunks to Groq for transcription. It sends the clip transcript and source title to Groq to choose a caption style and backing track and draft the title, description and tags. When Groq is unavailable, the workspace uses faster-whisper and Qwen2.5-1.5B-Instruct when installed. The editor also checks Google Trends in India for topics that match the clip. Clip review shows the rendered resolution and the source of its post copy.

**Fast link analysis** uses YouTube replay peaks on eligible long recordings. It downloads distinct sections concurrently and inspects their audio, speech and visuals before rendering. The transcript and highlight scores cover those sections. Source timestamps reference the original video. Choose **Full video** in Editing presets for complete coverage. A topic search, missing replay data or an unsupported section download also uses full-video analysis.

1. Open **Editing presets** to set the maximum number of highlights, target length, language, aspect ratio, background music and captions. Optional topic keywords help rank moments.
2. Import the source. The engine uses speech recognition, audio energy, visual changes and dialogue cues to select distinct moments. The source length and requested duration determine how many clips fit.
3. In **My projects**, review each highlight, its score and the selection reason. Scores compare moments in the source. Captions depend on audible speech.
4. Choose **Download project ZIP** to save all clips, original post copy, subtitle files and the available full transcript together. You can also export individual MP4 files, SRT subtitles and post text. Edit titles, descriptions and tags in the clip editor. **Trim and reframe** exports another cut from the rendered clip. Added music mixes with the existing audio.

For a multi-hour recording on this computer, choose **Open file on this PC**. Fast mode scans local recordings of one hour or longer in 15-minute blocks and compares candidates spread across the timeline. Groq ranks shortlisted excerpts when configured, with local ranking available offline. Project details show how much was analyzed. A quiet conversation can be missed during a fast scan. Use Full video for a complete transcript.

The Windows editor exports H.264 MP4 for both initial clips and trim edits. Automatic portrait framing follows a face or moving subject and preserves wide compositions where appropriate. Editing presets include opening titles, spoken reaction stickers and word-timed captions. The online instrumental catalogue includes licensed music with attribution and three locally bundled excerpts. Apple Music India chart matching uses songs from your own music library.

Directed pacing removes low-activity gaps between spoken phrases. Source segments stay in chronological order, and captions and music follow the edited timeline. Groq can choose a line to emphasize within its existing editing request. Automatic framing can place a persistent corner facecam above full gameplay on portrait exports. The Gameplay preset also checks for a stable corner face when the camera has no detectable border. Choose Keep original timing to preserve pauses. Preview edit points in the clip editor to jump to each cut or framing accent.

## Data and setup

Generated videos and project records live in `.viralo`. Preferences and edits to post copy are stored in the current browser profile. Original inputs and generated projects use local disk space. The service binds to the loopback interface.

The ZIP installer keeps its Python runtime and Node.js under .runtime in the extracted folder and the speech model under models/whisper-tiny. Keep the extracted folder to reuse these downloads.

## Research and feature scope

The design follows the source-to-multiple-clips workflow, clip scoring, automatic captions, format presets and manual review shown by [OpusClip](https://www.opus.pro/) and [ScaleReach](https://www.scalereach.ai/). The local implementation adds synthesized backing music, offline speech recognition and editable post copy.

Highlight scores compare moments within a source. Post copy uses the transcript and source title.

Media import uses [yt-dlp](https://github.com/yt-dlp/yt-dlp), transcription uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper), and video rendering uses [FFmpeg](https://ffmpeg.org/).



