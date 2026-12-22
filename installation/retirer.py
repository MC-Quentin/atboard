#!/usr/bin/python3
"""Retirer l'installation d'Atboard pour un projet, sans rien perdre : ce que lance `atboard projet retirer`.

    ATBOARD_CONFIG=/etc/atboard/<nom>.toml python3 installation/retirer.py [--a-blanc]

Ses services s'arrêtent, ses unités et sa commande partent, ses crochets quittent le dépôt du projet, et ses réglages sont mis de
côté (`<dossier des réglages>/retires/`). Restent, et c'est dit : le dépôt et ses worktrees, l'état de l'outil (les tâches, les conversations,
les jetons), le code installé. Remettre le fichier de réglages à sa place et relancer `install.sh` retrouve tout.

Une installation qui porte la page d'autres projets ne se retire pas : ils n'auraient plus d'adresse.
"""

import argparse
import json
import os
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))

from atboard.socle import reglages, voisins  # noqa: E402
from installation import crochets, machine, rendre  # noqa: E402

SYSTEMD = "/etc/systemd/system"


def _crochets(m):
    """Nos deux crochets de Claude Code et le garde-fou de git : sans l'outil, ils arrêteraient toute session qui demande un worktree."""
    for nom in ("settings.json", "settings.local.json"):
        chemin = f"{reglages.MAIN}/.claude/{nom}"
        try:
            donnees = json.loads(m.lire(chemin) or "{}")
        except ValueError:
            continue
        restent = crochets.sans_les_notres(donnees)
        if restent != donnees:
            m.ecrire(chemin, json.dumps(restent, ensure_ascii=False, indent=2) + "\n")
    garde_fou = crochets.garde_fou_pose(m)
    if garde_fou:
        m.effacer(garde_fou)


def retirer(m):
    m.sortie(f"Atboard {reglages.VERSION} — retirer l'installation « {reglages.PREFIXE} » du projet {reglages.PROJET}")
    if not reglages.CHEZ and voisins.projets():
        raise machine.Refus("cette installation a la page d'autres projets : retire-les d'abord")
    unites = [nom for nom in rendre.unites() if m.existe(f"{SYSTEMD}/{nom}")]
    m.titre("Ses services")
    if unites:
        servies = [nom for nom in unites if "@." not in nom]
        m.lancer(["systemctl", "stop", reglages.RC_UNITE.format("*")], "", tolere=True)
        m.lancer(["systemctl", "disable", "--now", *servies], "ses services ne s'arrêtent pas")
        for nom in unites:
            m.effacer(f"{SYSTEMD}/{nom}")
        m.lancer(["systemctl", "daemon-reload"], "systemd ne relit pas ses unités")
    m.titre("Le dépôt du projet")
    _crochets(m)
    m.titre("Sa commande et ses réglages")
    commande = m.ici(reglages.ATBOARD)
    if os.path.islink(commande) and os.readlink(commande).startswith(m.ici(reglages.INSTALLATION) + "/"):
        m.effacer(reglages.ATBOARD)
    config = os.path.abspath(reglages.CONFIG)
    texte = m.lire(config)
    if texte is not None:
        m.ecrire(f"{os.path.dirname(config)}/retires/{os.path.basename(config)}", texte, 0o600)
        m.effacer(config)
    m.sortie(f"\nRetiré. Restent : {reglages.MAIN}, {reglages.WT_ROOT}, {reglages.STATE} et {reglages.INSTALLATION}.")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="retirer.py", add_help=False)
    p.add_argument("--a-blanc", action="store_true")
    a = p.parse_args(argv)
    if not reglages.CONFIG:
        print("✗ aucun fichier de réglages (ATBOARD_CONFIG) ; rien n'est changé.", file=sys.stderr)
        return 2
    if not a.a_blanc and os.geteuid() != 0:
        print("✗ à lancer en root ; rien n'est changé.", file=sys.stderr)
        return 1
    m = machine.Machine(a_blanc=a.a_blanc)
    try:
        return retirer(m)
    except (machine.Refus, OSError) as exc:
        m.defaire()
        print(f"✗ {exc} ; ce qui avait été retiré est remis.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
