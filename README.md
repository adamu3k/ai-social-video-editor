# AI Social Video Editor

Turn one video into ready-to-post full videos and short clips for every major
platform. Review each one, approve it, and post it yourself with one-click helpers.

## The Windows app

Open **AI Social Video Editor** from the Start menu or the Desktop shortcut.

1. **Choose video**. It plays in the app: to trim, pause and click **Set to** for the start and end. To remove a scene,
   click **Cut from here** at its start and **...to here** at its end (or type times like `1:20-1:45, 3:00-3:10`).
   Then type a title, banner, caption and hashtags if you want (leave them empty and AI writes them).
2. Tick the platforms and click **Make videos**. Progress shows on the right.
3. Click **Review & approve posts**. Edit the title, caption and hashtags, then click **Approve** or **Reject**.
4. Approving shows a **posting checklist** with one row per platform:
   - **Copy caption** (cut to 280 characters for X), and **Copy title** for YouTube and Pinterest
   - **Open upload page**: opens that platform's upload page in your browser. Sign in there once and you stay signed in.
   - **Show file**: opens the folder with the right video selected, ready to drag into the upload page
   - **Posted**: tick it when it's live, and paste the post link if you want to keep it

**Accounts panel:** save your Claude key once for AI titles and captions. It's stored only on this PC
(`%APPDATA%\AI Social Video Editor\settings.json`). The app also remembers your platform and option choices.
No third-party posting service is used.

What the editor does to every video: cuts silences (can be turned off), adds word-by-word captions,
shows a title banner for the first few seconds, keeps the speaker's face in frame when reshaping
(or uses a blurred background), sets the loudness for social media, and finds the best moments for short clips.
For videos with no speech (gameplay, music), it picks the loudest, most action-packed moments.

## Install / rebuild

Close the app first. The installer refuses to run while the app is open, so it can't interrupt a video being made.

```powershell
cmd /c build_exe.bat
```
```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

The app is installed in `%LOCALAPPDATA%\Programs\AI Social Video Editor`.
To uninstall, delete that folder and the Start menu and Desktop shortcuts.

## Without the app (scripts)

Needs Python plus `pip install faster-whisper "opencv-python<5" numpy anthropic`, and ffmpeg.

- Drag a video onto **Edit My Video.bat**, or run:

```powershell
python social_editor.py "C:\Videos\my_video.mp4"
```

- Review a finished folder: drag it onto **Approve and Post.bat**, or run:

```powershell
python approve_and_post.py "C:\Videos\my_video_social"
```

Output folder `my_video_social\`: `FULL\` (YouTube, Facebook, LinkedIn, X), `SHORTS\` (TikTok,
Instagram Reels, YouTube Shorts, Snapchat, Pinterest), `posts.md` (titles, captions, hashtags),
`subtitles_full.srt`, `transcript.txt`, and `approvals.json` (your decisions and post links).

Useful editor options: `--clips 5`, `--clip-min 15 --clip-max 45`, `--only shorts`, `--platforms tiktok youtube`,
`--language ha`, `--model medium`, `--keep-silence`, `--no-captions`, `--no-title`, `--no-tracking`, `--no-ai`,
`--title "..." --hook "..." --caption "..." --hashtags "#a #b"`,
`--start 0:12 --end 4:30 --cut "1:20-1:45, 3:00-3:10"` (trim and remove scenes).
AI titles use Claude Sonnet by default; set the `AISVE_MODEL` environment variable to use another model. Run `python social_editor.py --list` to see all platforms.
