#!/usr/bin/env bash
# Refait afficheur.zip : Firefox Profiler à un commit fixé, plus atboard.patch. À lancer par qui change l'un des deux, jamais à l'installation.
#
#   ./construire.sh <dossier de travail, vide>     il faut git, Node 24 et npm ; 500 Mo de place, quelques minutes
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
python3 -I "$ICI/empaqueter.py" dist "$ICI/afficheur.zip"
