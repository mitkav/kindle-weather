# Kindle 4 Weather Dashboard (Zgornje Gameljne, Ljubljana & Smučišča)

Samostojni 7-stranski vremenski prikazovalnik za Kindle 4 (600×800, 8-bitni sivinski PNG za `eips`, vse pisave krepke za visoko berljivost na e-ink zaslonu), ki ga vsako uro posodablja GitHub Actions iz storitve [Open-Meteo](https://open-meteo.com/).

## Kaj prikazuje / Pages
1. **Stran 1 (`output/weather.png`) · Pregled** — Zgornje Gameljne (DWD **ICON-D2** / **ICON-EU** / ECMWF: temperatura, občutek, veter, sunki, tlak in 6-urni graf tlaka, opozorila **POLEDICA / MEGLA / VETROVNO**, sončni vzhod/zahod z dolžino in spremembo dneva, lunina mena, napoved za **naslednje 3 dni**), pasica naslednjega sneženja in povzetek 5 smučišč.
2. **Stran 2 (`output/page-2.png`) · Ljubljana (7 dni)** — trenutno vreme v Ljubljani, 24-urni graf temperature in padavin ter podrobna **7-dnevna napoved** (od jutri naprej).
3. **Strani 3–7 (`output/page-3.png` – `output/page-7.png`) · Smučišča (7 dni)** — ločena stran za vsako smučišče (**Vogel, Krvavec, Nassfeld, Obertauern, Tignes**): trenutna višina snega (cm), razmere na smučišču (temperatura, veter, meja 0°C), graf napovedi novega snega (cm/dan) ter 7-dnevna napoved s predvidenimi dnevnimi padavinami snega (cm) in pričakovano višino snežne odeje.

## Tipke na Kindle 4 / Hardware Controls
- **Naprej** (`Next Page` levo/desno, `Desno`, `Dol`) — naslednja stran (`1 → 2 → … → 7 → 1`)
- **Nazaj** (`Prev Page` levo/desno, `Levo`, `Gor`) — prejšnja stran
- **Home / Back** — vrnitev na Stran 1 (Pregled)
- **Center / Menu** — takojšnja posodobitev vseh 7 strani prek Wi-Fi
- Po 60 sekundah nedejavnosti gre Kindle v globoko spanje do naslednje ure; kratek pritisk tipke **Power** (ali tipke za listanje, če jedro podpira prebujanje) ga takoj prebudi za listanje shranjenih strani brez ponovnega prenosa.

## Struktura / Structure
- `generate_weather.py` — prenos podatkov iz Open-Meteo in izris 7 Kindle strani (`output/weather.png`, `output/page-2.png`..`output/page-7.png`) ter barvne različice (`output/weather-color.png`)
- `generate_color.py` — izris 1200×1600 barvnega pregleda
- `index.html` — spletna različica v živo z vsemi 7 stranmi
- `.github/workflows/update-weather.yml` — samodejni zagon vsako uro ob :17 (+ `workflow_dispatch`)
- `kindle/` — skripte in KUAL razširitev za Kindle 4 (`weather/weather.sh`, `extensions/vreme/`)

## Zanesljivo proženje (cron-job.org)

Ker GitHub Actions vgrajeni `schedule` ob visoki obremenitvi pogosto zamuja ali izpusti zagone, lahko zanesljivo proženje ob `:17` vsako uro uredite z brezplačno storitvijo **cron-job.org** prek `workflow_dispatch`:

1. Na GitHubu ustvarite **Fine-grained personal access token** za repozitorij `mitkav/kindle-weather` z dovoljenjem **Actions: Read and write**.
2. Na `cron-job.org` ustvarite opravilo z urnikom `17 * * * *`:
   - **URL:** `https://api.github.com/repos/mitkav/kindle-weather/actions/workflows/update-weather.yml/dispatches`
   - **Method:** `POST`
   - **Headers:**
     - `Accept: application/vnd.github+json`
     - `Authorization: Bearer <YOUR_PAT>`
     - `X-GitHub-Api-Version: 2022-11-28`
     - `Content-Type: application/json`
     - `User-Agent: kindle-weather-cron`
   - **Body:** `{"ref":"main"}`
   - Pričakovani odziv pri testu: `204 No Content`.
