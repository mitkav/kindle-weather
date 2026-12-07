# Kindle 4 Weather Dashboard (Zgornje Gameljne & Smučišča)

Samostojni vremenski prikazovalnik za Kindle 4 (600×800, 8-bitni sivinski PNG za `eips`), ki ga vsako uro posodablja GitHub Actions iz storitve [Open-Meteo](https://open-meteo.com/).

## Kaj prikazuje / What it shows
1. **Zgornje Gameljne** — trenutno vreme in kratkoročna napoved iz modela **DWD ICON-D2** (s samodejnim prehodom na **ICON-EU**; temperatura, občutek, veter, sunki, tlak in 6-urni graf tlaka, opozorila za **poledico / meglo / veter**, sončni vzhod/zahod z dolžino in spremembo dneva ter lunina mena) + napoved za **naslednje 3 dni**.
2. **Napoved sneženja** — pregled 16-dnevne napovedi za Zgornje Gameljne (datum, odštevanje dni, pričakovana količina snega in verjetnost; ali najnižja pričakovana temperatura, če snega ni).
3. **Smučišča (Vogel, Krvavec, Nassfeld, Obertauern, Tignes)** — trenutna višina snega, temperatura, vremenska ikona ter datum in približna količina naslednjega sneženja.

## Struktura / Structure
- `generate_weather.py` — prenos podatkov iz Open-Meteo in izris `output/weather.png`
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
