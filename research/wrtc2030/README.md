# WRTC 2030 study

The scripts behind the simulator's numbers and the working paper,
[Forecasting WRTC 2030 qualification](https://claude.ai/artifact/9JkpgXTQ9x8j8hyyxuvLMh) (private until its owner shares it).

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
```

`data/` is about 120 MB and is not committed. Sponsors revise results and old pages disappear, so a fresh download can
shift the numbers slightly.

## Where the results go

| Script | Used in |
| --- | --- |
| `score_model.py` | `solar`, `typical` and `error` in `services/wrtc2030/data/model.json` |
| `low_power.py` | `power` and `power_spread` in the same file |
| `strength.py` | `strength` in the same file |
| `rivals.mjs tune` | `RIVALS` in `components/wrtc2030/simEngine.ts` |

They are copied across by hand, on purpose: check the held-out grades before changing what the site uses.

## Keep in mind

- The 2021-2026 cycles have now been looked at. Retuning against them would make their grades meaningless.
- `steady` was added after a first look at those grades. The paper says so.
- `confidence.mjs` picks its operators at random from the API's current field, so it lands near the paper's 73% and 63%,
  not exactly on them.
