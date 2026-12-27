"""L'aperçu vu de la page : le préparer, le choisir pour ce navigateur, retenir qu'il a été ouvert.

L'outil ne sert aucun commit lui-même : un module du projet le fait, s'il déclare la capacité « apercu » (socle/modules.py), pour
plusieurs commits à la fois (apercu/ouverts.py) ou pour un seul (apercu/etat.py). La page passe par `atboard apercu`, comme un agent.
Sans module, il n'y a pas d'aperçu : l'état dit « aucun », la page n'en montre rien, et ces routes le répondent sans rien lancer."""

import json
import re
import threading
import time

from atboard.apercu import etat, ouverts
from atboard.pr import rendu
from atboard.socle import commun, depot, modules, reglages
from atboard.versions import gardees, lancer

VUE = reglages.TEMOIN_VUE  # le choix de ce navigateur (installation/nginx.conf)
SANS = "ce projet n'a pas d'aperçu"


def disponible():
    """Un module du projet sait-il servir un commit à l'essai ?"""
    return "apercu" in modules.capacites()


def plusieurs():
    """Le module en sert-il plusieurs à la fois ?"""
    return disponible() and bool(modules.plusieurs_apercus())


def constater():
    """L'état de l'aperçu, pour la page : {apercus, construits, max} si le module en sert plusieurs, sinon celui du seul. Sans module qui
    en serve : « aucun », quoi qu'il reste d'écrit."""
    if plusieurs():
        return ouverts.constater()
    return etat.constater() if disponible() else {"etat": "aucun"}


def previews_opened():
    """{sha: date} : les commits dont le propriétaire a ouvert l'aperçu prêt. L'ouvrir n'est pas l'avoir vérifié : la page ne dit que cela."""
    return rendu.ouverts()


_seen_lock = threading.Lock()


def mark_opened(sha):
    with _seen_lock:
        seen = previews_opened()
        seen[sha] = int(time.time())
        commun.ecrire_json(rendu.OUVERTS, dict(sorted(seen.items(), key=lambda kv: kv[1])[-300:]), indent=None)
    gardees.expire_payload()


def choose_preview(sha, proprietaire, personne=True):
    """(cookie, erreur) : ce navigateur regarde l'aperçu de CE commit, s'il est toujours servi. `personne` : quelqu'un vient le voir ; faux pour
    un appareil qui vient le mesurer (lab/routes.py)."""
    if not disponible():
        return None, SANS
    if plusieurs():
        state = next((x for x in ouverts.constater()["apercus"] if x["sha"] == sha), None)
        if not state:
            return None, "cet aperçu est éteint"
    else:
        state = etat.constater()
    if not sha or state.get("sha") != sha:
        return None, "cet aperçu a été remplacé"
    ready = state.get("etat") == "pret"
    if not (ready or state.get("servi")) or not reglages.ADRESSE_RE.match(state.get("adresse") or ""):
        return None, "cet aperçu n'est pas prêt"
    if plusieurs() and not ouverts.regarder(sha, personne=personne):  # fermé à l'instant
        return None, "cet aperçu est éteint"
    if ready and proprietaire:
        mark_opened(sha)
    return f"{VUE}=apercu.{state['adresse']}; Path=/; Max-Age=14400; Secure; HttpOnly; SameSite=Lax", None


def start_preview(sha, personne=True):
    """(sha complet, erreur) : demande au module du projet de préparer l'aperçu de ce commit."""
    if not disponible():
        return None, SANS
    if not depot.has_commit(sha):
        return None, "commit inconnu"
    full = depot.git("rev-parse", sha, timeout=10)
    if plusieurs():
        code, out, err = lancer.run_atboard("apercu", full, "--json", *(["--personne"] if personne else []), "--refaire")
        try:
            dit = json.loads(out)
        except ValueError:
            dit = {}
        return (full, None) if code == 0 else (None, str(dit.get("message") or err or "lancement refusé")[-300:])
    vu = etat.constater()
    if vu.get("sha") == full and vu.get("etat") == "preparation":  # demandé deux fois : la même, sans la reprendre du début
        return full, None
    code, out, err = lancer.run_atboard("apercu", full, "--detache")
    if code != 0:
        return None, (err or out)[-300:] or "lancement refusé"
    return full, None


def stop_preview(sha=""):
    """L'erreur, ou None. Éteint l'aperçu ; `sha` : celui de ce commit, quand il y en a plusieurs. Sans module, rien à éteindre."""
    if plusieurs():
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            return "quel aperçu ?"
        code, out, err = lancer.run_atboard("apercu", "stop", sha)
        return None if code == 0 else (err or out)[-300:] or "refusé"
    if disponible():
        lancer.run_atboard("apercu", "stop")
    return None
