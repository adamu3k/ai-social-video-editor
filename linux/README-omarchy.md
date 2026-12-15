# AI Social Video Editor for Omarchy / Arch Linux

## Install

1. Copy `ai-social-video-editor-omarchy.tar.gz` to your Omarchy PC (LocalSend or a USB stick works).
2. Open a terminal (Super + Enter) in the folder where you saved it and run:

```bash
tar xzf ai-social-video-editor-omarchy.tar.gz
cd ai-social-video-editor-omarchy
bash install.sh
```

It asks for your password once (to install packages with pacman), then takes a few minutes.

## Use

Press **Super + Space**, type **AI Social**, and press Enter. You can also run `ai-social-video-editor` in a terminal.

It works the same as the Windows version:

1. Choose a video.
2. Set the title, music and platforms.
3. Click **Make videos**.
4. Review and approve, then use the posting checklist (Metricool, or each platform's upload page).

- Settings are stored in `~/.config/ai-social-video-editor/`.
- The finished videos go next to your original video, in a `..._social` folder.

## Update / remove

- **Update:** unpack the new version and run `bash install.sh` again. Your settings are kept.
- **Remove:** `bash uninstall.sh`

## If something looks wrong

- **Blank or white window:** the launcher already sets `WEBKIT_DISABLE_DMABUF_RENDERER=1`, which fixes this on most NVIDIA setups. If it still happens, run `ai-social-video-editor` in a terminal and send the error text.
- **"Show file" opens the folder but doesn't highlight the file:** your file manager doesn't support highlighting. The right file is still in that folder.
