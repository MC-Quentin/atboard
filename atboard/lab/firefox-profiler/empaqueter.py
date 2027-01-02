"""`python3 -I empaqueter.py <dist> <archive>` : ce qui sert, et rien d'autre, dans une archive qui ne change que si son contenu change."""

import os
import sys
import zipfile

LANGUES = ("en-US", "fr")
SANS = ("_headers", "_redirects", "robots.txt", "contribute.json", "sw.js")


def garder(nom):
    return nom not in SANS and not nom.endswith(".map") and (not nom.startswith("locales/") or nom.split("/")[1] in LANGUES)


def main(dist, archive):
    noms = sorted(os.path.relpath(os.path.join(d, f), dist) for d, _, fichiers in os.walk(dist) for f in fichiers)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for nom in filter(garder, noms):
            with open(os.path.join(dist, nom), "rb") as f:
                z.writestr(zipfile.ZipInfo(nom, (1980, 1, 1, 0, 0, 0)), f.read(), zipfile.ZIP_DEFLATED)
    print(f"{archive} : {os.path.getsize(archive) / 1e6:.1f} Mo")


main(*sys.argv[1:])
