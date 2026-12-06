# Kindle 4 Weather Dashboard (Zgornje Gameljne & Piran)

Samostojni vremenski prikazovalnik za Kindle 4 (600×800, 8-bitni sivinski PNG za `eips`), ki ga vsakih 30 minut posodablja GitHub Actions iz storitve [Open-Meteo](https://open-meteo.com/).

## Kaj prikazuje / What it shows
1. **Zgornje Gameljne** — trenutno vreme + napoved za **naslednje 3 dni** (ikona, min/maks temperatura, opis, padavine/sneg).
2. **Naslednji sneg** — pregled 16-dnevne napovedi za Zgornje Gameljne (datum, odštevanje dni, pričakovana količina snega in verjetnost; ali najnižja pričakovana temperatura, če snega ni).
3. **Piran** — trenutna temperatura, hitrost in sunki vetra v **vozlih (kt)**, smer vetra s puščico in lokalnim imenom (Burja, Jugo, Maestral ...) ter 36-urni potek vetra in temperature.

## Struktura / Structure
- `generate_weather.py` — prenos podatkov iz Open-Meteo in izris `output/weather.png`
- `.github/workflows/update-weather.yml` — samodejni zagon na 30 minut
- `kindle/` — skripte in KUAL razširitev za Kindle 4 (`weather/weather.sh`, `extensions/vreme/`)
