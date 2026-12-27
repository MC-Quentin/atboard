#!/usr/bin/python3
"""Retirer l'installation d'Atboard pour un projet, sans rien perdre : ce que lance `atboard projet retirer`.

    ATBOARD_CONFIG=/etc/atboard/<nom>.toml python3 installation/retirer.py [--a-blanc]

Ses réglages sont mis de côté (`<dossier des réglages>/retires/`), ses services s'arrêtent, ses unités et sa commande partent, ses
crochets quittent le dépôt du projet. Un échec en route remet tout, services compris. Restent, et c'est dit : le dépôt et ses worktrees, l'état de l'outil (les tâches, les conversations,
les jetons), le code installé. Remettre le fichier de réglages à sa place et relancer `install.sh` retrouve tout.

Une installation qui porte la page d'autres projets ne se retire pas : ils n'auraient plus d'adresse.
"""

import argparse
import itertools
import json
import os
import signal
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))

from atboard.socle import reglages, voisins  # noqa: E402
from installation import crochets, machine, rendre  # noqa: E402

SYSTEMD = machine.SYSTEMD


def _de_cote(m, config, texte):
    """Où garder ces réglages. Un projet retiré, ajouté puis retiré encore a les deux : le premier n'est pas écrasé."""
    base = f"{os.path.dirname(config)}/retires/{os.path.basename(config).removesuffix('.toml')}"
    return next(c for n in itertools.count(1) if m.lire(c := f"{base}{f'-{n}' if n > 1 else ''}.toml") in (None, texte))


def _arreter(m, unites):
    """Arrête et désactive ses unités. Au retour en arrière, celles qui tournaient ou démarraient seules le font de nouveau."""
    serveurs = sorted({*(reglages.RC_UNITE.format(compte) for compte in reglages.PROFILS), *m.instances(reglages.RC_UNITE.format("*"))}) if reglages.RC_UNITE.format("") in unites else []
    # Un service que lance un minuteur n'a rien à lui : c'est son minuteur qui s'arrête et qui repart.
    siennes = [nom for nom in unites if "@." not in nom and (nom.endswith(".timer") or nom.replace(".service", ".timer") not in unites)] + serveurs
    est = lambda quoi, nom: m.sonder(["systemctl", quoi, "--quiet", nom], delai=20)[0] == 0  # noqa: E731
    activees, actives = ([nom for nom in siennes if est(quoi, nom)] for quoi in ("is-enabled", "is-active"))

    def remettre():
        gestes = (["daemon-reload"], ["enable", *activees] if activees else None, ["start", *actives] if actives else None)
        rates = [" ".join(g) for g in gestes if g and m.lancer(["systemctl", *g], "", tolere=True)[0] != 0]
        if rates:
            raise machine.Refus(f"à relancer à la main : {' ; '.join(f'systemctl {x}' for x in rates)}")

    if not m.a_blanc:
        m.retours.append(("ses services", remettre))  # avant le premier geste : un arrêt à moitié fait se défait aussi
    m.lancer(["systemctl", "stop", reglages.RC_UNITE.format("*")], "", tolere=True)
    if serveurs := [nom for nom in serveurs if nom in activees]:
        m.lancer(["systemctl", "disable", *serveurs], "les serveurs de ses comptes ne se désactivent pas")
    m.lancer(["systemctl", "disable", "--now", *(nom for nom in unites if "@." not in nom)], "ses services ne s'arrêtent pas")


def _crochets(m):
    """Nos deux crochets de Claude Code et le garde-fou de git : sans l'outil, ils arrêteraient toute session qui demande un worktree."""
    for nom in ("settings.json", "settings.local.json") if not crochets.mene_dehors(m) else ():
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
    if not reglages.CHEZ and len(voisins.d_ici()) > 1:
        raise machine.Refus("cette installation a la page d'autres projets : retire-les d'abord")
    config = os.path.abspath(reglages.CONFIG)
    texte = m.lire(config)
    if texte is not None:  # d'abord : si rien ne peut être gardé, rien n'est encore arrêté
        m.titre("Ses réglages, mis de côté")
        m.dossier(f"{os.path.dirname(config)}/retires")
        m.ecrire(_de_cote(m, config, texte), texte, 0o600)
    unites = [nom for nom in rendre.unites() if m.existe(f"{SYSTEMD}/{nom}")]
    m.titre("Ses services")
    if unites:
        _arreter(m, unites)
        for nom in (*unites, rendre.fichier_du_plafond()):
            m.effacer(f"{SYSTEMD}/{nom}")
        m.lancer(["systemctl", "daemon-reload"], "systemd ne relit pas ses unités")
    m.titre("Le dépôt du projet")
    _crochets(m)
    m.titre("Sa commande et ses réglages")
    commande = m.ici(reglages.ATBOARD)
    if os.path.islink(commande) and os.readlink(commande).startswith(m.ici(reglages.INSTALLATION) + "/"):
        m.effacer(reglages.ATBOARD)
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
    for signe in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signe, lambda numero, _: sys.exit(128 + numero))
    try:
        return retirer(m)
    except BaseException as exc:  # un arrêt en route compris (Ctrl-C, SIGTERM) : remettre aussi
        raison = str(exc) if isinstance(exc, (machine.Refus, OSError)) else f"arrêté en route ({type(exc).__name__})"
        print(f"✗ {raison} ; {'tout est comme avant' if m.defaire() else 'une partie n’a pas pu être remise : elle est dite ci-dessus'}.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
