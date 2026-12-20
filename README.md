# AI Social Video Editor

Turn one video into ready-to-post full videos and short clips for every major
platform. It finds the best moments the way a human editor would (kills and big
plays in gameplay, worship songs and sermon peaks in church streams, laughs,
reactions), scores each one out of 100, adds captions in the style you pick, your
logo, an end screen and an AI voiceover, suggests free background music, and lets
you review, trim and approve every post.

Works on **Windows, Linux and Mac**, and understands **Twi, Ga, Ewe, Fante,
Dangme, Nzema, Ghanaian and Nigerian English, Hausa, Yoruba** and ~90 other languages.

## Download

Get the latest version from **[Releases](../../releases/latest)**:

| Computer | File |
|---|---|
| Windows 10/11 | `...-windows-x64-setup.exe` (or the portable `.zip`) |
| Ubuntu, Debian, Mint | `...-linux-x64.deb`: double-click, or `sudo apt install ./...deb` |
| Any Linux (Arch, Fedora, ...) | `...-linux-x64.tar.gz`: unpack, then `bash install.sh` |
| Mac, Apple chip | `...-macos-arm64.dmg` |
| Mac, Intel chip | `...-macos-x64.dmg` |

ffmpeg is included. Get the AI models with one click in Settings → AI models (or tick the box in the Windows installer); any you skip download the first time they are needed.
The apps aren't code-signed: on Windows click **More info, Run anyway**; on a Mac
right-click the app and choose **Open**.

**Updates:** Settings → About → **Update now** downloads and installs the newest
version, then restarts the app. A banner on the Dashboard says when one is out.

## Server version and API

Run the same app on a server, or on the office PC, and use it from any browser, phone
or laptop, with a password. It also has a **REST API with API keys**, so n8n, Make,
Zapier, Pipedream or your own scripts can upload videos, make clips, edit, approve and
post them, and get a webhook when they're done.

```bash
docker run -d -p 8765:8765 -v aisve-data:/data ghcr.io/adamu3k/ai-social-video-editor:latest
```

Or `server-deploy/install-server.sh` on any Linux server, or start the desktop app with
`--server` (Windows has a Start menu shortcut for it). Then open `http://<server>:8765`.

- **[docs/SERVER.md](docs/SERVER.md)**: installing, the password, HTTPS, updating, security
- **[docs/API.md](docs/API.md)**: every API call, with examples for curl, Python, PowerShell, n8n, Make and Zapier
- The server also shows its API docs at `/docs`, with **Try it** buttons, and `/api/openapi.json`

## Using it

The app has four pages:

- **Dashboard**: your numbers (projects, clips, approved, posted), recent projects and a
  setup checklist (Claude, Postiz, AI voice, speech models).
- **Workspace**: make a new project (the steps below).
- **Projects**: every project you've made. Open one to watch each video, switch between
  its shapes (9:16, 2:3, 16:9...), see its score, edit the title, caption and hashtags,
  **trim** it, add an **AI voiceover**, restore the original, or go to Review & post.
- **Settings**: Claude key, Postiz connection (with your connected channels), AI voice and
  speech models, and update checks.

Every clip is made **once per picture shape**: 10 clips give 10 vertical videos that serve
TikTok, Reels, Shorts and Snapchat together, not 40 copies.

1. **Choose video.** It plays in the app, so you can trim it and cut out scenes on the timeline.
2. **What's in the video?** Pick the kind of video (talking, gameplay, church service,
   music, comedy, or let the app decide), the spoken language, and which moments to look for.
3. **Title & caption** (leave empty and AI writes them) and the **caption style**:
   bold pop, one word at a time, white box, karaoke fill, gospel gold, gamer neon, minimal.
4. **Background music:** your own file, or **Suggest free music from the web**: Creative
   Commons tracks from ccMixter and Openverse that allow use in videos. Listen, click **Use**,
   and the required credit line is added to your captions.
5. **Logo & end screen:** your logo in a corner, and an end screen: your logo and text over
   the last moment (blurred), or your own image or video.
6. **AI voiceover** (optional): Kokoro TTS reads each video's hook at the start, or your own
   script over the full video. 12 voices; the game, music or church sound is lowered while
   the voice speaks. It runs on your computer (120 MB download the first time).
7. Tick the **platforms**, choose **Whole video, in parts** or **Only the best moments**, click
   **Make videos**, then **Review & approve posts**.

Settings and your Claude key are stored only on your computer.

## How it finds moments

The moment finder (`moments.py`) works in any language, because most of what it
listens and looks for isn't words:

| Moment | What it notices |
|---|---|
| Action, kills, big plays | sharp sound hits (gunshots, explosions), screen flashes, fast motion, scene changes |
| Singing, worship | long, steady, pitched notes (speech is short syllables) |
| Crowd, congregation | applause, cheering, a church shouting back |
| Hype, reactions | someone shouting, excited words ("let's go", "no way", "hallelujah", "Awurade", "chale") |
| Laughter | quick pulsing voiced bursts, plus "haha" / (laughs) in the words |
| Sermon highlights | the preacher building up (louder, faster) with responses |

Each peak becomes a clip shaped like an editor would cut it: build-up first, then the
payoff and the reaction, cut at a pause instead of mid-word or mid-note. With a Claude
key, Claude then **looks at pictures** from every candidate (before, at and after the
peak) plus what was said, drops the dull ones, fixes start and end, and writes titles.
Long videos (2 to 3 hour services or streams) are read in small pieces, and videos over
10 minutes only decode keyframes for the picture checks, which is 5 to 10 times faster.

## Languages

| Language | Engine |
|---|---|
| English, Hausa, Yoruba, Swahili, French and ~90 more | Whisper (built in) |
| Ghanaian English, Nigerian English / Pidgin | Whisper, with local names and church words as hints |
| Twi / Akan | [Ghana NLP's Whisper model for Akan](https://huggingface.co/ghananlpcommunity/whisper-large-v3-turbo-akan-ct2) (CC BY-SA 4.0), ~1.6 GB once |
| Ga, Ewe, Fante, Dangme, Nzema | [Khaya AI's DONDO Southern Ghana model](https://huggingface.co/KhayaAI/w2v-bert-ada_ewe_fat_fra_gaa_nzi_twi_en) (Apache-2.0), converted to 8-bit ONNX, ~0.6 GB once |

Tick **Write the captions in English** to translate Twi, Ga, Ewe or Pidgin speech into
English captions (uses Claude). The Ghanaian models were trained mostly on read speech,
much of it Bible text, so they suit church services; loud music and casual talk make them
less accurate.

## Command line

```
python social_editor.py video.mp4 --shorts highlights --content church --language tw \
    --caption-style gospel --logo logo.png --end-screen card --end-handle "@mychurch" \
    --music song.mp3 --music-credit "Music: ..." --captions-in English \
    --voiceover hook --voice bm_george
```

Run `python social_editor.py --help` for every option and `--list` for platforms.
AI titles use Claude Sonnet by default; set `AISVE_MODEL` to use another model.

## Building

`python build.py` builds the app for the computer it runs on (it downloads ffmpeg itself).
On Windows, `build_exe.bat` does the same and `Rebuild and Install.bat` also installs it.
Every push to `main` makes GitHub build all versions and publish a release automatically:
version `MAJOR.MINOR` comes from the `VERSION` file and the last number counts up by itself.

Running from source: `pip install -r requirements.txt`, then `python app.py`
(or `python server.py` for the server version, with `requirements-server.txt`).
`scripts/server_test.py` tests a running server end to end. `scripts/make_api_md.py`
rewrites `docs/API.md` from `api_docs.py`.
On Omarchy / Arch Linux, `linux/install.sh` sets that up for you.

## Credits

Caption fonts: Anton, Bebas Neue and Poppins (SIL Open Font License, `assets/fonts/OFL.txt`).
Speech models: OpenAI Whisper, Ghana NLP community, Khaya AI (see Languages).
AI voice: [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (Apache-2.0) through
[kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) (MIT), with eSpeak NG.
Ideas for the scored shortlist and per-type presets came from
[ClipForge](https://github.com/lowdevco/Clip-Forge) and [Clips AI](https://github.com/ClipsAI/clipsai).
