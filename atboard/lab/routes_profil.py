"""Les adresses des profils, à l'adresse de la page ; au propriétaire seul, lecture comprise (les gardes sont dans lab/routes.py et le service).

    GET  /__versions/lab/profil/<profil>                      le profil entier, et ceux auxquels il se compare
    GET  /__versions/lab/profil-comparer/<avant>/<après>?par=      ce qui a grossi, ce qui a maigri, et l'écart de chaque nœud d'après
    POST /__versions/lab/profiler           {"cible", "scenario"} : comme `mesurer`
    POST /__versions/lab/profil-effacer     {"profil"}
    POST /__versions/joindre/~lab-profil    le corps = un profil enregistré ailleurs ; passe par la porte des fichiers joints, qui les laisse plus gros
"""

import json
import os
import secrets
import subprocess
import sys
import urllib.parse

from atboard.lab import classer, importer, profils
from atboard.socle import commun, reglages

ENVOI = "/__versions/joindre/~lab-profil"
PATIENCE = 90  # s : la lecture d'un gros fichier, dans son programme à elle
LANCEUR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "bin", "atboard")


def _question(handler, cle):
    return (urllib.parse.parse_qs(handler.path.partition("?")[2]).get(cle) or [""])[0][:80]


def lire(handler, quoi):
    genre, *noms = quoi.split("/")
    try:
        if genre == "profil" and len(noms) == 1:
            p = profils.trouver(noms[0])
            return handler.send(200, {"profil": p, "autres": [x for x in profils.liste(p["cible"], p["scenario"]) if x["id"] != p["id"]]})
        if genre == "profil-comparer" and len(noms) == 2:
            par = _question(handler, "par") or "nom"
            classer.verifier(par, "propre")
            return handler.send(200, {"comparaison": classer.comparaison(*map(profils.trouver, noms), par, noeuds=True)})
    except RuntimeError as exc:
        return handler.send(404, {"erreur": str(exc)})
    return handler.send(404, {"erreur": "inconnu"})


def lire_a_part(ici, nom, cible=""):
    """(le profil rangé, pourquoi il ne l'est pas) de ce fichier, lu dans un programme à la mémoire bornée."""
    argv = [sys.executable, LANCEUR, "lab", "profil", "importer", ici, "--borne", "--json", f"--etiquette={nom}", *([f"--cible={cible}"] if cible else [])]
    env = {**os.environ, **({"ATBOARD_CONFIG": reglages.CONFIG} if reglages.CONFIG else {})}
    try:
        fait = subprocess.run(argv, capture_output=True, text=True, timeout=PATIENCE, stdin=subprocess.DEVNULL, env=env)
        dit = json.loads(fait.stdout)
    except (subprocess.TimeoutExpired, ValueError):
        commun.dire("Lab, profil importé : illisible, trop long ou trop gros à lire")
        return None, "ce fichier est trop gros, ou illisible"
    return (dit["profil"]["id"], "") if fait.returncode == 0 else (None, str(dit.get("message"))[:300])


def recevoir(handler, _adresse):
    """Un fichier que le propriétaire importe. Il se lit dans un programme à part, à la mémoire bornée : un gros fichier, ou un fichier fait
    pour nuire, ne prend ni le service de la page ni la machine."""
    corps = handler.corps()
    if corps is None:
        return None
    if not 0 < corps.reste <= importer.OCTETS_ENVOI:
        corps.vider(2 * importer.OCTETS_ENVOI)
        return handler.send(413, {"erreur": f"{importer.OCTETS_ENVOI >> 20} Mo au plus : compresse-le (gzip), ou importe-le en terminal"})
    ici = f"{profils.dossier()}/recu-{secrets.token_hex(8)}"
    try:
        with open(os.open(ici, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            while corps.reste:
                if not (lu := corps.read(min(1 << 20, corps.reste))):
                    return handler.send(400, {"erreur": "fichier coupé en route"})
                f.write(lu)
        profil, erreur = lire_a_part(ici, urllib.parse.unquote(handler.headers.get("X-atboard-Nom") or "")[:200], _question(handler, "cible"))
        return handler.send(400, {"erreur": erreur}) if erreur else handler.send(200, {"profil": profil})
    finally:
        if os.path.exists(ici):
            os.unlink(ici)
