"""PaySim: fetch the public dataset once, and record exactly where it came from (PLAN 1.12).

PaySim is a synthetic mobile-money dataset (Lopez-Rojas, Elmir & Axelsson, EMSS 2016),
published on Kaggle as ealaxi/paysim1 under CC BY-SA 4.0. KYA takes only *shapes* from it
(design p.18, p.25; assumption B12): how amounts spread, when in the day people pay, how
many senders a receiver has, and how fraud cashes out. The shapes are extracted by
paysim_profile.py; this file only gets the data.

How fetching works:

1. Ask Kaggle's public API for the dataset's metadata: title, creator, licence, version.
   Refuse to go on if the licence isn't the one we checked in PLAN 0.11.
2. Download the dataset's zip from Kaggle's public download endpoint. It needs no account:
   Kaggle answers with a redirect to its own storage. The zip goes to data/external/paysim/,
   which git ignores: the raw file is never committed (licences.md).
3. Unpack the one CSV inside, and take the SHA-256 of both the zip and the CSV.
4. Write paysim_source.json next to this file (committed): where it came from, when, the
   sizes and hashes, the licence and the citation the author asks for. Anyone can fetch
   again and check they have byte for byte the same file.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "external" / "paysim"  # git-ignored
SOURCE_FILE = Path(__file__).with_name("paysim_source.json")

KAGGLE_DATASET = "ealaxi/paysim1"
DATASET_PAGE = f"https://www.kaggle.com/datasets/{KAGGLE_DATASET}"
METADATA_URL = f"https://www.kaggle.com/api/v1/datasets/view/{KAGGLE_DATASET}"
DOWNLOAD_URL = f"https://www.kaggle.com/api/v1/datasets/download/{KAGGLE_DATASET}"
EXPECTED_LICENCE = "CC BY-SA 4.0"  # checked in PLAN 0.11 (docs/decisions/licences.md)

# The citation exactly as the dataset's author asks for it on the Kaggle page.
CITATION = (
    'E. A. Lopez-Rojas, A. Elmir, and S. Axelsson. "PaySim: A financial mobile money '
    'simulator for fraud detection". In: The 28th European Modeling and Simulation '
    "Symposium-EMSS, Larnaca, Cyprus. 2016"
)

INDIA = timezone(timedelta(hours=5, minutes=30), "IST")
CHUNK = 1 << 20  # read and hash 1 MiB at a time, so a 500 MB file never sits in memory


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while block := file.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def fetch_metadata(client: httpx.Client) -> dict[str, Any]:
    """Kaggle's public description of the dataset, checked against what PLAN 0.11 found."""
    response = client.get(METADATA_URL)
    response.raise_for_status()
    metadata = response.json()
    if metadata.get("licenseName") != EXPECTED_LICENCE:
        raise RuntimeError(
            f"PaySim's licence is now {metadata.get('licenseName')!r}, not {EXPECTED_LICENCE!r}: "
            "stop and re-check docs/decisions/licences.md before using it"
        )
    return metadata


def download(client: httpx.Client, target: Path) -> None:
    """Stream the zip to disk, printing progress every 50 MiB."""
    partial = target.with_suffix(".part")  # a cut-off download never looks finished
    with client.stream("GET", DOWNLOAD_URL) as response:
        response.raise_for_status()
        written = 0
        with partial.open("wb") as file:
            for block in response.iter_bytes(CHUNK):
                file.write(block)
                written += len(block)
                if written % (50 * CHUNK) < len(block):
                    print(f"  {written / CHUNK:,.0f} MiB")
    partial.replace(target)


def unpack_csv(zip_path: Path) -> Path:
    """Extract the one CSV inside the zip into the same folder."""
    with zipfile.ZipFile(zip_path) as archive:
        names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if len(names) != 1:
            raise RuntimeError(f"expected one CSV in the PaySim zip, found {names}")
        # Only the base name is used, so a path inside the zip can't write outside RAW_DIR.
        csv_path = zip_path.parent / Path(names[0]).name
        with archive.open(names[0]) as source, csv_path.open("wb") as target:
            while block := source.read(CHUNK):
                target.write(block)
    return csv_path


def source_record(metadata: dict[str, Any], zip_path: Path, csv_path: Path) -> dict[str, Any]:
    """What paysim_source.json says: enough to fetch the same bytes again and prove it."""
    return {
        "dataset": KAGGLE_DATASET,
        "title": metadata.get("title"),
        "creator": metadata.get("creatorName"),
        "licence": metadata.get("licenseName"),
        "kaggle_version": metadata.get("currentVersionNumber"),
        "kaggle_last_updated": metadata.get("lastUpdated"),
        "kaggle_total_bytes": metadata.get("totalBytes"),
        "dataset_page": DATASET_PAGE,
        "metadata_url": METADATA_URL,
        "download_url": DOWNLOAD_URL,
        "fetched_at": datetime.now(INDIA).isoformat(timespec="seconds"),
        "zip": {
            "name": zip_path.name,
            "bytes": zip_path.stat().st_size,
            "sha256": sha256_of(zip_path),
        },
        "csv": {
            "name": csv_path.name,
            "bytes": csv_path.stat().st_size,
            "sha256": sha256_of(csv_path),
        },
        "citation": CITATION,
        "raw_location": "data/external/paysim/ (git-ignored; never committed)",
    }


def fetch_paysim(raw_dir: Path = RAW_DIR, source_file: Path = SOURCE_FILE) -> dict[str, Any]:
    """Fetch PaySim into raw_dir and write its source record. Returns the record."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(60.0)) as client:
        print(f"Reading Kaggle's metadata for {KAGGLE_DATASET} ...")
        metadata = fetch_metadata(client)
        # Kaggle's own words, kept beside the raw file for the provenance report.
        (raw_dir / "kaggle_metadata.json").write_text(
            json.dumps(metadata, indent=2, ensure_ascii=True), encoding="utf-8", newline="\n"
        )
        zip_path = raw_dir / "paysim1.zip"
        print(f"Downloading {DOWNLOAD_URL} ...")
        download(client, zip_path)
    print("Unpacking the CSV and taking SHA-256 hashes ...")
    csv_path = unpack_csv(zip_path)
    record = source_record(metadata, zip_path, csv_path)
    source_file.write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    return record
