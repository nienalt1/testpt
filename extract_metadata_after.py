import os
import json
from PyPDF2 import PdfReader

PDF_FOLDER = "./pdfs_enriched"
OUTPUT_FILE = "metadata_after.json"

def extract_metadata(pdf_path):
    try:
        reader = PdfReader(pdf_path)
        info = reader.metadata
        if not info:
            return {}

        metadata = {k.strip("/"): v for k, v in info.items() if v}
        return metadata
    except Exception as e:
        print(f"⚠️ Error reading {pdf_path}: {e}")
        return {}

def main():
    results = []
    for file in os.listdir(PDF_FOLDER):
        if file.lower().endswith(".pdf"):
            path = os.path.join(PDF_FOLDER, file)
            metadata = extract_metadata(path)
            results.append({
                "file": file,
                "metadata": metadata
            })
            print(f"📘 AFTER: {file}")
            if metadata:
                for key, value in metadata.items():
                    print(f"   {key}: {value}")
            else:
                print("   (No metadata found)")
            print("-" * 50)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=4, ensure_ascii=False)

    print(f"\n✅ Metadata extracted and saved to {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
