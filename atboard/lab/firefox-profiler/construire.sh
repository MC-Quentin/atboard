#!/usr/bin/env bash
# Refait afficheur.zip : Firefox Profiler à un commit fixé, plus atboard.patch. À lancer par qui change l'un des deux, jamais à l'installation.
#
#   ./construire.sh <dossier de travail, vide>     il faut git, Node 24 et npm ; 500 Mo de place, quelques minutes
#
# Il écrit aussi afficheur.sha256, l'empreinte qu'une installation exige (lab/afficheur.py) : elle va dans le dépôt, et l'archive est jointe à la version
# publiée (docs/profileur.md, « Publier l'archive »). Deux constructions n'ont pas les mêmes octets : publie celle dont l'empreinte est commitée.
#
# Le programme d'un paquet n'est jamais lancé à l'installation (--ignore-scripts), et les versions sont celles de son yarn.lock.
set -euo pipefail
ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPOT=https://github.com/firefox-devtools/profiler.git
COMMIT=a47c2ac034472c1ff0840b960b02812fba3bee0b
TRAVAIL="${1:?dossier de travail, vide}"
[ -z "$(ls -A "$TRAVAIL" 2>/dev/null)" ] || { echo "✗ $TRAVAIL n'est pas vide." >&2; exit 2; }

mkdir -p "$TRAVAIL" && cd "$TRAVAIL"
git init -q . && git fetch -q --depth 1 "$DEPOT" "$COMMIT" && git checkout -q FETCH_HEAD
git apply "$ICI/atboard.patch"
npx --yes yarn@1.22.22 install --frozen-lockfile --ignore-scripts
export ATBOARD_BASE_PATH=/__versions/lab/afficheur ENABLE_SERVICE_WORKER=false NODE_ENV=production
node scripts/build.mjs
node scripts/build-atboard.mjs
# Ce que demandent les licences : celle de Firefox Profiler, où est sa source, ce qu'on y a changé, et les avis de ce qu'il embarque.
cp LICENSE dist/LICENCE.txt
cp "$ICI/atboard.patch" dist/atboard.patch.txt
npx --yes yarn@1.22.22 licenses list --production --json | python3 -I "$ICI/tiers.py" node_modules >dist/TIERS.txt
cat >dist/SOURCE.txt <<FIN
Firefox Profiler, Mozilla, under the Mozilla Public License 2.0 (LICENCE.txt).
Source: $DEPOT at commit $COMMIT
Modified by Atboard: atboard.patch.txt, under the same license, is the whole change.
Notices of the bundled packages: TIERS.txt.
FIN
python3 -I "$ICI/empaqueter.py" dist "$ICI/afficheur.zip"
(cd "$ICI" && sha256sum afficheur.zip >afficheur.sha256)
