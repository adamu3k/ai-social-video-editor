# Set automatically by the release build (GitHub Actions): MAJOR.MINOR from
# the VERSION file, PATCH = the build number. Running from source shows "dev".
__version__ = "dev"

# Server / git installs (Docker, install-server.sh): the release this code matches,
# written by the Docker build and by the Update button (the file isn't in git).
if __version__ == "dev":
    try:
        from pathlib import Path as _P
        __version__ = (_P(__file__).resolve().parent / ".release-version").read_text().strip() or "dev"
    except OSError:
        pass
