# Elections Scraper (2017)

## Goal
Scrape Czech parliamentary election results (2017) for any selected district
and save them into a CSV file.

## Requirements
Install dependencies from `requirements.txt`:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Usage
Run the script with two arguments:
1. URL of the selected district (from the main table).
2. Output CSV filename.

```bash
python main.py "https://www.volby.cz/pls/ps2017nss/ps32?xjazyk=CZ&xkraj=12&xnumnuts=7103" vysledky_7103.csv
```

If the arguments are missing or invalid, the script prints a usage message and exits.

## Output
The CSV contains one row per municipality with columns:
- `code`
- `name`
- `registered`
- `envelopes`
- `valid`
- each party name as a separate column (vote counts)

## Included CSV
Run the command above to generate the output CSV for the district URL you provided.
