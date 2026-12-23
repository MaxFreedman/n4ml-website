# WRTC 2030 study

The scripts behind the simulator's numbers and the whitepaper,
[Who will qualify for WRTC 2030?](https://n4ml.net/whitepapers/wrtc-2030-forecast/)

Needs Python 3.11+, Node 22.18+ and `pip install -r requirements.txt`. Run everything from this folder.

```bash
python3 download.py                     # official results 2008-2026 and NOAA flux, into data/ (slow, resumable)
python3 score_model.py                  # winning-score model
python3 score_model.py --through 2024   # the same without 2025-26, for testing
python3 low_power.py                    # what low power keeps
python3 strength.py                     # operator strength
python3 low_record.py                   # does a low-power record predict low-power results?
python3 windows.py                      # past two-year cycles
node rivals.mjs tune                    # rival settings, 2015-2020
node rivals.mjs                         # rival odds graded on 2021-2026
node seasons.mjs                        # whole plans and category choice, 2025-26
node confidence.mjs                     # confidence before and after; needs the local API
python3 inference.py                    # every p-value and interval in the whitepaper; run last
```

`data/` is about 120 MB and is not committed. Sponsors revise results and old pages disappear, so a fresh download can
shift the numbers slightly.

## Where the results go

| Script | Used in |
| --- | --- |
| `score_model.py` | `solar`, `typical` and `error` in `services/wrtc2030/data/model.json` |
| `low_power.py` | `power` and `power_spread` in the same file |
| `strength.py` | `strength` in the same file |
| `inference.py` | `components/whitepapers/results.json`, written directly |
| `rivals.mjs tune` | `RIVALS` in `components/wrtc2030/simEngine.ts` |

The model values are copied across by hand, on purpose: check the held-out grades before changing what the site uses.

## Keep in mind

- The 2021-2026 cycles have now been looked at. Retuning against them would make their grades meaningless.
- `steady` was added after a first look at those grades. The paper says so.
- `confidence.mjs` picks its operators at random from the API's current field, so it lands near the paper's 74% and 63%,
  not exactly on them.
- The tests in `inference.py` were chosen after the main results were known. The whitepaper says so.

## Adjudication model

Run `python3 adjudication.py > data/checking-fit.json` after the results download. Compare the output with
`services/wrtc2030/data/adjudication.json`. This study is separate from the original whitepaper and its tests.

The script matches 2025 3830 claims to the results database by contest, mode and station callsign. The raw-score
baseline uses the [2026 All Asian CW raw list](https://www.jarl.com/contest/eloglist/received-aacw.htm)
and [finals](https://www.jarl.org/English/4_Library/A-4-3_Contests/aadx/2026/entire.html).
Keep the downloaded pages under `data/checking/` for repeat runs. The raw list rolls over between editions.
After rollover, supply an archived 2026 page as `data/checking/ja`. The script rejects a mismatched year.

Each station contributes once. The model samples final divided by provisional score at the midpoints of 101
equal-probability bins. It excludes nonpositive scores and ratios over 1.5 as possible mismatches. This cutoff,
the five comparison leaders and the 100-pair threshold for switching to cycle data are modeling choices.
A claim includes logging software and reporting differences. A sponsor raw result usually includes some corrections
already. Keep the two populations separate. The model does not estimate missing logs or disqualifications.
Transfer of the CW raw distribution to other contests and modes has not been validated.
