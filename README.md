# Kindle 4 Weather Dashboard (Zgornje Gameljne & Smučišča)

Samostojni vremenski prikazovalnik za Kindle 4 (600×800, 8-bitni sivinski PNG za `eips`), ki ga vsakih 30 minut posodablja GitHub Actions iz storitve [Open-Meteo](https://open-meteo.com/).

## Kaj prikazuje / What it shows
1. **Zgornje Gameljne** — trenutno vreme (temperatura, občutek, veter, sunki, tlak in 6-urni graf tlaka, opozorila za **poledico / meglo / veter**) + napoved za **naslednje 3 dni**.
2. **Napoved sneženja** — pregled 16-dnevne napovedi za Zgornje Gameljne (datum, odštevanje dni, pričakovana količina snega in verjetnost; ali najnižja pričakovana temperatura, če snega ni).
3. **Smučišča (Vogel, Krvavec, Nassfeld, Obertauern, Tignes)** — trenutna višina snega, temperatura, vremenska ikona ter datum in približna količina naslednjega sneženja.

## Struktura / Structure
- `generate_weather.py` — prenos podatkov iz Open-Meteo in izris `output/weather.png`
- `.github/workflows/update-weather.yml` — samodejni zagon na 30 minut
- `kindle/` — skripte in KUAL razširitev za Kindle 4 (`weather/weather.sh`, `extensions/vreme/`)
