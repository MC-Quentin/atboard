#!/usr/bin/env bash
# Atboard — la page de CE dossier, à l'essai À CÔTÉ de celle qui est en service, qui ne bouge pas.
#
#   sudo ./essai.sh [--config /etc/atboard/<nom>.toml] [--port 9443] [--lab] lance, ou relance après une modification
#   sudo ./essai.sh [--config …] [--port …] stop
#   ./essai.sh [--config …] [--port …] --a-blanc [stop]                      dit ce qui serait lancé, ne change rien
#
#   la page → https://dev.<domaine>:<port>      l'app du projet, s'il en sert une → le port suivant
#   --lab : propose le Lab pour cet essai si le projet ne le règle pas.
#   --port : un second essai à côté du premier (PORT=… dans l'environnement vaut aussi).
#   --config : inutile quand la machine n'a qu'une installation.
#
# Les réglages sont ceux de l'installation ; le code, celui de ce dossier. Trois unités passagères, leurs sockets et leur
# nginx sous /run/<préfixe>-essai : rien n'est posé ailleurs, tout s'arrête seul au bout de 12 h (installation/essai.py).
# Vraies données, vraies actions : « Fusionner » fusionne. Mêmes réseaux et même session que la page en service.
set -euo pipefail
ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON=/usr/bin/python3

usage() { sed -n '2,11p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }
refus() {
  echo "✗ $1." >&2
  exit "${2:-1}"
}

CONFIG=""
ARGS=()
[ -z "${PORT:-}" ] || ARGS+=(--port "$PORT")
while [ $# -gt 0 ]; do
  case "$1" in
    --config)
      [ $# -ge 2 ] || refus "--config attend un fichier de réglages" 2
      CONFIG="$2"
      shift 2
      ;;
    --config=*)
      CONFIG="${1#--config=}"
      shift
      ;;
    --port)
      [ $# -ge 2 ] || refus "--port attend un numéro" 2
      ARGS+=(--port "$2")
      shift 2
      ;;
    --port=*)
      ARGS+=(--port "${1#--port=}")
      shift
      ;;
    --a-blanc | --lab | stop)
      ARGS+=("$1")
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *) refus "argument inconnu : « $1 » (--config FICHIER, --port N, --lab, --a-blanc, stop)" 2 ;;
  esac
done

"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null || refus "il faut Python 3.11 ou plus à $PYTHON"
if [ -n "$CONFIG" ]; then
  [ -f "$CONFIG" ] && [ -r "$CONFIG" ] || refus "le fichier de réglages ne se lit pas : $CONFIG" 2
  ATBOARD_CONFIG="$(cd "$(dirname "$CONFIG")" && pwd)/$(basename "$CONFIG")"
  export ATBOARD_CONFIG
fi
exec "$PYTHON" -B "$ICI/installation/essai.py" ${ARGS[@]+"${ARGS[@]}"}
