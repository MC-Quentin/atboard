"""Les agents : leur session, leurs jetons, la mémoire de leur tâche."""

import re

from atboard.jetons import prix, releve
from atboard.machine import processus, rattachement
from atboard.socle import commun, comptes, reglages, systeme


def sessions(procs, fils, lu=rattachement.cwd, ailleurs=()):
    """Les sessions ouvertes (ni les serveurs de Claude, ni les relectures : `ailleurs`). Claude Code tient une fiche par processus, et
    l'outil la même pour les agents des autres programmes (atboard/moteurs/) : identifiant de la conversation, dossier, état. `procStart` écarte la fiche d'un ancien processus de même numéro."""
    out = []
    for pid, p in procs.items():
        tenue = systeme.session_agent(p.argv)
        if not tenue and (processus.programme(p.argv)[0] != "claude" or p.argv[1:2] == ["remote-control"]) or pid in ailleurs:
            continue
        compte, fiche = None, {}
        for nom, profil in comptes.journaux().items():
            lue = commun.lire_json(f"{profil}/sessions/{pid}.json")
            if str(lue.get("procStart")) == str(p.tics):
                compte, fiche = nom, lue
        path = rattachement.dossier_de(fiche.get("cwd") or lu(pid))
        nomme = p.argv[p.argv.index("--remote-control") + 1] if "--remote-control" in p.argv[:-1] else None
        a = rattachement.appartenance(path) if path and path != reglages.MAIN else {"tache": None, "branche": None, "titre": nomme or (tenue[0] if tenue else "Session Claude"), "pr": None}
        ident = fiche.get("sessionId")
        out.append({**a, "compte": compte, "conversation": ident if re.fullmatch(r"[0-9a-f-]{36}", str(ident)) else None,
                    "etat": "attend" if systeme.statut(fiche) in ("repos", "question", "autorisation") else "travaille", "depuis": int(p.debut), "pids": processus.arbre(pid, fils)})  # fmt: skip
    return out


def jetons(resume, tache, conversation):
    """Ce qu'a consommé cette tâche, ou cette conversation hors d'une tâche. Sans son coût en $ : cette réponse se lit sans session."""
    b = releve.de_tache(resume, tache) or resume.get("conversations", {}).get(conversation)
    return {k: b[k] for k in ("traites", *prix.SORTES, "part_cout")} if b else None


def par_tache(ouvertes, lignes, procs, resume):
    """Ce que chaque tâche occupe en ce moment : son agent et tout ce qu'elle fait tourner, chaque processus compté une
    fois. Une ligne lancée par une session est à cette session ; sinon à la tâche de son dossier. Pose `groupe`."""
    groupes, qui = {}, {}

    def groupe(nom, de):
        return groupes.setdefault(nom, {"groupe": nom, **{k: de[k] for k in ("tache", "branche", "titre", "pr")}, "compte": None, "agent": None,
                                        "depuis": de["depuis"], "mo": None, "jetons": None, "pids": set(), "autres": []})  # fmt: skip

    for x in ouvertes:
        nom = x["tache"] or x["branche"] or x["titre"]
        g = groupe(nom, x)
        g.update(compte=x["compte"], agent=x["etat"], jetons=jetons(resume, x["tache"], x["conversation"]), depuis=min(g["depuis"], x["depuis"]))
        g["pids"].update(x["pids"])
        qui.update((pid, nom) for pid in x["pids"])
    for x in lignes:
        pids = x.pop("pids", None) or []
        nom = next((qui[pid] for pid in pids if pid in qui), None) or x["tache"] or x["branche"] or x["nom"]
        g = groupe(nom, x)
        x["groupe"] = nom
        g["pids"].update(pids)
        if not pids and x.get("mo"):  # un aperçu, un conteneur : mesurés par leur cgroup
            g["autres"].append(x["mo"])
        if x["depuis"] and not g["agent"]:
            g["depuis"] = min(g["depuis"] or x["depuis"], x["depuis"])
    out = []
    for g in groupes.values():
        pids, autres = g.pop("pids"), g.pop("autres")
        if pids or autres:
            g["mo"] = rattachement.mesure(pids, procs)["mo"] + sum(autres)
        out.append(g)
    actifs = {x["groupe"] for x in lignes if x["ou"] == "machine" and x["etat"] != "ouvert"}
    return sorted(out, key=lambda g: (g["groupe"] not in actifs, g["agent"] != "travaille", g["agent"] is None, g["depuis"] or 0))
