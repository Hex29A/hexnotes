"""Vendor files are cache-first in the service worker, so a rebuilt file must get a new name.

1.49 rebuilt the CodeMirror bundle under its old name; phones that had the old
file cached got the new page next to the old bundle, the editor setup threw
and the login button did nothing. These checks make that mistake fail here.
"""
import hashlib
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "static"


def _bundle_refs():
    html = (STATIC / "index.html").read_text()
    sw = (STATIC / "sw.js").read_text()
    return (re.findall(r'/vendor/(codemirror-[^"\']+\.js)', html),
            re.findall(r'/vendor/(codemirror-[^"\']+\.js)', sw))


def test_page_and_service_worker_name_the_same_existing_bundle():
    in_html, in_sw = _bundle_refs()
    assert len(in_html) == 1 and in_html == in_sw
    assert (STATIC / "vendor" / in_html[0]).is_file()


def test_bundle_name_carries_its_content_hash():
    (name,) = _bundle_refs()[0]
    m = re.fullmatch(r"codemirror-\d+\.\d+\.\d+\.([0-9a-f]{8})\.min\.js", name)
    assert m, f"{name} should be codemirror-<version>.<sha256[:8]>.min.js"
    digest = hashlib.sha256((STATIC / "vendor" / name).read_bytes()).hexdigest()
    assert digest.startswith(m.group(1)), "bundle changed without a new file name"


def test_only_one_codemirror_bundle_is_shipped():
    assert len(list((STATIC / "vendor").glob("codemirror-*.js"))) == 1


def test_every_service_worker_precache_entry_exists():
    sw = (STATIC / "sw.js").read_text()
    block = re.search(r"const STATIC = \[(.*?)\];", sw, re.S).group(1)
    for path in re.findall(r"'(/[^']*)'", block):
        if path != "/":
            assert (STATIC / path.lstrip("/")).is_file(), path
