"""Utility script to produce a portable zip release of UniversalScraper."""

import os
import shutil
import zipfile
from pathlib import Path

def create_portable_zip():
    dist_dir = Path("dist/UniversalScraper").resolve()
    if not dist_dir.exists():
        print("dist/UniversalScraper not found. Run PyInstaller first.")
        return

    output_zip = Path("dist/UniversalScraper-v1.0.0-windows-x64.zip").resolve()
    print(f"Creating portable zip: {output_zip}...")
    
    with zipfile.ZipFile(output_zip, "w", zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(dist_dir):
            for file in files:
                full_path = Path(root) / file
                rel_path = full_path.relative_to(dist_dir.parent)
                zipf.write(full_path, rel_path)

    print(f"Successfully packaged {output_zip.name} ({output_zip.stat().st_size / (1024*1024):.2f} MB)")

if __name__ == "__main__":
    create_portable_zip()
