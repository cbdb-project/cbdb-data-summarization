"""Download the newest CBDB SQLite snapshot from the Hugging Face history folder.

Layout of https://huggingface.co/datasets/cbdb/cbdb-sqlite/tree/main/history :
    history/cbdb_YYYYMM/cbdb_YYYYMMDD.zip  ->  cbdb_YYYYMMDD.sqlite3 (+ .json)

The database is extracted to ./cbdb_sqlite/cbdb_YYYYMMDD.sqlite3; older
cbdb_*.sqlite3 / cbdb_*.zip files there are removed, so
glob("./cbdb_sqlite/cbdb_*.sqlite3") finds exactly one file.

Set the HF_ENDPOINT environment variable (e.g. https://hf-mirror.com) to use a mirror.
"""
import glob
import os
import re
import shutil
import zipfile

import requests

REPO = "datasets/cbdb/cbdb-sqlite"
ENDPOINT = os.environ.get("HF_ENDPOINT", "https://huggingface.co").rstrip("/")
MONTH_RE = re.compile(r"^history/cbdb_(\d{6})$", re.IGNORECASE)
ZIP_RE = re.compile(r"/cbdb_(\d{8})\.zip$", re.IGNORECASE)


def _list(path):
    r = requests.get(f"{ENDPOINT}/api/{REPO}/tree/main/{path}", timeout=60)
    r.raise_for_status()
    return r.json()


def find_latest_zip():
    """Return the repo path of the newest history/cbdb_YYYYMM/cbdb_YYYYMMDD.zip."""
    months = sorted(
        (m.group(1), e["path"])
        for e in _list("history")
        if e["type"] == "directory" and (m := MONTH_RE.match(e["path"]))
    )
    # Newest month first; fall back to an earlier month if a folder has no zip yet.
    for _, month_path in reversed(months):
        zips = sorted(
            (m.group(1), e["path"])
            for e in _list(month_path)
            if e["type"] == "file" and (m := ZIP_RE.search(e["path"]))
        )
        if zips:
            return zips[-1][1]
    raise RuntimeError("No cbdb_YYYYMMDD.zip found under history/")


def fetch_latest_cbdb(download_dir="./cbdb_sqlite"):
    """Download (if needed) the newest snapshot, extract its .sqlite3, return its path."""
    zip_repo_path = find_latest_zip()
    zip_name = zip_repo_path.rsplit("/", 1)[-1]
    local_zip = os.path.join(download_dir, zip_name)
    print("Latest snapshot:", zip_repo_path)
    os.makedirs(download_dir, exist_ok=True)

    if not os.path.isfile(local_zip):
        url = f"{ENDPOINT}/{REPO}/resolve/main/{zip_repo_path}?download=true"
        tmp = local_zip + ".part"
        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    f.write(chunk)
        os.replace(tmp, local_zip)
        print("Downloaded:", local_zip)
    else:
        print("Already downloaded:", local_zip)

    # Remove older snapshots so only the newest one is left.
    for old in glob.glob(os.path.join(download_dir, "cbdb_*.sqlite3")) + \
               glob.glob(os.path.join(download_dir, "cbdb_*.zip")):
        if os.path.abspath(old) != os.path.abspath(local_zip):
            os.remove(old)

    with zipfile.ZipFile(local_zip) as z:
        member = next(n for n in z.namelist() if n.lower().endswith(".sqlite3"))
        db_path = os.path.join(download_dir, os.path.basename(member))
        with z.open(member) as src, open(db_path, "wb") as dst:
            shutil.copyfileobj(src, dst, length=1 << 20)
    print("Extracted:", db_path)
    return db_path


if __name__ == "__main__":
    fetch_latest_cbdb()
