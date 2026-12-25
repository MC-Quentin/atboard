"""Ce qu'un agent demande au propriétaire : un message qui sonne, avec la question entière ; un rappel au bout d'une heure ; plus rien
une fois qu'elle a sa réponse, où qu'il l'ait donnée.

`accorder` peut être appelé de partout et autant de fois qu'on veut (le crochet d'une session, le tour du suivi) : il compare ce qui
attend à ce qui est déjà dit. Les questions se lisent une fois le verrou pris : lue avant, l'une d'elles pourrait avoir eu sa réponse
entre-temps, et sonner pour rien. Rien de leur texte ne reste sur le disque, seulement les identifiants des messages."""

import os
import time

from atboard.discord import api
from atboard.socle import commun, reglages

FICHIER = "questions.json"
RAPPEL = 3600


def accorder(lire):
    """`lire()` rend les questions qui attendent : [{ident, t, marque, texte, rappel, boutons}] ; `marque` : des mots de son texte qui la
    font reconnaître. Au tout premier appel, celles qui attendaient déjà ne sonnent pas : elles sont dans le prochain point."""
    ident = api.salon("taches")
    if not ident or not api.token():
        return
    os.makedirs(reglages.STATE_DISCORD, exist_ok=True)
    fichier = f"{reglages.STATE_DISCORD}/{FICHIER}"
    with commun.verrou(reglages.STATE_DISCORD, ".questions"):
        etat, sonne = commun.lire_json(fichier), reglages.DISCORD["niveaux"]["question"] == "maintenant"
        premier, dites = "dites" not in etat, etat.setdefault("dites", {})
        garder = lambda: commun.ecrire_json(fichier, etat)  # noqa: E731
        vues = lire()  # même sans rien à dire ici : c'est aussi le relevé de traitements.json
        ouvertes = {q["ident"]: q for q in vues} if sonne else {}
        try:
            for cle in [k for k in dites if k not in ouvertes]:  # celles qui ont leur réponse d'abord : leur message ne demande plus rien
                for m in (*dites[cle].get("messages", ()), *([dites[cle]["rappel"]] if dites[cle].get("rappel") else [])):
                    api.effacer(m, dites[cle].get("marque", ""))
                del dites[cle]
                garder()
            for cle, q in ouvertes.items():
                if cle not in dites:
                    morceaux = [] if premier else api.decouper(q["texte"], api.LIMIT - 30)
                    dites[cle] = {"marque": q["marque"], "messages": [{"salon": ident} for _ in morceaux]}
                _dire(dites[cle], q, ident, garder)
        except api.Erreur as exc:  # le prochain appel reprendra où l'on en est
            commun.dire(f"Discord (question) : {exc}")
        garder()


def _dire(dite, q, ident, garder):
    messages = dite["messages"]
    if not messages:
        return
    morceaux = api.decouper(q["texte"], api.LIMIT - 30)[: len(messages)]
    for i, (m, morceau) in enumerate(zip(messages, morceaux)):
        if not m.get("id"):
            dernier = i == len(messages) - 1
            api.creer(m, api.message(morceau, sonne=i == 0, boutons=q["boutons"] if dernier else ()), morceau[:80] if i else q["marque"], garder)
    if time.time() - q["t"] >= RAPPEL and not dite.get("rappel", {}).get("id"):
        dite.setdefault("rappel", {"salon": ident})
        api.creer(dite["rappel"], api.message(q["rappel"], sonne=True, boutons=q["boutons"]), q["rappel"], garder)
