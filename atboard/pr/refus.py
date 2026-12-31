"""Un travail de CI que GitHub n'a pas lancé : plus de minutes, un budget épuisé, un paiement refusé.

Son contrôle est « en échec » comme celui d'un test raté, et rien dans la liste des contrôles ne les distingue. Deux choses le font, demandées à
GitHub une fois par contrôle en échec : le travail n'a AUCUNE étape, et son annotation commence par « The job was not started because ». Les
deux ensemble : un test peut écrire cette phrase lui-même, il ne peut pas l'écrire sans qu'une étape l'ait lancé.

Un contrôle fini ne change plus : la réponse se garde (`ci-refus.json`), pour la page, les minuteurs et les commandes. GitHub muet : l'échec reste
un échec, et se redemande un peu plus tard."""

import os
import re
import time

from atboard.socle import commun, depot, reglages

TRAVAIL = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/actions/runs/\d+/job/(\d+)(?:[?#].*)?")
PAS_LANCE = "the job was not started because"
# Ce que GitHub en dit, en anglais, et ce que cela veut dire. L'ordre compte : la première phrase reconnue.
RAISONS = ((re.compile(r"budget", re.I), "plus de minutes de CI, un budget du compte est épuisé"),
           (re.compile(r"spending limit|payments? ha(ve|s) failed", re.I), "plus de minutes de CI, ou un paiement refusé"),
           (re.compile(r"billing issue|account is locked", re.I), "compte bloqué, un paiement est à régler"))  # fmt: skip
GARDES, PATIENCE = 1000, 300  # réponses gardées ; secondes avant de redemander à un GitHub resté muet
_sus, _muets = {}, {}  # ce que ce programme a déjà lu ; quand GitHub n'a pas répondu


def _fichier():
    return f"{reglages.STATE}/{reglages.A_PART}/ci-refus.json"


def _dire(annonce):
    """La raison en clair, tirée de l'annotation de GitHub ; ses propres mots quand la phrase est inconnue."""
    return next((clair for motif, clair in RAISONS if motif.search(annonce)), commun.court(" ".join(annonce.split()), 160))


def _demander(ou, travail):
    """La raison pour laquelle GitHub n'a pas lancé ce travail, « » s'il a tourné, None si on ne sait pas."""
    vu = depot.gh("api", f"repos/{ou}/actions/jobs/{travail}", timeout=20)
    if not isinstance(vu, dict):
        return None
    if vu.get("steps"):
        return ""
    annonces = depot.gh("api", f"repos/{ou}/check-runs/{travail}/annotations", timeout=20)
    if not isinstance(annonces, list):
        return None
    return next((_dire(a["message"]) for a in annonces if isinstance(a, dict) and str(a.get("message") or "").strip().lower().startswith(PAS_LANCE)), "")


def _garder(cle, raison):
    _sus[cle] = raison
    if reglages.ESSAI:  # une page à l'essai n'écrit rien de durable
        return
    try:
        os.makedirs(f"{reglages.STATE}/{reglages.A_PART}", exist_ok=True)
        with commun.verrou(f"{reglages.STATE}/{reglages.A_PART}", ".ci-refus"):
            commun.ecrire_json(_fichier(), dict([*commun.lire_json(_fichier()).items(), (cle, raison)][-GARDES:]))
    except OSError as exc:  # un compte qui ne peut pas y écrire (la commande d'un agent) le redemandera
        commun.dire(f"contrôle non lancé, pas gardé : {type(exc).__name__}")


def raison(controle):
    """Pourquoi GitHub n'a pas lancé ce contrôle en échec, en clair ; « » s'il a vraiment tourné, ou si on ne sait pas."""
    trouve = TRAVAIL.fullmatch(controle.get("detailsUrl") or "")
    if (controle.get("conclusion") or "").upper() != "FAILURE" or not trouve:
        return ""
    ou, travail = trouve.groups()
    if travail not in _sus:
        _sus.update({k: v for k, v in commun.lire_json(_fichier()).items() if isinstance(v, str)})
    if travail not in _sus and time.monotonic() - _muets.get(travail, -PATIENCE) >= PATIENCE:
        dit = _demander(ou, travail)
        if dit is None:
            _muets[travail] = time.monotonic()
        else:
            _garder(travail, dit)
    return _sus.get(travail, "")
