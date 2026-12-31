"""Attendre la CI d'une PR, puis dire à l'agent où elle en est."""

import json
import os
import time

from atboard.ci import lieux
from atboard.pr import regles, rendu, tests
from atboard.socle import ajustes, commun, depot, reglages


def dire_rendu(pr):
    """Ce que le propriétaire aura à regarder, d'après les mêmes règles que sa page ; None si le projet n'a pas de site, ou pas
    d'aperçu où le regarder : rien ne lui sera demandé."""
    if not (regles.a_un_site() and regles.a_un_apercu()):
        return None
    commit = pr["headRefOid"] if depot.has_commit(pr["headRefOid"]) else None
    vu = rendu.examiner(pr, commit)
    if not vu["site"]:
        return "Aperçu : pas conseillé, rien du site ne change."
    if vu["invisible"]:
        return f"Aperçu : pas conseillé, tu as déclaré que rien ne se voit ({vu['invisible']})."
    if vu.get("essaye"):
        return "Aperçu : pas conseillé de nouveau, le propriétaire l'a ouvert avant de valider la PR."
    pourquoi = f" ; ta déclaration ne compte pas : {vu['ecartee']}" if vu["ecartee"] else ""
    return (f"Aperçu : conseillé au propriétaire, le code du site change ({rendu.site_change(commit) if commit else '?'}){pourquoi}. "
            f'Si vraiment rien ne se voit : `{commun.commande()} se-voit non "<raison>"`.')  # fmt: skip


def cmd_pr_attendre(argv):
    """Attend la CI de la PR (jamais la relecture : elle se fait à la demande du propriétaire), puis résume
    la CI et la dernière relecture si elle porte sur cette tête."""
    number = argv[0].lstrip("#") if argv else None
    limit = int(os.environ.get("ATBOARD_PR_WAIT", "1500"))
    fields = "number,headRefName,headRefOid,isCrossRepository,isDraft,state,url,labels,statusCheckRollup"
    view = ["gh", "pr", "view", *([number] if number else []), "--json", fields]
    deadline = time.monotonic() + limit
    told = False
    while True:
        try:
            pr = json.loads(commun.run(view, cwd=os.getcwd(), timeout=60))
        except (RuntimeError, ValueError) as exc:
            commun.die(f"PR introuvable pour cette branche ({exc}). Pousse ta branche et ouvre la PR (gh pr create).", 2)
        if pr["isDraft"] and ajustes.valeur("pr.validation"):
            commun.die(f"PR #{pr['number']} en brouillon : sa CI passera quand le propriétaire l'aura essayée et validée. Travail fini, vérifié et poussé : "
                       "dis-lui quoi essayer et arrête-toi. Ne lance pas `gh pr ready`.", 2)  # fmt: skip
        if pr["isDraft"]:
            commun.die(f"PR #{pr['number']} en brouillon : pas de CI. `gh pr ready {pr['number']}` quand elle est FINIE (une fois).", 2)
        tests.tenir([pr])  # s'ils passent ailleurs que chez GitHub, ils n'attendent pas le prochain tour du suivi
        etat, ci, ailleurs = regles.ci_state(pr), regles.ci_summary(pr), regles.hors_de_github(pr)
        if etat == "refusee":
            print(f"PR #{pr['number']} ({pr['url']}) — {regles.dire_refus(pr)}.")
            print("Ton code n'y est pour rien : n'y change rien, ne pousse pas pour relancer la CI. Dis-le au propriétaire et arrête-toi.")
            return 3
        if etat in ("ok", "echec"):
            break
        if time.monotonic() >= deadline:
            print(f"⚠ Délai dépassé ({limit} s) : {ci}.")
            return 3
        if not told:
            commun.dire(f"atboard : PR #{pr['number']} — attente {'de ses tests, ' + lieux.nom(lieux.de(pr)) if ailleurs else 'de la CI'} ({limit} s au plus)…")
            told = True
        time.sleep(30)
    print(f"PR #{pr['number']} ({pr['url']}) — {ci}")
    for vu, nom, url in regles.latest_checks(pr):
        if regles.rate(vu):
            print(f"  ✗ {nom} : {vu} — {url or tests.a_corriger(pr)}")
    if a_regarder := dire_rendu(pr):
        print(a_regarder)
    review = {}
    try:
        with open(f"{reglages.RELECTURE}/{pr['number']}.json", encoding="utf-8") as f:
            review = json.load(f)
    except (OSError, ValueError):
        pass
    blocking = []
    if review.get("sha") == pr["headRefOid"]:
        open_findings = [f for f in review.get("remarques", []) if f.get("statut") != "résolu"]
        blocking = [f for f in open_findings if f.get("gravite") == "bloquant"]
        qui = reglages.RELECTEURS.get(review.get("relecteur"), review.get("relecteur") or "?")
        print(f"Relecture de {pr['headRefOid'][:8]} ({qui}, tour {review.get('tours', 1)}) : "
              f"{len(open_findings)} remarque(s) ouverte(s), dont {len(blocking)} bloquante(s).")
        for f in open_findings:
            print(f"  {f.get('id', '')} [{f.get('gravite')}] {f.get('ou', '')} — {f.get('texte', '')}")
    elif review:
        print(f"Relecture : la dernière ({review.get('sha', '?')[:8]}) porte sur une version précédente ; une nouvelle "
              "relecture se fait seulement à la demande du propriétaire. Ne la demande pas toi-même.")
    else:
        print("Relecture : à la demande du propriétaire (aucune automatique). Ne la demande pas toi-même.")
    print("Règle : corrige la CI en échec ; corrige les remarques bloquantes UNE fois et marque-les "
          f"(`{commun.commande()} corrige {pr['number']} <réf>…`, `--en-cours` en les commençant) ; s'il en reste "
          "après deux tours de relecture, arrête-toi et résume au propriétaire ce qui reste, sans boucler : un point ouvert "
          "n'empêche pas de livrer, il reste dans la liste des points ouverts de la page.")
    if ajustes.valeur("pr.validation"):
        print(f"La CI se corrige sur la PR prête. Si ta correction change ce que le propriétaire a essayé, remets d'abord la PR en brouillon (`gh pr ready {pr['number']} --undo`), "
              "pousse, dis-lui quoi essayer et arrête-toi.")  # fmt: skip
    return 0 if etat == "ok" and not blocking else 1
