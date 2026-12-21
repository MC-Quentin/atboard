"""Une relecture telle que la page la montre : ses points, ce que l'agent a déjà corrigé, la demande en cours."""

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
    corriges, en_cours = depuis("corriges"), depuis("en_cours")
    passages = [*(data.get("historique") or []), {k: data.get(k) for k in ("relecteur", "sha", "date")}]
    relecteurs = {}
    for x in passages:  # le dernier passage de chacun
        relecteurs[x.get("relecteur") or "codex"] = {"date": x.get("date"), "a_jour": x.get("sha") == pr.get("headRefOid")}
    return {
        "a_jour": data.get("sha") == pr.get("headRefOid"),
        "sha": data.get("sha"), "date": data.get("date"),
        "relecteur": data.get("relecteur") or "codex", "tours": data.get("tours") or 1, "relecteurs": relecteurs,
        "resume": data.get("resume"),
        "bloquantes": sum(1 for r in ouvertes if r.get("gravite") == "bloquant"),
        "importantes": sum(1 for r in ouvertes if r.get("gravite") == "important"),
        "mineures": sum(1 for r in ouvertes if r.get("gravite") == "mineur"),
        "remarques": [{**r, "corrige": str(r["id"]) in corriges, "en_cours": None if str(r["id"]) in corriges else en_cours.get(str(r["id"]))} for r in shown(ouvertes)],
        "resolues": shown([r for r in remarques if r.get("statut") == "résolu"]),
    }  # fmt: skip


def review_request(number):
    """La relecture demandée, si elle n'est pas finie : {etat: demandee|en_cours|attente|echec, relecteur, quand…}."""
    asked, step = commun.lire_json(f"{reglages.RELECTURE}/demandes/{number}.json"), commun.lire_json(f"{reglages.RELECTURE}/{number}.etat.json")
    when = commun.epoch(step.get("quand")) or 0
    if step.get("etat") == "en_cours" and time.time() - when > 2400:  # relecteur arrêté net : 30 min est son maximum
        step = {}
    if step and not (asked and (commun.epoch(asked.get("quand")) or 0) > when):
        return {"etat": step.get("etat"), "relecteur": step.get("relecteur"), "quand": when,
                "jusqu_a": step.get("jusqu_a"), "erreur": step.get("erreur")}  # fmt: skip
    return {"etat": "demandee", "relecteur": asked.get("relecteur"), "quand": commun.epoch(asked.get("quand"))} if asked else None
