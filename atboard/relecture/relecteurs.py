"""Lancer un relecteur en lecture seule ; reconnaître un quota épuisé.

Les relecteurs d'une installation (`reglages.RELECTEURS`) sont ses comptes, quel que soit leur connecteur. Un compte ne relit que si
son programme est sur la machine (`systeme.pret`) : sans lui, on le dit, rien d'autre ne casse. Comment chacun est tenu en lecture :
atboard/moteurs/seul.py."""

import contextlib
import datetime as dt
import json
import os
import re
import tempfile

from atboard.moteurs import seul
from atboard.relecture import consignes
from atboard.socle import comptes, depot, reglages, systeme


class QuotaEpuise(Exception):
    def __init__(self, jusqu_a, message):
        super().__init__(message)
        self.jusqu_a = jusqu_a


def disponibles():
    """{relecteur: nom} de ceux qui peuvent relire ici : ceux dont le programme est installé."""
    return {r: nom for r, nom in reglages.RELECTEURS.items() if systeme.pret(r)}


def defaut():
    """Le relecteur pris sans choix : le premier qui peut relire ici, dans l'ordre des réglages (`[relecture] relecteur` d'abord) ; à défaut, le
    premier de ceux dont le programme manque. « » : aucun compte de l'installation ne sait relire (un agent déclaré sans sa ligne `relire`)."""
    return next(iter(disponibles() or reglages.RELECTEURS), "")


def fin_de_quota(texte):
    """Heure de remise à zéro annoncée (« try again at 6:10 PM », « resets 7pm »…), en epoch ; sinon dans 1 h."""
    m = re.search(r"(?:at|resets?(?: at)?)\s+(\d{1,2})(?::(\d{2}))?\s*([AaPp][Mm])", texte)
    now = dt.datetime.now().astimezone()  # l'heure que dit un CLI est celle de l'horloge de la machine
    if not m:
        return (now + dt.timedelta(hours=1)).timestamp()
    h, mi = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0), int(m.group(2) or 0)
    t = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    if t <= now:
        t += dt.timedelta(days=1)
    return t.timestamp() + 60


def quota_message(texte):
    return re.search(r"usage limit|rate limit|limit reached|out of (?:credits|usage)|quota", texte, re.I) is not None


def echec(compte, r, sinon):
    """L'erreur à lever pour cette réponse (`seul.Reponse`) : un quota épuisé, ou ce que le programme en dit ; `sinon` : quand il n'en dit rien."""
    if quota_message(f"{r.erreur}\n{r.plainte}"):
        return epuise(compte, f"{r.erreur}\n{r.plainte}")
    dit = r.erreur or ((r.plainte.strip()[-300:] or f"arrêté avec le code {r.code}") if r.code else sinon)
    return RuntimeError(f"{reglages.RELECTEURS.get(compte, compte)} : {dit[:300]}")


def epuise(compte, sortie):
    return QuotaEpuise(fin_de_quota(sortie), f"quota de {reglages.RELECTEURS.get(compte, compte)} épuisé")


def valide(rel):
    """Cette relecture a la forme demandée : tous les programmes ne la garantissent pas."""
    voulu = consignes.SCHEMA["properties"]["remarques"]["items"]
    permis = {k: x["enum"] for k, x in voulu["properties"].items() if "enum" in x}
    return isinstance(rel, dict) and isinstance(rel.get("resume"), str) and isinstance(rel.get("remarques"), list) and all(
        isinstance(r, dict) and all(isinstance(r.get(k), str) and r[k] in permis.get(k, (r[k],)) for k in voulu["required"]) for r in rel["remarques"])  # fmt: skip


SANS_SHELL = """

Tu n'as pas de terminal : ce que rendrait git est déjà dans le fichier `{diff}`, à la racine du dossier courant."""
FORME = """ Ta DERNIÈRE
réponse est un seul objet JSON, sans un mot autour, conforme à ce schéma :
{schema}"""


@contextlib.contextmanager
def diff_donne(compte, dossier, *git):
    """Ce que rendrait `git <git>`, dans un fichier de ce dossier, pour un programme qui n'a pas de terminal en lecture : son nom ; « »
    pour les autres, qui le lisent eux-mêmes."""
    if comptes.connecteur(compte) in seul.SAIT_LIRE_GIT:
        yield ""
        return
    # Un nom que la PR ne peut pas deviner, et un fichier que personne d'autre n'a créé : un lien qu'elle y aurait mis ferait écrire ailleurs.
    ouvert, chemin = tempfile.mkstemp(prefix="atboard-relecture-", suffix=".diff", dir=dossier)
    try:
        with open(ouvert, "w", encoding="utf-8") as f:
            f.write(depot.git(*git, cwd=dossier))
        yield os.path.basename(chemin)
    finally:
        os.unlink(chemin)


def lancer(compte, dossier, prompt, depuis):
    """(la relecture, ses jetons) de ce compte. `depuis` : le commit d'où part le diff à lire."""
    with diff_donne(compte, dossier, "diff", f"{depuis}..HEAD") as diff:
        demande = prompt + (SANS_SHELL.format(diff=diff) + FORME.format(schema=json.dumps(consignes.SCHEMA, ensure_ascii=False)) if diff else "")
        r = seul.demander(compte, dossier, demande, schema=consignes.SCHEMA, delai=reglages.RELECTURE_DELAI)
    rel = r.objet if r.objet is not None else seul.en_json(r.texte)
    if valide(rel) and not r.erreur and r.code == 0:  # une réponse bien formée ne vaut rien d'un programme qui a échoué ensuite
        return rel, r.jetons
    raise echec(compte, r, "sa réponse n'a pas la forme demandée")
