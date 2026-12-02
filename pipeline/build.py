"""Cloudflare build step: copy site files from the data branch. No API calls."""
import io
import re
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

import pages

REPO = "t4zc4t/parc-ferme"
URL = f"https://codeload.github.com/{REPO}/tar.gz/"
OUT = Path(__file__).resolve().parent.parent / "site" / "data"


def data_head():
    """the data branch's newest commit, read straight from git so no cache can lag behind;
    a branch tarball can be a few minutes stale right after the updater pushes"""
    try:
        req = urllib.request.Request(f"https://github.com/{REPO}.git/info/refs?service=git-upload-pack",
                                     headers={"User-Agent": "git/2"})
        with urllib.request.urlopen(req, timeout=30) as res:
            for line in res.read().decode("utf-8", "replace").splitlines():
                m = re.search(r"([0-9a-f]{40}) refs/heads/data$", line)
                if m:
                    return m.group(1)
    except Exception as err:
        print(f"couldn't read the data branch head ({err}), using the branch tarball")
    return None


def download():
    head = data_head()
    url = URL + (head or "refs/heads/data")
    print(f"data from {head or 'the data branch'}")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=60) as res:
                return res.read()
        except Exception as err:
            if attempt == 3:
                sys.exit(f"could not download the data branch: {err}")
            time.sleep(5 * (attempt + 1))


MAX_FILE = 5 * 1024 * 1024      # no single data file is anywhere near this
ALLOWED = {".json"}


def safe_target(name):
    """None unless it's a json file, or a share image, under site/"""
    parts = Path(name).parts
    # skip the <repo>-data/ top folder
    if len(parts) < 3 or parts[1] != "site":
        return None
    rel = parts[2:]
    if any(p in ("", ".", "..") or "\\" in p or ":" in p for p in rel):
        return None
    target = OUT.joinpath(*rel).resolve()
    if OUT.resolve() not in target.parents:
        return None
    # json everywhere, png only for the share images
    if target.suffix not in ALLOWED and not (target.suffix == ".png" and rel[0] == "og"):
        return None
    return target


def main():
    blob = download()
    count = 0
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        for member in tar.getmembers():
            # plain files only, no links
            if not member.isfile() or member.size > MAX_FILE:
                continue
            target = safe_target(member.name)
            if target is None:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(tar.extractfile(member).read())
            count += 1
    if not (OUT / "home.json").exists():
        sys.exit("the data branch has no site files yet")
    print(f"copied {count} data files")
    pages.build()


if __name__ == "__main__":
    main()
