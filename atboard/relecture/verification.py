"""Faire vérifier les seules corrections d'une relecture, sans relire la PR : beaucoup moins à lire, et ce que l'agent disait corrigé l'est
vraiment, ou se rouvre.

Le relecteur répond remarque par remarque : celles que l'agent dit corrigées, et celles déjà vérifiées sur une version d'avant, car un
changement a pu les rouvrir. Il n'en relève pas de nouvelle : une réponse sur autre chose ne compte pas. La relecture garde son commit et sa
date, seules ses remarques changent d'état ; `verifications` note qui a vérifié quoi, et sur quelle version (points.py)."""

import datetime as dt

from atboard.discord import annonces, niveaux
from atboard.relecture import consignes, passe, points
from atboard.socle import commun, depot, reglages

RIEN = "aucune correction à vérifier : l'agent n'en a déclaré aucune depuis la dernière relecture"


def a_verifier(n):
    """(les remarques que l'agent dit corrigées, celles déjà vérifiées) de la dernière relecture de cette PR."""
    vue = points.review_of({"number": n})
    toutes = {str(r["id"]): r for r in commun.lire_json(_fichier(n)).get("remarques", [])}
    return ([toutes[str(r["id"])] for r in vue["remarques"] if r["corrige"]], [toutes[str(r["id"])] for r in vue["resolues"]]) if vue else ([], [])


def _fichier(n, quoi=""):
    return f"{reglages.RELECTURE}/{n}{quoi}.json"


def verifier(pr, relecteur):
    n, sha, avant = pr["number"], pr["headRefOid"], commun.lire_json(_fichier(pr["number"]))
    dites, vues = a_verifier(n)
    if not dites:
        raise RuntimeError(RIEN)
    declarees = commun.lire_json(_fichier(n, ".corriges"))
    voulues = {str(r["id"]) for r in (*dites, *vues)}
    with passe.au_calme(pr, relecteur) as (dossier, base):
        ancien = avant.get("sha") or ""
        depuis = ancien if ancien and ancien != sha and depot.est_ancetre(ancien, sha) else base
        liste = lambda siennes: "\n".join(f"- {r['id']} « {r.get('titre') or 'sans titre'} » [{r['gravite']}] {r['ou']} — {r['texte']}" for r in siennes) or "(aucune)"  # noqa: E731
        prompt = consignes.VERIFIER.format(n=n, titre=pr["title"], sha=sha[:8], avant=ancien[:8] or "?", depuis=depuis[:12], regles=consignes.regles(),
                                           projet=consignes.du_projet(sha, base), dites=liste(dites), vues=liste(vues))  # fmt: skip
        rel = passe.interroger(pr, relecteur, dossier, prompt, depuis, verification=True)
    rendues = {str(r["id"]): r for r in rel["remarques"] if str(r["id"]) in voulues}
    if not {str(r["id"]) for r in dites} & rendues.keys():
        raise RuntimeError("le relecteur n'a répondu sur aucune des corrections")
    remarques = [_jugee(r, rendues.get(str(r["id"]))) for r in avant["remarques"]]
    qui, reste = reglages.RELECTEURS[relecteur], [r for r in remarques if str(r["id"]) in rendues and r["statut"] != "résolu"]
    corps, compte = passe.commentaire({"resume": avant.get("resume") or "", "remarques": remarques}, ancien, reglages.RELECTEURS.get(avant.get("relecteur"), avant.get("relecteur") or "?"))
    corps += f"\n\n_Corrections vérifiées par {qui} au commit `{sha[:8]}` : {_bilan(rendues, reste)}. Le reste de la PR n'a pas été relu._"
    if annonces.ESSAI:
        print(corps)
        return
    passe.poser_commentaire(n, corps)
    passe.etiqueter(n, compte["bloquant"] > 0)
    fait = {"relecteur": relecteur, "sha": sha, "date": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "points": sorted(rendues)}
    commun.ecrire_json(_fichier(n), {**avant, "remarques": remarques, "verifications": [*(avant.get("verifications") or []), fait][-20:]})
    for quoi in (".corriges", ".en_cours"):  # ce qui vient d'être vérifié n'est plus « déclaré » ; redit corrigé pendant la vérification, il le reste
        notes = commun.lire_json(_fichier(n, quoi))
        restent = {k: x for k, x in notes.items() if k not in rendues or quoi == ".corriges" and x != declarees.get(k)}
        if restent != notes:
            commun.ecrire_json(_fichier(n, quoi), restent)
    niveaux.signaler("relecture", f"🔎 PR #{n} « {pr['title']} » — corrections vérifiées ({qui}) : {_bilan(rendues, reste)}. {pr['url']}")


def _jugee(avant, rendue):
    """La remarque, avec le verdict : son nom et sa gravité restent ceux de la relecture ; encore ouverte, le relecteur dit ce qui manque."""
    if not rendue:
        return avant
    if rendue["statut"] == "résolu":
        return {**avant, "statut": "résolu"}
    return {**avant, "statut": "toujours ouvert", "texte": rendue["texte"].strip() or avant["texte"], "ou": rendue["ou"].strip() or avant["ou"]}


def _bilan(rendues, reste):
    bonnes = len(rendues) - len(reste)
    return f"{bonnes} bien corrigée{'s' if bonnes > 1 else ''}" + (f", {len(reste)} encore ouverte{'s' if len(reste) > 1 else ''} ({', '.join(str(r['id']) for r in reste)})" if reste else "")
