#!/usr/bin/env python3
"""
enrich_metadata.py
Robust metadata enrichment using Crossref DOI (extracted from first pages of PDF).
Outputs metadata_crossref.json and enrich.log with per-file status and errors.
"""

import os
import re
import json
import requests
import argparse
import logging
from pathlib import Path

try:
    from PyPDF2 import PdfReader
except Exception as e:
    raise SystemExit("PyPDF2 is required. Install with: pip install PyPDF2") from e

# -----------------------
# Config / Defaults
# -----------------------
DEFAULT_PDF_FOLDER = "./pdfs"
OUTPUT_FILE = "metadata_crossref.json"
LOG_FILE = "enrich.log"
EXTRACT_PAGES = 2  # how many pages to read for DOI extraction
DOI_REGEX = r"10\.\d{4,9}/[-._;()/:A-Z0-9]+"

# -----------------------
# Logging
# -----------------------
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.DEBUG,
    format="%(asctime)s %(levelname)s: %(message)s",
)
console = logging.StreamHandler()
console.setLevel(logging.INFO)
formatter = logging.Formatter("%(levelname)s: %(message)s")
console.setFormatter(formatter)
logging.getLogger("").addHandler(console)

# -----------------------
# Helpers
# -----------------------
def extract_pdf_text(pdf_path, pages=EXTRACT_PAGES):
    """Extract text from the first `pages` pages of a PDF. Return text and page count."""
    try:
        reader = PdfReader(str(pdf_path))
        num_pages = len(reader.pages)
        text_pieces = []
        for i, page in enumerate(reader.pages[:pages]):
            try:
                page_text = page.extract_text()
            except Exception:
                page_text = None
            if page_text:
                text_pieces.append(page_text)
        return "\n".join(text_pieces), num_pages
    except Exception as e:
        logging.exception("Failed to read PDF: %s", pdf_path)
        return "", 0

def extract_doi(text):
    """Return normalized DOI or None."""
    if not text:
        return None
    m = re.search(DOI_REGEX, text, re.I)
    return m.group(0).strip().lower() if m else None

def fetch_metadata_crossref(doi, timeout=12):
    """Fetch metadata for DOI from Crossref. Returns dict or None."""
    if not doi:
        return None
    try:
        url = f"https://api.crossref.org/works/{doi}"
        headers = {"Accept": "application/json", "User-Agent": "ThesisMetadataScript/1.0 (mailto:you@example.com)"}
        r = requests.get(url, headers=headers, timeout=timeout)
        if r.status_code == 200:
            data = r.json().get("message", {})
            # extract year robustly
            year = None
            for key in ("published-print", "published-online", "created", "issued"):
                if key in data:
                    parts = data[key].get("date-parts", [[None]])
                    year = parts[0][0]
                    if year:
                        break
            return {
                "DOI": data.get("DOI"),
                "title": (data.get("title") or [""])[0],
                "authors": [f"{a.get('given','').strip()} {a.get('family','').strip()}".strip()
                            for a in data.get("author", [])] if data.get("author") else [],
                "publicationYear": year,
                "journal": (data.get("container-title") or [""])[0],
                "publisher": data.get("publisher"),
                "volume": data.get("volume"),
                "issue": data.get("issue"),
                "pages": data.get("page"),
                "type": data.get("type"),
                "url": data.get("URL"),
                "abstract": data.get("abstract", "")
            }
        else:
            logging.warning("Crossref returned status %s for DOI %s", r.status_code, doi)
            return None
    except requests.RequestException as e:
        logging.exception("Network error when calling Crossref for DOI %s", doi)
        return None
    except Exception:
        logging.exception("Unexpected error when calling Crossref for DOI %s", doi)
        return None

# -----------------------
# Main
# -----------------------
def main(pdf_folder):
    pdf_folder = Path(pdf_folder)
    if not pdf_folder.exists() or not pdf_folder.is_dir():
        logging.error("PDF folder does not exist: %s", pdf_folder)
        raise SystemExit(1)

    pdf_files = sorted([p for p in pdf_folder.iterdir() if p.suffix.lower() == ".pdf"])
    if not pdf_files:
        logging.error("No PDF files found in folder: %s", pdf_folder)
        raise SystemExit(1)

    results = []
    for pdf in pdf_files:
        logging.info("Processing: %s", pdf.name)
        entry = {
            "pdf_file": str(pdf),
            "status": "pending",
            "error": None,
            "num_pages": None,
            "extracted_doi": None,
            "metadata": None
        }

        try:
            text, num_pages = extract_pdf_text(pdf)
            entry["num_pages"] = num_pages

            if not text:
                entry["status"] = "no_text"
                entry["error"] = "No extractable text (possible scanned PDF)."
                logging.warning("No text extracted from %s (maybe scanned)", pdf.name)
                results.append(entry)
                continue

            doi = extract_doi(text)
            entry["extracted_doi"] = doi
            if not doi:
                entry["status"] = "no_doi"
                entry["error"] = "DOI not found in first pages."
                logging.warning("DOI not found in %s", pdf.name)
                results.append(entry)
                continue

            # fetch metadata from Crossref
            meta = fetch_metadata_crossref(doi)
            if not meta:
                entry["status"] = "crossref_failed"
                entry["error"] = f"Crossref returned no metadata for DOI {doi}"
                logging.warning("Crossref failed for DOI %s (file: %s)", doi, pdf.name)
                results.append(entry)
                continue

            entry["status"] = "ok"
            entry["metadata"] = meta
            logging.info("Metadata OK for %s (DOI: %s)", pdf.name, doi)

        except Exception as e:
            entry["status"] = "error"
            entry["error"] = str(e)
            logging.exception("Unhandled error processing %s", pdf.name)

        results.append(entry)

    # Save results
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    logging.info("Saved results to %s", OUTPUT_FILE)
    logging.info("Done. See %s for logs.", LOG_FILE)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Enrich PDF metadata using Crossref DOI.")
    parser.add_argument("--pdf-folder", "-p", default=DEFAULT_PDF_FOLDER, help="Folder containing PDFs (default ./pdfs)")
    args = parser.parse_args()
    try:
        main(args.pdf_folder)
    except SystemExit:
        raise
    except Exception:
        logging.exception("Fatal error in script")
        raise
