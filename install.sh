#!/usr/bin/env bash
# Atboard — l'installation de l'outil pour un projet. Relançable : c'est aussi la mise à jour.
#
#   sudo ./install.sh --config /etc/atboard/<nom>.toml [--nginx] [--a-blanc | --verifier]
#
#   --config   les réglages de CETTE installation (le modèle : installation/reglages.exemple.toml). Une installation =
#              un fichier de réglages et un préfixe : deux installations n'ont en commun que ce que la machine porte ([charge]).
#   --nginx    rend aussi la configuration de nginx, la vérifie (`nginx -t`), la pose et recharge nginx.
#   --a-blanc  dit tout ce qui serait fait, et ne change RIEN (ni root ni `sudo` : c'est ce que lancent les tests).
#   --verifier essaie pour de vrai ce que l'outil demandera à la machine (tmux, systemd, git, GitHub, les programmes d'agents), sans
#              rien installer ; `atboard verifier` le refait ensuite. En root, pour tout essayer.
#
# À lancer en root : l'outil mesure les cgroups, lance des unités et un tmux ; la v0.1 tourne en root.
#
# Ce qui est fait, dans l'ordre (installation/installer.py) : ce qu'il faut à la machine, essayé ; le code, d'un bloc dans un
# dossier daté ; les unités de systemd ; la page redémarrée, qui doit répondre ; les crochets du dépôt du projet ; les
# minuteurs. Tout ou rien : au premier échec, l'ancienne version reprend, et la dernière ligne dit pourquoi (« ✗ … ; … »).
#
# Aucun identifiant n'est lu ni écrit : chacun connecte lui-même ses comptes d'agents (de la page, ou d'un terminal par la commande que la
# fin rappelle) et GitHub (`gh auth login`), et choisit le mot de passe de la page (`atboard acces`).
set -euo pipefail
ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON=/usr/bin/python3 # celui des lanceurs de bin/ et des unités

usage() { sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }
refus() {
  echo "✗ $1 ; rien n'est changé." >&2
  exit "${2:-1}"
}

CONFIG="${ATBOARD_CONFIG:-}"
ARGS=()
PROGRAMME=installer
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
    --nginx | --a-blanc)
      ARGS+=("$1")
      shift
      ;;
    --verifier)
      PROGRAMME=verifier
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *) refus "argument inconnu : « $1 » (--config FICHIER, --nginx, --a-blanc, --verifier)" 2 ;;
  esac
done

[ "$PROGRAMME" = installer ] || [[ " ${ARGS[*]-} " != *" --a-blanc "* ]] || refus "--a-blanc ou --verifier : l'un dit, l'autre essaie" 2
[ -n "$CONFIG" ] || refus "dis quels réglages installer : --config /etc/atboard/<nom>.toml (le modèle : installation/reglages.exemple.toml)" 2
[ -f "$CONFIG" ] && [ -r "$CONFIG" ] || refus "le fichier de réglages ne se lit pas : $CONFIG" 2
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null \
  || refus "il faut Python 3.11 ou plus à $PYTHON (les réglages sont en TOML, et les lanceurs de l'outil s'y adressent)"

ATBOARD_CONFIG="$(cd "$(dirname "$CONFIG")" && pwd)/$(basename "$CONFIG")"
export ATBOARD_CONFIG
# -u : chaque ligne sort quand elle est dite, même vers un fichier ou `tee` ; sinon la conclusion y passerait devant tout le reste.
exec "$PYTHON" -B -u "$ICI/installation/$PROGRAMME.py" ${ARGS[@]+"${ARGS[@]}"}
