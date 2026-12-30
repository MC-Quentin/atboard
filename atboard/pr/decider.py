"""Ce qui attend le propriétaire : les questions de ses agents, et les PR qui n'attendent plus qu'un oui.

Une mise à jour simplement possible (la branche principale en avance sur la production, ou sur la dernière version) n'attend personne : elle l'est
presque toujours, et le relevé ne pourrait plus dire « rien à faire ». Seuls l'accord que demande une tâche de livraison
(versions/livrer.py), et celui qu'attend un module du projet qui livre sans agent (`accords`), y ont le genre « livraison ».

Une seule règle, celle de la page : une PR « prête à décider » est celle dont la carte propose « Fusionner » (`prete`), une question est
celle que la carte montre (`questions_de`), un brouillon « à essayer » celui dont elle propose « Valider » (`pas_a_essayer`, si le projet valide
ses PR avant leur CI). La page la reçoit toute faite (versions/donnees.py) ; Discord, le point du matin et le bilan
du soir la lisent ici.

    python3 -m atboard.pr.decider      le relevé du moment, en JSON, le texte des questions compris : pour le point du matin

Un relevé reste dans `reglages.A_DECIDER`, que traitements.json sert SANS session (machine/service.py) : il n'y va que ce que dit
`_public`, jamais un mot d'une question, d'une consigne ni d'une conversation. Il est refait à chaque tour du suivi, à chaque
calcul des données de la page, et dès qu'une question se pose ou reçoit sa réponse (pr/questions.py)."""

import hashlib
import json
import os
import subprocess
import time
import urllib.parse

from atboard import conversations
from atboard.discord import niveaux
from atboard.pr import github, regles, rendu
from atboard.seuils import regle as seuils
from atboard.socle import ajustes, commun, depot, reglages, systeme

ESSAI = reglages.ESSAI  # une page à l'essai n'écrit rien de durable
GARDER = object()  # « ce relevé n'en dit rien » : ce qui était écrit reste
ACCORDER = "Prête à partir en production : elle attend ton accord, dans « Livraison »."
DES_PR = ("pr", "essai")  # les genres d'une PR qui l'attend : à fusionner, ou un brouillon à essayer


# ── La règle ───────────────────────────────────────────────────────────────────────────────────


def au_travail(session, conversation):
    """Son tour n'est pas fini : il travaille, reprendra seul, ou reste au milieu, à attendre une autorisation ou un choix."""
    return bool(session and conversation and (conversation["etat"] == "travaille" or conversation["detail"]))


def prete(fusionnable, a_pousser, session=False, conversation=None, tache=None):
    """La PR est au propriétaire : elle peut être fusionnée, GitHub a tout ce que l'agent a fait, et son tour est fini ; celui que le
    seuil de dépense de sa `tache` a coupé ne l'est pas."""
    return bool(fusionnable and not a_pousser and not au_travail(session, conversation) and not (tache and seuils.arret_de(tache)))


def pas_a_essayer(pr, siennes):
    """Pourquoi cette PR n'est pas à essayer, ou None si elle l'est : un brouillon de ce dépôt vers sa branche principale, dont la tâche est ici. Elle, et celles
    qui l'ont rejointe, ont fini leur tour et n'ont plus rien à commiter ni à pousser. `siennes` : ce que rend `taches`."""
    if not ajustes.valeur("pr.validation"):
        return "ce projet ne fait pas valider ses PR avant leur CI (`[pr] validation`)"
    if pr["state"] != "OPEN" or not pr["isDraft"]:
        return "cette PR n'est plus un brouillon" if pr["state"] == "OPEN" else "cette PR est fermée"
    if pr.get("isCrossRepository") or pr.get("baseRefName") != reglages.BRANCHE:
        return "cette PR vient d'un fork" if pr.get("isCrossRepository") else f"cette PR ne vise pas {reglages.BRANCHE}"
    nom = next((nom for nom, branche, _, _ in siennes if branche == pr["headRefName"]), None)
    chemins = {w["nom"]: w["chemin"] for w in depot.worktrees()}
    if nom not in chemins:
        return "aucune tâche d'ici ne porte cette PR"
    y_sont = [x for x in siennes if x[0] == nom or (_declaree(x[0]).get("rejointe") or {}).get("numero") == pr["number"]]
    if any(au_travail(session, vue) for _, _, session, vue in y_sont):
        return "l'agent y travaille encore"
    if any(seuils.arret_de(x[0]) for x in y_sont):
        return "son seuil de dépense a arrêté l'agent avant la fin"
    tete = github.fetch_pr_head(pr)
    if not tete:
        return "sa dernière version n'est pas encore arrivée ici"
    for autre, branche, _, _ in y_sont:
        qui = "l'agent n'a pas fini" if autre == nom else f"« {autre} », qui y contribue, n'a pas fini"
        if branche and _non_pousses(branche, tete):
            return f"des commits ne sont pas poussés : {qui}"
        # git garde le nom d'un worktree dont le dossier a disparu : plus rien n'y attend d'être commité.
        if os.path.isdir(chemins.get(autre) or "") and depot.dirty_files(chemins[autre]):
            return f"des modifications ne sont pas commitées : {qui}"
    return None


def compter_non_pousses(local, *connus):
    """Combien de commits de cette branche locale GitHub n'a pas : ni sur la principale, ni sous la tête déjà poussée. Un commit amendé
    ou rebasé en est un, même si la branche a divergé au lieu d'avancer."""
    return int(depot.brut("rev-list", "--count", local, *(f"^{sha}" for sha in connus if sha), timeout=20))


def questions_de(nom, conversation):
    """Ce que cette conversation attend du propriétaire : [{ident, tache, genre, livraison, t, clair, texte, questions, entree, outil}]. Chaque
    demande que Claude Code tient ouverte ; à défaut, la question en clair qui finit son dernier message (`clair`). `livraison` : la question
    d'une tâche de livraison ; une autorisation qu'elle demande en route n'est pas l'accord de mettre en production. D'abord, si elle s'est
    arrêtée à son seuil de dépense (genre « seuil »), la suite à lui accorder."""
    return [{**q, "livraison": q["genre"] == "question" and bool(_declaree(nom).get("livraison"))} for q in seuils.en_attente(nom) + _demandes(nom, conversation)]


def _demandes(nom, conversation):
    out = [{"ident": d["id"], "tache": nom, "genre": "question" if d["outil"] == conversations.attentes.QUESTION else "autorisation", "t": int(d["t"]), "clair": False,
            "texte": "", "questions": conversations.contenu.questions(d["entree"]) if d["outil"] == conversations.attentes.QUESTION else [],
            "entree": d["entree"], "outil": conversations.contenu.NOMS.get(d["outil"], d["outil"])} for d in conversations.attentes.de(nom)]  # fmt: skip
    if out or not conversation:
        return out
    vues, clair = [x for x in conversation.get("attentes") or [] if not x["id"]], conversation.get("question")  # avec un `id`, elle vient d'avoir sa réponse
    if not vues and not clair:
        return []
    devinee = vues[0] if vues else {"genre": "question"}  # une session sans notre crochet : ce qui s'en lit au journal
    dit = json.dumps([nom, clair, devinee.get("questions"), devinee["genre"]], ensure_ascii=False)
    return [{"ident": hashlib.sha256(dit.encode("utf-8", "surrogatepass")).hexdigest()[:16], "tache": nom, "genre": devinee["genre"], "t": int(conversation["dernier"]), "clair": not vues,
             "texte": clair or "", "questions": devinee.get("questions") or [], "entree": {}, "outil": ""}]  # fmt: skip


def accords():
    """Les livraisons prêtes qu'aucun agent ne demande d'accorder : [{ident, t, quoi}]. C'est sur la page que l'accord se donne ; le registre des livraisons
    dit depuis quand (`attend`, livraison/registre.py)."""
    ops = (commun.lire_json(reglages.LIVRAISONS) if reglages.LIVRAISONS else {}).get("livraisons")
    return [{"ident": hashlib.sha256(op["id"].encode()).hexdigest()[:16], "t": op["attend"], "quoi": ", ".join(op["composants"])}
            for op in (ops if isinstance(ops, list) else ()) if isinstance(op, dict) and op.get("attend")]  # fmt: skip


# ── Le relevé ──────────────────────────────────────────────────────────────────────────────────


def lien(tache, sinon=None):
    """L'adresse qui ouvre la conversation de cette tâche dans la page (page/js/adresse.js) ; `sinon` : une PR sans tâche ici."""
    return f"{reglages.ADRESSE_PAGE}#ouvrir={urllib.parse.quote(tache, safe='')}" if tache else sinon or reglages.ADRESSE_PAGE


def _declaree(tache):
    """La fiche de cette tâche (taches/registre.py)."""
    return commun.lire_json(f"{reglages.REGISTRE}/{tache}.json")


def titre_de(tache, pr=None):
    """Le titre déclaré de la tâche, sinon celui de sa PR, sinon son nom : jamais un mot de sa consigne."""
    declare = _declaree(tache).get("titre") if tache else None
    return commun.court(declare or commun.sans_prefixe((pr or {}).get("title")) or (tache or "").replace("-", " "))


def taches():
    """[(nom, branche, session, conversation)] de chaque worktree de tâche."""
    procs, out = systeme.processes()[0], []
    for w in depot.worktrees():
        vivante = systeme.session_alive(w["chemin"], procs)
        try:
            vue = conversations.situation(w["chemin"], vivante, _declaree(w["nom"]).get("veille"))
        except Exception as exc:  # noqa: BLE001  un journal illisible ne prive pas le relevé des autres tâches
            commun.dire(f"conversation de {w['nom']} : {type(exc).__name__}")
            vue = None
        out.append((w["nom"], w["branche"], vivante, vue))
    return out


def _non_pousses(branche, tete):
    local = depot.git("rev-parse", "--verify", "-q", f"refs/heads/{branche}", check=False)
    return 0 if not local or local == tete else compter_non_pousses(local, depot.git("rev-parse", reglages.ORIGINE), tete)


def fiche(pr, tache):
    """Une PR prête, ou à essayer, telle que `retenir` l'attend. `finie` : quand sa CI l'a été."""
    finie = max((commun.epoch(c.get("completedAt")) or 0 for c in pr.get("statusCheckRollup") or []), default=0)
    return {"numero": pr["number"], "tache": tache, "titre": titre_de(tache, pr), "url": pr["url"], "sha": pr["headRefOid"], "finie": finie}


def pretes(prs, siennes):
    """Les PR prêtes à décider (`fiche`), et ce que chacune demandera (`a_faire`) ; les brouillons à essayer aussi (`essai`). `siennes` : ce
    que rend `taches`."""
    par_branche, out = {branche: (nom, session, vue) for nom, branche, session, vue in siennes if branche}, []
    for pr in prs:
        if pr["state"] != "OPEN" or (not ajustes.valeur("pr.validation") if pr["isDraft"] else regles.ci_state(pr) != "ok"):
            continue  # le cas ordinaire : rien à demander à git
        fork = pr.get("isCrossRepository")  # sa branche porte parfois le nom d'une des nôtres
        nom, session, vue = (None, False, None) if fork else par_branche.get(pr["headRefName"], (None, False, None))
        try:
            if pr["isDraft"]:
                out += [] if pas_a_essayer(pr, siennes) else [{**fiche(pr, nom), "a_faire": [x for x in rendu.a_faire(pr) if x == rendu.CONSEIL], "essai": True}]
                continue
            tete = github.fetch_pr_head(pr)
            possible = tete and regles.fusionnable(pr, regles.risk_of(pr, github.pr_files(tete)))
            if possible and prete(True, 0 if fork else _non_pousses(pr["headRefName"], tete), session, vue, nom):
                out.append({**fiche(pr, nom), "a_faire": rendu.a_faire(pr)})
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:  # elle attendra un tour, pas les autres
            commun.dire(f"PR #{pr['number']} : {type(exc).__name__}")
    return out


def lire():
    """{t, elements} du dernier relevé ; vide : pas encore fait."""
    return commun.lire_json(reglages.A_DECIDER)


def _public(genre, tache, titre, pr, depuis, adresse, a_faire=()):
    conseil = {"conseil": rendu.CONSEIL} if rendu.CONSEIL in a_faire else {}
    return {"genre": genre, "tache": tache, "titre": titre, "pr": pr, "depuis": int(depuis), "lien": adresse, **conseil}


def retenir(questions=GARDER, prs=GARDER, production=()):
    """Écrit le relevé, la plus ancienne attente d'abord, et le rend. Ce qu'on ne donne pas garde ce qui en était écrit. Une PR attend depuis
    le premier relevé qui l'a vue prête, ou à essayer ; au tout premier, depuis la fin de sa CI. `production` : les versions en service, vide si on ne
    sait pas ; l'une d'elles a changé depuis, et cela se dit (discord/niveaux.py)."""
    dossier = os.path.dirname(reglages.A_DECIDER)
    os.makedirs(dossier, exist_ok=True)
    with commun.verrou(dossier, ".a_decider"):
        dernier, maintenant = lire(), time.time()
        avant, premier = dernier.get("elements") or [], "prs" not in dernier
        vues = {(e["genre"], e["pr"]): e["depuis"] for e in avant}
        elements = [e for e in avant if e["genre"] not in DES_PR] if questions is GARDER else [*[
            _public("livraison" if q["livraison"] else "question", q["tache"], titre_de(q["tache"]), None, q["t"], lien(q["tache"])) for q in questions],
            *(_public("livraison", None, f"Livraison : {x['quoi']}", None, x["t"], lien(None)) for x in accords())]  # fmt: skip
        elements += [e for e in avant if e["genre"] in DES_PR] if prs is GARDER else [
            _public(genre, p["tache"], p["titre"], p["numero"], vues.get((genre, p["numero"]), premier and p["finie"] or maintenant), lien(p["tache"], p["url"]), p.get("a_faire") or ())
            for p in prs for genre in (DES_PR[bool(p.get("essai"))],)]  # fmt: skip
        elements.sort(key=lambda e: e["depuis"])
        if not ESSAI:
            faits = {"t": int(maintenant), "elements": elements}
            for cle, vaut in (("prs", None if prs is GARDER else int(maintenant)), ("production", list(production)), ("production_vue", int(maintenant) if production else None)):
                if vaut or dernier.get(cle):  # ce qui ne se relève qu'avec GitHub, ou par les données de la page, garde son heure à lui
                    faits[cle] = vaut or dernier[cle]
            commun.ecrire_json(reglages.A_DECIDER, faits)
    neuves = [x for x in production if x not in (dernier.get("production") or production)]
    if neuves and not ESSAI:
        niveaux.signaler("livraison", f"🚀 En production : {', '.join(neuves)}")
    return elements


def attentes():
    """Ce que dit un point : {questions: [{tache, titre, genre, texte, depuis, lien}], prs: [{numero, titre, a_faire, depuis, lien}]}, `essai` sur un brouillon à essayer. Les
    questions, relevées à l'instant ; les PR, au dernier tour du suivi."""
    vues = [q for nom, _, _, vue in taches() for q in questions_de(nom, vue)]
    elements, dits = retenir(questions=vues), commun.lire_json(reglages.SUIVI)
    return {
        "questions": [{"tache": q["tache"], "titre": titre_de(q["tache"]), "genre": q["genre"], "depuis": q["t"], "lien": lien(q["tache"]),
                       "texte": q["texte"] or " ".join(x["question"] for x in q["questions"]) or q["outil"]} for q in sorted(vues, key=lambda q: q["t"])]
        + [{"tache": None, "titre": f"Livraison : {x['quoi']}", "genre": "livraison", "depuis": x["t"], "lien": lien(None), "texte": ACCORDER} for x in accords()],
        "prs": [{"numero": e["pr"], "titre": e["titre"], "depuis": e["depuis"], "lien": e["lien"], "a_faire": (dits.get(str(e["pr"])) or {}).get("a_faire") or [],
                 **({"essai": True} if e["genre"] == "essai" else {})} for e in elements if e["genre"] in DES_PR],
    }  # fmt: skip


if __name__ == "__main__":
    with commun.sortie_reservee():
        dit = attentes()
    print(json.dumps(dit, ensure_ascii=False))
