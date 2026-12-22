# Max Freedman — Projects

Max Freedman's personal radio website, prepared for a small Debian VPS. This repository preserves the full history of `MaxFreedman/MaxFreedman.github.io`; GitHub Pages publishing is retired. The homepage, MB4X Radio Archive, and WRTC 2030 Analysis remain in the static build.

## Routes

- `/` — personal home and projects
- `/projects/wrtc2030/` — live qualification standings and performance simulator
- `/projects/mb4x-radio-archive/` — interactive MB4X IARU HF 2026 log and synchronized stereo recording

The archive contains 4,606 contacts and eight browser-ready MP3 segments. Audio-activity correlation identified Radio 0 on the right channel and Radio 1 on the left. The player can solo either radio, preserve stereo, or mix both channels.

## Develop locally

```bash
npm install
npm run dev
```

## Rebuild the archive

Generate the contact index and audio manifest from the Cabrillo log:

```bash
node scripts/prepare-data.mjs /path/to/mb4x.txt
```

Prepare the eight MP3 segments from the source ZIP archives:

```bash
./scripts/prepare-audio.sh /path/to/download-folder
```

Generate audio-derived timing estimates:

```bash
python3 scripts/analyze-audio.py
```

The analysis measures half-second activity independently on each stereo channel. Contacts in the same logged radio/minute are distributed across detected activity, with four seconds of pre-roll for CW and seven seconds for SSB. These are estimates because Cabrillo records minutes, not seconds.

## Deploy to Debian

See [DEPLOY.md](DEPLOY.md) for server setup, DNS/HTTPS, installation, and rollback. The VPS serves static files with Nginx; builds happen off the server. Three retained releases use roughly 1.5 GiB for the current archive.

```bash
npm run lint
npm test
npm run test:deploy
npm run package
```

## WRTC standings API

Run `python3 services/wrtc2030/server.py --db /tmp/wrtc-local.sqlite3` alongside Vite for local development. The service automatically checks linked score sources.

`GET /api/wrtc2030/standings?page=1&pageSize=50` returns a page of operators and the fields `page`, `page_size`, `pages`, and `matching_operators`. Pages start at 1 and contain 50 operators by default, up to 100. Scores and ranks are calculated before filtering by area or youth status. The server keeps one ranking snapshot per process and invalidates it on score or roster writes through the service. Clients requesting gzip receive compressed responses of 1 KiB or more.

Station locations are resolved in `services/wrtc2030/locations.py` from a reported state, section, province, or grid square, then from the callsign. It reads two bundled files in `services/wrtc2030/data/`: `cty.dat` from [country-files.com](https://www.country-files.com/) for DXCC entities and CQ zones, which can be replaced with a newer copy, and US state outlines derived from [us-atlas](https://github.com/topojson/us-atlas).
