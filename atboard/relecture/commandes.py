"""`atboard relire` et `atboard corrige`."""

import argparse
import os

from atboard.relecture import demandes, relecteurs
from atboard.socle import commun, depot, reglages


def cmd_corrige(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("\1"))
    p.add_argument("pr")
    p.add_argument("points", nargs="+")
    p.add_argument("--annuler", action="store_true")
    p.add_argument("--en-cours", action="store_true")
    a = p.parse_args(argv)
    number = a.pr.lstrip("#")
    if not number.isdigit():
        commun.die("numéro de PR attendu.")
    relecture = commun.lire_json(f"{reglages.RELECTURE}/{number}.json")
    if not relecture:
        commun.die(f"aucune relecture de la PR #{number}.")
    known = {str(r.get("id")) for r in relecture.get("remarques", [])}
    points = [x.strip(",").upper() for x in a.points]
    unknown = [x for x in points if x not in known]
    if unknown:
        commun.die(f"point(s) inconnu(s) : {', '.join(unknown)}.")
    path = f"{reglages.RELECTURE}/{number}.{'en_cours' if a.en_cours else 'corriges'}.json"
    done = commun.lire_json(path)
    for x in points:
        if a.annuler:
            done.pop(x, None)
        else:
            done[x] = {"date": commun.now_iso(), "sha": depot.git("rev-parse", "HEAD", cwd=os.getcwd(), check=False)}
    commun.ecrire_json(path, done)
    print(f"PR #{number} : {', '.join(points)} {'de nouveau ouvert(s)' if a.annuler else 'en cours de correction' if a.en_cours else 'marqué(s) corrigé(s)'}.")
    return 0


def cmd_relire(argv):
    """Demande la relecture d'une PR. Sans `--avec` : le premier qui peut relire ici (`relecteurs.defaut`)."""
    p = argparse.ArgumentParser(prog=commun.nommer("\1"))
    p.add_argument("pr")
    p.add_argument("--avec", choices=[*reglages.RELECTEURS], default=None, help="le relecteur : « codex », ou un compte de l'installation")
    a = p.parse_args(argv)
    number = a.pr.lstrip("#")
    if not number.isdigit():
        commun.die("numéro de PR attendu.")
    peuvent = relecteurs.disponibles()
    avec = a.avec or relecteurs.defaut()
    if not avec:
        commun.die("aucun compte de cette installation ne sait relire : donne à ton agent sa ligne `relire` (`[connecteurs.<nom>]`), ou ajoute un autre compte.")
    if avec not in peuvent:  # demandé par son nom : on ne relit pas avec un autre sans le dire
        autres = f" : `{reglages.NOM} relire {number} --avec {'|'.join(peuvent)}`" if peuvent else ", ni aucun autre qui puisse relire"
        commun.die(f"{reglages.RELECTEURS[avec]} n'est pas installé sur cette machine{autres}.")
    print(demandes.demander(int(number), avec))
    commun.run(["systemctl", "start", "--no-block", reglages.SUIVI_UNITE], check=False, quiet=True)  # sans attendre son minuteur
    return 0
