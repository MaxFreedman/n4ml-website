# Max Freedman — Projects

Max Freedman's personal radio website, prepared for a small Debian VPS. This repository preserves the full history of `MaxFreedman/MaxFreedman.github.io`; GitHub Pages publishing is retired. The homepage, MB4X Radio Archive, and WRTC 2030 Analysis remain in the static build.

## Routes

- `/` — personal home and projects
- `/projects/wrtc2030/` — live qualification standings and performance simulator
- `/projects/mb4x-radio-archive/` — interactive MB4X IARU HF 2026 log and synchronized stereo recording
- `/whitepapers/wrtc-2030-forecast/` — whitepaper on the simulator's accuracy

The archive contains 4,606 contacts and eight browser-ready MP3 segments. Audio-activity correlation identified Radio 0 on the right channel and Radio 1 on the left. The player can solo either radio, preserve stereo, or mix both channels.

Every p-value and interval in the whitepaper comes from `components/whitepapers/results.json`, written by
`research/wrtc2030/inference.py`. To add a paper, give it a page under `whitepapers/`, an entry in `vite.config.ts`, a route
in `src/main.tsx` and a line in the `whitepapers` list in `app/page.tsx`.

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

Public edits and on-demand refresh are blocked by Nginx. The loopback API also requires a bearer token.
Scheduled refreshes continue independently. For administrative access use a trusted local checkout and an SSH tunnel.

```bash
ssh -N -L 8787:127.0.0.1:8787 USER@VPS_IP
```

Run `npm run dev` with the default local API target. Retrieve the administrator token privately from
`/etc/n4ml-wrtc2030/admin-token` via SSH. Set the `wrtc-admin-token` session storage entry on the localhost
Vite origin using the browser storage panel, reload the page, and remove the entry after editing.
Never put the token in a URL or the client build. Local API development can use `WRTC_ADMIN_TOKEN`.
Without credentials the service defaults to read-only.

Standings accept `source=raw_3830` (claims), `raw_sponsor` (before checking), `final_sponsor`, `manual` or `best`.
The daily sponsor check looks for raw lists until finals arrive. Automated sponsor lists replace earlier stages
for the entire event in Best available. Individual manual overrides take precedence over provisional scores.
The API retains the latest snapshot of each stage and includes the station's scores in `all_events[].stages`.
The simulator draws log-checking corrections for provisional scores from the [adjudication study](research/wrtc2030/README.md#adjudication-model).
After 100 usable pairs for the same source, contest and mode, it uses the cycle's own distribution.

Station locations are resolved in `services/wrtc2030/locations.py` from a reported state, section, province, or grid square, then from the callsign. It reads two bundled files in `services/wrtc2030/data/`: `cty.dat` from [country-files.com](https://www.country-files.com/) for DXCC entities and CQ zones, which can be replaced with a newer copy, and US state outlines derived from [us-atlas](https://github.com/topojson/us-atlas).

The season simulator runs in the browser (`components/wrtc2030/simEngine.ts`). Its rivals come from official contest
results since 2023, which the API downloads in the background into `<db name>-history.sqlite3` beside the main database
(about 20 MB). The first build uses about 150 MB of memory, so on a small server copy in a finished file instead.
`services/wrtc2030/data/wrtc2026.tsv` holds the official WRTC 2026 standings.

`components/wrtc2030/advisor.ts` picks contests and categories. It forecasts each winning score from the area's past
winning scores, adjusted for solar flux, using `services/wrtc2030/data/model.json`. That file was fitted once to official
results from 2008 to 2026, and also holds the low-power scores and operator-strength regression. NOAA's flux forecast
refreshes weekly, with `solar.json` as the fallback. With the model refitted on data through 2024, an operator at half
the area's best score earned 714 points a contest in 2025 and 2026 from its picks, against 547 for unassisted high power,
723 for always running low power and 759 for perfect picks.

`RIVALS` in `simEngine.ts` sets how much rivals change between cycles. It was tuned on the 2015 to 2020 cycles and graded
on 2021 to 2026, so retune it only against a new held-out period.
The scripts that measured all this are in [`research/wrtc2030`](research/wrtc2030/README.md).
