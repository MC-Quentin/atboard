"""Une relecture telle que la page la montre : ses points, ce que l'agent a déjà corrigé, la demande en cours ; et tous les points
restés ouverts, PR fusionnées comprises : livrer avec un point ouvert est permis, l'oublier non."""

import os
import re
import time

from atboard.socle import commun, reglages


def point_title(remark):
    """Le nom d'un point : celui du relecteur ; sinon (relectures d'avant) le début de son texte, coupé à une articulation."""
    if remark.get("titre"):
        return str(remark["titre"]).strip().rstrip(".")[:120]
    text = re.sub(r"\s+", " ", str(remark.get("texte") or "").replace("`", "")).strip()
    cut = re.search(r"(?<=.{24})(?: \(|, | ; | : |\. | alors que | car | puisque | sans que )", text[:90])
    title = text[: cut.start()] if cut else text if len(text) <= 90 else text[:88].rsplit(" ", 1)[0] + "…"
    return title.rstrip(".,;: ")


def review_of(pr):
    data = commun.lire_json(f"{reglages.RELECTURE}/{pr['number']}.json")
    if not data:
        return None
    rang = {"bloquant": 0, "important": 1, "mineur": 2}
    shown = lambda rs: [{**{k: r.get(k) for k in ("id", "gravite", "ou", "texte", "statut")}, "titre": point_title(r)} for r in rs[:60]]  # noqa: E731
    remarques = sorted(data.get("remarques", []), key=lambda r: rang.get(r.get("gravite"), 3))
    ouvertes = [r for r in remarques if r.get("statut") != "résolu"]
    # Ce que l'agent dit avoir corrigé depuis cette relecture (`atboard corrige`) : montré ainsi, sans rien débloquer. `en_cours` :
    # quand le point lui a été confié (`--en-cours`).
    relue = commun.epoch(data.get("date")) or 0
    depuis = lambda quoi: {str(k): when for k, x in commun.lire_json(f"{reglages.RELECTURE}/{pr['number']}.{quoi}.json").items()  # noqa: E731
                           if isinstance(x, dict) and (when := commun.epoch(x.get("date")) or 0) >= relue}  # fmt: skip
    corriges, en_cours, classes = depuis("corriges"), depuis("en_cours"), depuis("classes")
    ouvertes = [r for r in ouvertes if str(r.get("id")) not in classes]  # le propriétaire a dit qu'il n'y avait rien à y faire
    passages = [*(data.get("historique") or []), {k: data.get(k) for k in ("relecteur", "sha", "date")}]
    relecteurs = {}
    for x in passages:  # le dernier passage de chacun
        relecteurs[x.get("relecteur") or "codex"] = {"date": x.get("date"), "a_jour": x.get("sha") == pr.get("headRefOid")}
    a_jour, resolues = data.get("sha") == pr.get("headRefOid"), [r for r in remarques if r.get("statut") == "résolu"]
    # Depuis, ses seules corrections ont pu être vérifiées (verification.py) : ce qui en a été dit sur CETTE version.
    verif = (data.get("verifications") or [{}])[-1]
    ici = set(verif.get("points") or []) if verif.get("sha") == pr.get("headRefOid") and not a_jour else set()
    return {
        "a_jour": a_jour,
        "verifiee": {k: verif[k] for k in ("relecteur", "date")} if ici and all(str(r["id"]) in ici for r in resolues) else None,
        "bloquantes_ici": sum(1 for r in ouvertes if r.get("gravite") == "bloquant" and (a_jour or str(r["id"]) in ici)),
        "sha": data.get("sha"), "date": data.get("date"),
        "relecteur": data.get("relecteur") or "codex", "tours": data.get("tours") or 1, "relecteurs": relecteurs,
        "resume": data.get("resume"),
        "bloquantes": sum(1 for r in ouvertes if r.get("gravite") == "bloquant"),
        "importantes": sum(1 for r in ouvertes if r.get("gravite") == "important"),
        "mineures": sum(1 for r in ouvertes if r.get("gravite") == "mineur"),
        "remarques": [{**r, "corrige": str(r["id"]) in corriges, "en_cours": None if str(r["id"]) in corriges else en_cours.get(str(r["id"]))} for r in shown(ouvertes)],
        "resolues": shown(resolues),
    }  # fmt: skip


def ouverts(prs):
    """[{pr, titre, etat, branche, relecteur, points}] des PR relues où il reste des points, la plus récente d'abord : les mêmes que ceux
    de leur carte. Une PR fermée sans être fusionnée n'est jamais arrivée sur main : ses points n'ont plus d'objet."""
    try:
        relues = {int(nom[:-5]) for nom in os.listdir(reglages.RELECTURE) if re.fullmatch(r"\d+\.json", nom)}
    except OSError:
        return []
    out = []
    for pr in prs or []:
        vu = review_of(pr) if pr["number"] in relues and pr["state"] != "CLOSED" else None
        if vu and vu["remarques"]:
            out.append({"pr": pr["number"], "titre": pr["title"], "etat": pr["state"], "branche": pr["headRefName"], "relecteur": vu["relecteur"], "points": vu["remarques"]})
    return out


def classer(number, refs, annuler=False):
    """Le propriétaire écarte ces points : ni à corriger, ni à compter. Rend None, ou l'erreur. Une relecture suivante qui les relève encore les rouvre."""
    relecture = commun.lire_json(f"{reglages.RELECTURE}/{number}.json")
    if not relecture or set(refs) - {str(r.get("id")) for r in relecture.get("remarques", [])}:
        return "ces points ne sont pas dans la dernière relecture de cette PR"
    path = f"{reglages.RELECTURE}/{number}.classes.json"
    faits = commun.lire_json(path)
    for ref in refs:
        faits.pop(ref, None) if annuler else faits.update({ref: {"date": commun.now_iso()}})
    commun.ecrire_json(path, faits)
    return None


def review_request(number):
    """La relecture demandée, si elle n'est pas finie : {etat: demandee|en_cours|attente|echec, relecteur, quand…}. `corriges` : la vérification
    des seules corrections."""
    asked, step = commun.lire_json(f"{reglages.RELECTURE}/demandes/{number}.json"), commun.lire_json(f"{reglages.RELECTURE}/{number}.etat.json")
    when = commun.epoch(step.get("quand")) or 0
    if step.get("etat") == "en_cours" and time.time() - when > reglages.RELECTURE_FIN:  # un relecteur arrêté net n'a rien dit de sa fin
        step = {}
    if step and not (asked and (commun.epoch(asked.get("quand")) or 0) > when):
        return {"etat": step.get("etat"), "relecteur": step.get("relecteur"), "quand": when,
                "jusqu_a": step.get("jusqu_a"), "erreur": step.get("erreur"), "corriges": bool(step.get("corriges"))}  # fmt: skip
    return {"etat": "demandee", "relecteur": asked.get("relecteur"), "quand": commun.epoch(asked.get("quand")), "corriges": bool(asked.get("corriges"))} if asked else None
