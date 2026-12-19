# AI Social Video Editor: server version

The server version is the same app (Dashboard, Workspace, Projects, Settings, Review & post) in a web
browser, on any computer, phone or tablet on your network or the internet. It also has a **REST API with API keys**,
so n8n, Make, Zapier, scripts and other tools can upload videos, make clips, edit, approve and post them.
The API is described in [API.md](API.md).

- One computer does the work (a home server, a VPS, the church office PC, or your own PC). Everyone else
  just opens its address in a browser.
- Videos are made one at a time (each uses the whole processor). The rest wait in a queue.
- The web page and the API share everything: a video made through the API shows up in the Projects page,
  and the other way round.

## Contents

1. [Docker (recommended for servers)](#1-docker)
2. [Linux server, no Docker (one command)](#2-linux-server-no-docker)
3. [Your Windows, Mac or Linux desktop app as a server](#3-the-desktop-app-as-a-server)
4. [From the source code](#4-from-the-source-code)
5. [First sign-in](#first-sign-in)
6. [Settings](#settings)
7. [HTTPS and a domain name](#https-and-a-domain-name)
8. [Updating](#updating)
9. [Security](#security)
10. [How big a server?](#how-big-a-server)
11. [Problems](#problems)

## 1. Docker

```bash
docker run -d --name aisve --restart unless-stopped -p 8765:8765 \
  -v aisve-data:/data ghcr.io/adamu3k/ai-social-video-editor:latest
docker logs aisve          # shows the admin password and the first API key
```

Open `http://<server-ip>:8765`.

Or with Docker Compose. [docker-compose.yml](../docker-compose.yml) is in the repo:

```bash
curl -O https://raw.githubusercontent.com/adamu3k/ai-social-video-editor/main/docker-compose.yml
docker compose up -d
docker compose logs aisve
```

Everything the server keeps lives in the `/data` volume: settings, keys, uploads, finished videos and the
speech and voice models (downloaded the first time they are used). Mount a folder of your own videos at
`/media` to let the API use them without uploading.

**Coolify, Portainer, CasaOS, Unraid, Dokploy…:** create a Docker Compose app from `docker-compose.yml`
(or a Docker image app: `ghcr.io/adamu3k/ai-social-video-editor:latest`, port 8765, a volume on `/data`).
Set `AISVE_PASSWORD` in its environment to choose the password yourself. Otherwise it's in the log.

A new image is published with every release (`:latest` and `:2.0.N`).

## 2. Linux server, no Docker

On Ubuntu, Debian, Fedora, Arch and others:

```bash
curl -fsSL https://raw.githubusercontent.com/adamu3k/ai-social-video-editor/main/server-deploy/install-server.sh | bash
```

- As a normal user, it installs to `~/ai-social-video-editor-server` with a user service.
- As root (`sudo bash`), it installs to `/opt/ai-social-video-editor-server` with a system service that runs as user `aisve`,
  and data goes in `/var/lib/ai-social-video-editor`.
- It installs git, ffmpeg and Python if they're missing, prints the address, the password and an API key,
  and starts the server when the computer starts.
- Options: `AISVE_PORT=9000`, `AISVE_PASSWORD=…`, `AISVE_DIR=…` in front of `bash`.
- Logs: `journalctl --user -u ai-social-video-editor` (or without `--user` for the root install).
- Running the same command again updates it (the Update button in the app does the same).

## 3. The desktop app as a server

Every desktop download (Windows, Mac, Linux) can also be the server. That's handy when the PC that makes the
videos is in the office and you want to use it from your phone or laptop.

| Computer | How |
|---|---|
| **Windows** | Start menu → **AI Social Video Editor (server - use it from other devices)**. Allow it when Windows Firewall asks. |
| **Linux** | Right-click the app in your launcher → **Run as a server**, or run `ai-social-video-editor --server` |
| **Mac** | Terminal: `"/Applications/AI Social Video Editor.app/Contents/MacOS/AI Social Video Editor" --server --open` |

The browser opens the app. Use the same address from other devices, with this computer's IP instead of
`localhost` (for example `http://192.168.1.20:8765`). The password and first API key are in `FIRST-START.txt` in:

- Windows: `%LOCALAPPDATA%\AI Social Video Editor\server`
- Mac: `~/Library/Application Support/AI Social Video Editor/server`
- Linux: `~/.local/share/ai-social-video-editor/server`

To stop it: Windows Task Manager → *AI Social Video Editor* → End task. On Mac and Linux, press Ctrl+C in the terminal
(or `pkill -f "AI Social Video Editor"`).

## 4. From the source code

```bash
git clone https://github.com/adamu3k/ai-social-video-editor.git && cd ai-social-video-editor
python3 -m venv .venv && .venv/bin/pip install -r requirements-server.txt   # needs ffmpeg installed
.venv/bin/python server.py            # data goes in ./server-data
```

## First sign-in

On its first start the server makes:

- an **admin password**, for the web page;
- a first **API key**, for automations.

It prints both in the log and saves them in `FIRST-START.txt` in the data folder. Sign in, then:

1. **Settings → Claude AI**: paste an Anthropic API key, so the AI picks the best moments and writes titles.
   Without one, simpler built-in titles are used.
2. **Settings → Postiz**: optional, to schedule posts.
3. **Settings → Server**: change the password, make one API key per tool, and add webhooks.
4. Delete `FIRST-START.txt`.

Forgot the password? Run the server once with `--password NEW-PASSWORD`. With Docker, set
`AISVE_PASSWORD` and use `docker exec aisve python server.py --data /data --password NEW --new-key x`.

## Settings

| Flag | Environment | Default | |
|---|---|---|---|
| `--host` | `AISVE_HOST` | `0.0.0.0` | `127.0.0.1` = only this computer |
| `--port` | `AISVE_PORT` | `8765` | |
| `--data` | `AISVE_DATA` | see above | settings, keys, uploads, projects, models |
| `--media DIR…` | `AISVE_MEDIA` (`:`-separated, `;` on Windows) | none | server folders the API may read videos from |
| `--public-url` | `AISVE_PUBLIC_URL` | from the request | the address people use, e.g. `https://clips.example.com`; used for links in webhooks |
| `--password` | `AISVE_PASSWORD` | random | sets the admin password |
| `--new-key NAME` | | | prints a new API key and exits |
| `--open` | | | opens the web app in this computer's browser |
| | `AISVE_MAX_UPLOAD_GB` | `20` | biggest upload |
| | `ANTHROPIC_API_KEY` | | the Claude key (or set it in Settings) |

The data folder contains:

```
server.json         password hash, API key hashes, webhooks   (keep it private)
config/             the app's settings (Claude key, Postiz, recent projects)
uploads/<id>/       uploaded and downloaded videos, music, logos
projects/           finished videos, one folder per job (FULL/, SHORTS/, posts.json)
jobs.json, logs/    the job list and each job's log
cache/              speech and voice models (Docker)
```

## HTTPS and a domain name

On the internet, put the server behind HTTPS. With [Caddy](https://caddyserver.com) it takes two lines,
because Caddy gets the certificate by itself:

```
clips.example.com {
    reverse_proxy 127.0.0.1:8765
}
```

Then start the server with `--host 127.0.0.1 --public-url https://clips.example.com` (Docker: publish the port as
`127.0.0.1:8765:8765` and set `AISVE_PUBLIC_URL`). With nginx, add `client_max_body_size 20g;`
and `proxy_request_buffering off;` so big uploads work, and pass `X-Forwarded-Proto`. Coolify, Traefik and
Nginx Proxy Manager only need the domain set on the app, pointing at port 8765.

## Updating

There's an **Update** button in **Settings → About**, and a banner on the Dashboard when a new version is out.

| Installed with | What the button does |
|---|---|
| Docker, `install-server.sh`, source (git) | `git pull` from GitHub, updates the Python packages, restarts |
| Windows installer | downloads the new setup and installs it quietly, then reopens the app |
| Linux `.tar.gz` | downloads it and runs its `install.sh` |
| Linux `.deb` | downloads it and installs it (asks for your password) |
| Mac | downloads the new `.dmg` and replaces the app |

The server waits until the video being made is finished before it restarts. The API has the same thing:
`GET /api/v1/update` checks, `POST /api/v1/update` updates.

**Docker:** the button updates the running container, but a *new* container starts from its image again,
so also pull the image now and then: `docker compose pull && docker compose up -d` (or use Watchtower).

## Security

- The web page needs the admin password, and the API needs an API key. Keys are stored only as hashes; copy a new key
  when it's shown, because it can't be shown again.
- After 10 wrong passwords from one address, sign-in is blocked for 10 minutes.
- The API can only read files in the data folder and the `--media` folders.
- `public_url` links let anyone with the link download that one video for 7 days. Use `download_url` (key
  needed) when that matters. Changing the admin password cancels all old public links.
- Webhook calls are signed (`X-AISVE-Signature`) so your automation can check they're genuine.
- Use HTTPS on the internet. On a home or office network, plain `http://` is fine.

## How big a server?

Same as the desktop app: 4 CPU cores and 8 GB of RAM handle the `small` speech model comfortably. A one-hour
stream takes roughly 15–40 minutes on such a machine. The speech model (0.5 GB for `small`), the Ghanaian-language
model and the AI voice (120 MB) download the first time each is needed. No graphics card is needed.

## Problems

| Problem | Fix |
|---|---|
| The page doesn't open from another device | Check the firewall allows port 8765 (`sudo ufw allow 8765` / Windows asks the first time); use the server's IP, not `localhost` |
| "Missing or wrong API key" | `Authorization: Bearer <key>` with a space after Bearer; the key starts with `aisve_` |
| A big upload stops | the reverse proxy's upload limit (nginx `client_max_body_size`), or `AISVE_MAX_UPLOAD_GB` |
| A job failed | `GET /api/v1/jobs/{id}/log`, or open the job's log in `logs/` |
| `video_url` from YouTube fails | yt-dlp needs updating: the Update button (it updates the packages), or `pip install -U yt-dlp` |
| Webhooks never arrive | the server must be able to reach the URL; check `GET /api/v1/jobs/{id}` → `callback_url` and the server log |
