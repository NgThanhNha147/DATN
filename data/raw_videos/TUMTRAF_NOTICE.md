# TUMTraf / TUMTraf-Accid3D availability notice (Phase E)

Checked: 2026-12-10.  
Do **not** treat anything below as Chapter 4 international accuracy labels.

## Verdict

| Asset | Obtainable without registration? | In this repo? |
| --- | --- | --- |
| TUMTraf-Accid3nD labeled OpenLABEL packages | **Yes** (public Nextcloud share linked from project site) | **Sample only** — `train1.zip` complete; 8 OpenLABEL JSON under `data/labels/tumtraf/` (not full unpack) |
| TUMTraf-A / broader A9 TUMTraf releases (R0–R6 portal) | **No** — registration + review | **No** |
| Website visualization demo MP4 | **Yes** | **Yes** — demo only, **not** labeled frames |

License stated on Accid3nD / TUMTraf-A project pages: **CC BY-NC-SA 4.0**  
(https://creativecommons.org/licenses/by-nc-sa/4.0/).

## What is present here

| File | Role |
| --- | --- |
| `tumtraf_accid3nd_website_demo_r09_s01.mp4` | Public project-page visualization (`static/videos/r09_s01_2x2_scaled.mp4`), ~24 MB. SHA256 `D1DE6251C34843DFD8DDFB57A93CDC82A97D04AAB1C114622984657C5B04A64D`. **Not** OpenLABEL boxes/masks/tracks. |

## Labeled Accid3nD (public share — sample extracted)

- Project page: https://accident-dataset.github.io/
- Dataset button → Nextcloud Storage Share `TUMTrafficAccident`  
  https://nx21496.your-storageshare.de/s/Zd4rwsMwwXMaXiK  
  (share token observed publicly linked; no password gate on check date)
- Contents under `accid3nd_dataset/`:
  - `train1.zip` … `train5.zip` (~8.8–9.4 GB each; folder total ~46.6 GB)
- Full zip URL pattern:  
  `https://nx21496.your-storageshare.de/public.php/dav/files/Zd4rwsMwwXMaXiK/?accept=zip`
- Dev kit (code only): https://github.com/tum-traffic-dataset/tum-traffic-dataset-dev-kit  
- Model repo: https://github.com/accident-dataset/AccidentDet3D  

**Ingest / eval status (11/12/2026):** `train1.zip`–`train5.zip` **complete** + evaluated. Sample OpenLABEL 240 frames; present-trains agg **67209** frames F1≈0.71 (`tumtraf_trains_present_detection.json`). Status: `TUMTRAF_STATUS.md` → **train1_2_3_4_5_cameras_evaluated**. Accid3nD train-split covered; Chapter 4 international accuracy still **partial** (no CADP HD box P/R; no VN GT).

## Registration-gated portal (broader TUMTraf / A9)

If the student needs R0–R6 A9 releases (or links that still go through the Providentia portal):

1. Read overview: https://innovation-mobility.com/en/project-providentia/a9-dataset/
2. Open registration: https://a9-dataset.innovation-mobility.com/register  
   (state academic / thesis purpose; wait for reviewed download links)
3. Review portal terms: https://a9-dataset.innovation-mobility.com/license  
   (R0 historically CC BY-NC-ND 4.0 on that page — distinct from Accid3nD’s CC BY-NC-SA 4.0)
4. After approval, place labeled assets under e.g. `data/labels/tumtraf/` and update  
   `data/labels/TUMTRAF_STATUS.md` + `src/evaluation/dataset_registry.py` only when files are actually present.

Older TUMTraf-A page: https://tum-traffic-dataset.github.io/tumtraf-a/  
(points to the same A9 / innovation-mobility ecosystem; no small public labeled dump found).

## Registry

`international_labeled` stays **`partial`** (`present_sources`: CADP + TUMTraf-Accid3nD).  
TUMTraf-Accid3nD: **train1_2_3_cameras_evaluated** (not train4–5 / not full Accid3nD). TUMTraf-A portal R0–R6: still **absent**. See `data/labels/TUMTRAF_STATUS.md`.
