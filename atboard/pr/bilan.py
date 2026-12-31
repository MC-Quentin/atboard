"""Le bilan du jour, le soir, dans le salon « taches » : ce qui attend le propriétaire, ce qui est arrivé, où en sont les agents.

    python3 -m atboard.pr.suivi --bilan            le compose et le publie (un minuteur : `[horaires] bilan`)
    python3 -m atboard.pr.suivi --bilan --essai    l'affiche"""

import datetime as dt
import json
import sys

from atboard.discord import annonces, api, point
from atboard.pr import decider, regles
from atboard.socle import commun, reglages


MOTS_CI = {"ok": " (CI réussie)", "en_cours": " (CI en cours)", "attente": " (CI en attente)", "refusee": " (tests pas lancés par GitHub)"}


def _agents(prs, attendent):
    """Les PR qui ne sont pas au propriétaire : à corriger, ou en cours."""
    a_corriger, en_cours = [], []
    for p in prs:
        if p["state"] != "OPEN" or p["number"] in attendent:
            continue
        ligne, ci, labels = f"#{p['number']} {p['title']}", regles.ci_state(p), {l["name"] for l in p["labels"]}
        if p["isDraft"]:
            en_cours.append(ligne + " (brouillon)")
        elif ci == "echec" or "relecture:bloquant" in labels:
            a_corriger.append(ligne + (" — CI en échec" if ci == "echec" else " — relecture bloquante"))
        else:
            joue = p.get("statusCheckRollup") or ci != "ok"  # sans CI, rien n'a réussi
            en_cours.append(ligne + (f" ({regles.ci_summary(p)})" if regles.hors_de_github(p) else MOTS_CI[ci] if joue else ""))
    return a_corriger, en_cours


def composer(prs):
    """(le texte, ce qui se dit une fois publié)."""
    taches = json.loads(commun.sh(sys.executable, reglages.COMMANDE, "taches", "--json", check=False) or "[]")
    jour = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=24)
    fusionnees = [p for p in prs if p.get("mergedAt") and dt.datetime.fromisoformat(p["mergedAt"].replace("Z", "+00:00")) > jour]
    attend = decider.attentes()
    tete, compte_rendu = point.tete("soir", attend)
    a_corriger, en_cours = _agents(prs, {p["numero"] for p in attend["prs"]})
    with open("/proc/meminfo") as f:
        mem = dict(l.split(":", 1) for l in f if ":" in l)
    libre = int(mem["MemAvailable"].split()[0]) / 1024 / 1024
    lignes = [f"## Bilan du jour — {len(fusionnees)} fusionnée(s) en 24 h, {sum(p['state'] == 'OPEN' for p in prs)} PR ouverte(s)", *([tete] if tete else [])]
    if a_corriger:
        lignes += ["**À corriger (agents)**"] + [f"- {l}" for l in a_corriger]
    if en_cours:
        lignes += ["**En cours**"] + [f"- {l}" for l in en_cours]
    sans_pr = [t["nom"] for t in taches if not t.get("pr")]
    if sans_pr:
        lignes.append(f"**Tâches sans PR** : {', '.join(sans_pr)}")
    actives = sum(1 for t in taches if t.get("session"))
    lignes.append(f"**Machine** : {actives} session(s) active(s), {libre:.1f} Go libres sur la machine.")
    return "\n".join(lignes), compte_rendu


def publier(prs):
    texte, compte_rendu = composer(prs)
    if annonces.ESSAI:
        return print(texte)
    try:
        api.publier("taches", texte)
    except api.Erreur as exc:
        return commun.dire(f"Discord (bilan) : {exc}")  # rien n'est retiré de la file : le prochain point le dira
    return compte_rendu()
