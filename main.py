from __future__ import annotations

import csv
import re
import sys
from typing import Dict, Iterable, List, Sequence, Tuple
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.volby.cz/pls/ps2017nss/"
TIMEOUT = 20
TARGETS = ["Voliči v seznamu", "Vydané obálky", "Platné hlasy"]


def normalize(text: str) -> str:
    return " ".join(text.replace("\xa0", " ").split())


def parse_int(text: str) -> int:
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else 0


def get_soup(url: str, session: requests.Session) -> BeautifulSoup:
    response = session.get(url, timeout=TIMEOUT)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def expand_table(table: BeautifulSoup) -> List[List[str]]:
    grid: List[List[str]] = []
    for r_idx, row in enumerate(table.find_all("tr")):
        while len(grid) <= r_idx:
            grid.append([])
        col = 0
        for cell in row.find_all(["th", "td"]):
            while col < len(grid[r_idx]) and grid[r_idx][col] is not None:
                col += 1
            colspan = int(cell.get("colspan", 1))
            rowspan = int(cell.get("rowspan", 1))
            text = normalize(cell.get_text())
            for r_off in range(rowspan):
                while len(grid) <= r_idx + r_off:
                    grid.append([])
                row_grid = grid[r_idx + r_off]
                while len(row_grid) < col + colspan:
                    row_grid.append(None)
                for c_off in range(colspan):
                    row_grid[col + c_off] = text
            col += colspan
    return grid


def find_summary(grid: List[List[str]]) -> Tuple[int, int, int]:
    header_idx = None
    col_map: Dict[str, int] = {}
    for r_idx, row in enumerate(grid):
        for c_idx, cell in enumerate(row):
            if cell in TARGETS:
                col_map[cell] = c_idx
                header_idx = r_idx
    if header_idx is None or len(col_map) < 3:
        return 0, 0, 0
    data_rows = grid[header_idx + 1 :]
    row = next(
        (r for r in data_rows if r and normalize(r[0] or "").lower() == "celkem"),
        None,
    )
    if row is None:
        row = next((r for r in data_rows if any(parse_int(c) for c in r if c)), None)
    if row is None:
        return 0, 0, 0
    registered = parse_int(row[col_map[TARGETS[0]]] if col_map[TARGETS[0]] < len(row) else "")
    envelopes = parse_int(row[col_map[TARGETS[1]]] if col_map[TARGETS[1]] < len(row) else "")
    valid = parse_int(row[col_map[TARGETS[2]]] if col_map[TARGETS[2]] < len(row) else "")
    return registered, envelopes, valid


def extract_summary(soup: BeautifulSoup) -> Tuple[int, int, int]:
    for table in soup.find_all("table"):
        if "Voliči v seznamu" not in table.get_text():
            continue
        registered, envelopes, valid = find_summary(expand_table(table))
        if any([registered, envelopes, valid]):
            return registered, envelopes, valid
    text = soup.get_text("\n")
    for raw_line in text.splitlines():
        line = normalize(raw_line)
        if re.match(r"^\d+\s+\d+\s+\d+,\d+\s+\d+\s+\d+", line):
            parts = line.split()
            if len(parts) >= 9:
                return parse_int(parts[3]), parse_int(parts[4]), parse_int(parts[7])
    return 0, 0, 0


def extract_municipalities(url: str, session: requests.Session) -> List[Tuple[str, str, str]]:
    soup = get_soup(url, session)
    municipalities: List[Tuple[str, str, str]] = []
    for row in soup.find_all("tr"):
        cells = row.find_all("td")
        if len(cells) < 2:
            continue
        code_link = cells[0].find("a")
        if not code_link:
            continue
        code_text = normalize(code_link.get_text())
        if not code_text.isdigit():
            continue
        name_cell = cells[1]
        name_link = name_cell.find("a")
        name_text = normalize(name_link.get_text()) if name_link else normalize(name_cell.get_text())
        detail_url = urljoin(BASE_URL, code_link.get("href", ""))
        municipalities.append((code_text, name_text, detail_url))
    return municipalities


def extract_parties(soup: BeautifulSoup) -> List[Tuple[str, int]]:
    parties: Dict[int, Tuple[str, int]] = {}
    for table in soup.find_all("table"):
        headers = [normalize(th.get_text()) for th in table.find_all("th")]
        if "Strana" not in headers or not any("Platné hlasy" in h for h in headers):
            continue
        for row in table.find_all("tr"):
            cells = row.find_all("td")
            if len(cells) < 3:
                continue
            number_text = normalize(cells[0].get_text())
            if not number_text.isdigit():
                continue
            number = int(number_text)
            name = normalize(cells[1].get_text())
            votes = parse_int(cells[2].get_text())
            parties[number] = (name, votes)
    return [parties[num] for num in sorted(parties)]


def scrape_municipality(
    code: str, name: str, url: str, session: requests.Session
) -> Tuple[str, str, int, int, int, List[Tuple[str, int]]]:
    soup = get_soup(url, session)
    registered, envelopes, valid = extract_summary(soup)
    parties = extract_parties(soup)
    return code, name, registered, envelopes, valid, parties


def write_csv(
    output_path: str,
    rows: Iterable[Tuple[str, str, int, int, int, List[Tuple[str, int]]]],
    party_names: Sequence[str],
) -> None:
    header = ["code", "name", "registered", "envelopes", "valid", *party_names]
    with open(output_path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for code, name, registered, envelopes, valid, parties in rows:
            party_map = {party: votes for party, votes in parties}
            row = [code, name, registered, envelopes, valid]
            row.extend(party_map.get(party, 0) for party in party_names)
            writer.writerow(row)


def main(argv: Sequence[str]) -> int:
    if len(argv) != 3:
        print("Usage: python main.py <district_url> <output.csv>")
        return 1
    district_url = argv[1]
    output_path = argv[2]
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (Election scraper)"})
    municipalities = extract_municipalities(district_url, session)
    if not municipalities:
        print("No municipalities found. Check the URL.")
        return 1
    first = municipalities[0]
    _, _, _, _, _, first_parties = scrape_municipality(*first, session)
    party_names = [name for name, _ in first_parties]
    results = [scrape_municipality(code, name, url, session) for code, name, url in municipalities]
    write_csv(output_path, results, party_names)
    print(f"Saved: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
