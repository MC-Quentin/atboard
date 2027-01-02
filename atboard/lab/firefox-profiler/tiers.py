"""`yarn licenses list --production --json | python3 -I tiers.py <node_modules>` : les avis de tout ce que l'archive embarque. `yarn` sait les écrire, mais
passe sous silence un paquet dont le fichier de licence ne s'appelle pas « LICENSE » : ici, chacun a sa ligne, et ses textes."""

import json
import os
import re
import sys

TEXTES = re.compile(r"(?:licen[cs]e|copying|notice)", re.I)


def main(modules):
    paquets = json.loads(sys.stdin.read().strip().splitlines()[-1])["data"]["body"]
    print("Packages that may be bundled in this archive: name, version, license, source.\n")
    for nom, version, licence, source, *_ in paquets:
        print(f"{nom} {version}, {licence}, {source}")
    for nom in sorted({p[0] for p in paquets}):
        ici = os.path.join(modules, nom)
        for fichier in sorted(f for f in (os.listdir(ici) if os.path.isdir(ici) else ()) if TEXTES.match(f) and os.path.isfile(os.path.join(ici, f))):
            with open(os.path.join(ici, fichier), encoding="utf-8", errors="replace") as f:
                print(f"\n\n===== {nom}, {fichier} =====\n\n{f.read().strip()}")


main(*sys.argv[1:])
