"""Tout ce que la page montre, en un seul objet : /__versions/donnees.

Le noyau y met ce que tout projet a : son dépôt, ses branches, leurs PR, les tâches et les comptes. Ce qu'un projet a en
propre, un de ses modules l'ajoute (socle/modules.py) : `donnees` reçoit l'objet entier une fois bâti, `carte` celle de chaque
branche. La page tient une clé absente pour vide. Ce qu'un module ajoute là va à TOUTE session admise, pas au seul propriétaire.
"""

import json
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from atboard.jetons import releve
from atboard.livraison import contenu, croiser, operations, registre
from atboard.outil import nouveaute
from atboard.pr import acquis, conflits, decider, github, regles, rendu
from atboard.relecture import conseil, points
from atboard.socle import commun, depot, modules, reglages, systeme
from atboard.taches import finies, parcours
from atboard.versions import cartes, gardees, historique, publication, quotas

SESSION_URL_RE = re.compile(r"^https://claude\.ai/code/session_[A-Za-z0-9]+$")


def prs_rejointes(prs, wts):
    """{branche: (n° et tête de la PR ouverte que sa tâche a rejointe)} : ses commits sont ceux de cette PR, pas les siens."""
    ouvertes = {pr["number"]: pr for pr in prs or [] if pr["state"] == "OPEN"}
    return {branche: ouvertes[t["rejointe"]] for branche, t in wts.items() if t.get("rejointe") in ouvertes}


def reste_a_pousser(local, pushed, main_sha, summary):
    """Ce que cette branche a de plus ici que sur GitHub, tant qu'elle n'est pas close."""
    if not local or local == pushed or summary and summary["etat"] != "OPEN":
        return 0
    return decider.compter_non_pousses(local, main_sha, pushed)


def a_essayer(pr, siennes):
    """La règle de pr/decider.py ; un dépôt qui la fait échouer sur une PR ne prive pas la page de toutes les autres."""
    try:
        return not decider.pas_a_essayer(pr, siennes)
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        commun.dire(f"PR #{pr['number']} à essayer ? {type(exc).__name__}")
        return False


def adresse_du_depot():
    """L'adresse du dépôt sur GitHub, ou None."""
    nom = depot.nom_github()
    return f"https://github.com/{nom}" if nom else None


def build_data():
    genere = int(time.time())  # avant tout : ce qui change pendant ce calcul n'y est peut-être pas
    quota = threading.Thread(target=quotas.refresh_quotas, daemon=True)
    quota.start()
    with ThreadPoolExecutor(2) as pool:  # le réseau, tout ensemble
        asked = [pool.submit(f) for f in (github.refresh_remote, github.github_prs)]
    remote, prs = (a.result() for a in asked)
    main_sha = depot.brut("rev-parse", reglages.ORIGINE).strip()
    local_main = depot.brut("rev-parse", reglages.BRANCHE).strip()
    by_branch = {}
    for pr in prs or []:
        if not pr.get("isCrossRepository"):  # la branche d'un fork porte parfois le nom d'une des nôtres
            by_branch.setdefault(pr["headRefName"], pr)  # la plus récente d'abord
    procs, codex_busy = systeme.processes()
    wts = cartes.worktree_info(procs)
    rejointes = prs_rejointes(prs, wts)
    connues = acquis.connues(prs)
    entrees, rangees = acquis.fusionnees(connues), finies.montrer(connues, {t["nom"]: (t.get("session"), t.get("conversation")) for t in wts.values()})

    raw = depot.brut("for-each-ref", f"--format=%(refname){historique.SEP}%(objectname){historique.SEP}%(committerdate:unix)", "refs/heads", "refs/remotes/origin")
    refs = {}
    for line in raw.split("\n"):  # pas splitlines : un nom de branche peut contenir U+2028
        if not line:
            continue
        ref, sha, when = line.split(historique.SEP)
        if ref.startswith("refs/heads/"):
            name, side = ref[11:], "local"
        else:
            name, side = ref[20:], "distant"
            if name == "HEAD" or name.startswith("pr/") or (remote is not None and name not in remote):
                continue
        if name == reglages.BRANCHE:
            continue
        entry = refs.setdefault(name, {"nom": name})
        entry[side] = sha
        entry["date"] = max(entry.get("date", 0), int(when))
    for branche, t in wts.items():  # une tâche dont la branche n'existe plus reste une tâche : le commit où elle en est la montre
        if branche not in refs and t.get("detachee"):
            refs[branche] = {"nom": branche, "local": t["detachee"], "sans_branche": True, "date": int(depot.brut("log", "-1", "--format=%ct", t["detachee"], timeout=10).strip())}

    # PR ouverte dont la branche n'est pas chez nous (fork, référence pas encore reçue) : sa tête, demandée à GitHub.
    for pr in prs or []:
        if pr["state"] == "OPEN" and (pr.get("isCrossRepository") or pr["headRefName"] not in refs):
            oid = github.fetch_pr_head(pr)
            if oid:
                name = f"{pr['headRefName']} (#{pr['number']})"
                refs[name] = {"nom": name, "distant": oid, "date": int(depot.brut("log", "-1", "--format=%ct", oid, timeout=10).strip())}
                by_branch[name] = pr

    branches, pretes = [], []
    siennes = [(t["nom"], branche, t.get("session"), t.get("conversation")) for branche, t in wts.items()]
    tips = [main_sha]
    for name, entry in refs.items():
        local, distant = entry.get("local"), entry.get("distant")
        pr = by_branch.get(name)
        summary = cartes.pr_summary(pr, (wts.get(name) or {}).get("nom")) if pr else None
        head = distant or local
        pushed = distant
        local_ahead = stale = False
        if local and local != head:
            local_ahead = depot.est_ancetre(head, local)
        if summary and summary["etat"] == "OPEN":
            # La tête de la PR : ce que la CI, la relecture et la fusion voient (jamais des commits locaux).
            oid = github.fetch_pr_head(pr)
            if oid:
                head = pushed = oid
                files = github.pr_files(oid)
                summary["risque"] = regles.risk_of(pr, files)
                summary["exige"] = regles.merge_requirements(summary["risque"], files, rendu.examiner(pr, oid), regles.hors_de_github(pr))
                siens = conflits.fichiers(main_sha, oid) if summary["base"] == reglages.BRANCHE else None
                if siens:  # su ici dès que main a bougé, avant que GitHub ne le dise
                    pr = {**pr, "mergeable": "CONFLICTING"}
                    summary.update(conflit=True, conflits=siens[:20])
            else:  # introuvable pour l'instant : jamais l'ancien commit sous la CI et la relecture du nouveau
                stale = True
                summary.update(ci="attente", relecture=None, verifications=[], apercu_ouvert=False, tete=None)
            summary["fusionnable"] = bool(oid) and regles.fusionnable(pr, summary["risque"])
            cartes.tenir_corrections(summary, wts.get(name))
        elif local_ahead and prs is not None:  # GitHub muet : il y a peut-être une PR, on garde ce qui est poussé
            head = local  # pas de PR : le travail local compte, poussé ou non
        behind, ahead = map(int, depot.brut("rev-list", "--left-right", "--count", f"{main_sha}...{head}", timeout=20).split())
        age_days = (time.time() - entry["date"]) / 86400
        if summary and summary["etat"] == "OPEN":
            kind = "active"
        elif summary and summary["etat"] == "MERGED":
            kind = "fusionnee"
        elif summary and summary["etat"] == "CLOSED":
            kind = "fermee" if ahead else "dans_main"
        elif name.startswith(depot.LIVRAISON) and ahead:
            kind = "livraison"  # à sa place même ancienne, et même ouverte dans un worktree : ce n'est jamais une tâche sans PR
        elif name in wts and local and local == wts[name].get("posee"):
            kind = "dans_main"  # posée sur main d'un geste (poser.py) : git, lui, ne relie pas les deux commits
        elif name in wts and wts[name]["nom"] in rangees or name not in wts and head in entrees:  # sa PR portait un autre nom, ou main a déjà tout (taches/finies.py)
            kind, ahead = "fusionnee" if name not in wts or rangees[wts[name]["nom"]]["numero"] else "dans_main", 0
        elif name in wts:
            kind = "active"  # tâche en cours, même sans commit
        elif ahead == 0:
            kind = "dans_main"
        elif name.startswith("tache/") and age_days < 14:
            kind = "active"
        else:
            kind = "dormante"
        a_pousser = 0 if kind in ("dans_main", "fusionnee") else reste_a_pousser(local, pushed, main_sha, summary)
        if finie := rangees.get((wts.get(name) or {}).get("nom")):
            wts[name]["finie"] = finie
        if name in rejointes and not summary:
            tete = github.fetch_pr_head(rejointes[name])
            a_pousser = ahead = decider.compter_non_pousses(local or head, main_sha, tete)
        tache = wts.get(name) or {}
        seuls = tache.get("seuls") or 0  # commités sur un HEAD détaché : ni sa branche ni GitHub ne les ont, et la carte le dit
        a_pousser += seuls
        if entry.get("sans_branche"):  # le commit où elle est peut être celui d'une `release/…` : seuls ceux qu'elle a faits sont à elle
            ahead = a_pousser = seuls
        a_decider = decider.prete((summary or {}).get("fusionnable"), a_pousser, tache.get("session"), tache.get("conversation"), tache.get("nom"))
        a_faire = rendu.en_mots(summary["exige"], pr["headRefOid"]) if summary and summary.get("exige") else []
        if a_decider:
            pretes.append({**decider.fiche(pr, tache.get("nom")), "a_faire": a_faire})
        essai = bool(summary and summary["brouillon"] and not stale and a_essayer(pr, siennes))
        if essai:
            pretes.append({**decider.fiche(pr, tache["nom"]), "a_faire": a_faire, "essai": True})
        item = {
            "nom": name, "tete": head[:12], "perimee": stale, "date": entry["date"], "type": kind,
            "avance": ahead, "retard": behind,
            "locale": bool(local), "poussee": bool(distant),
            "non_poussee": bool(a_pousser and pushed), "a_pousser": a_pousser, "a_decider": a_decider, "a_essayer": essai,
            "pr": summary, "tache": wts.get(name), "compte": conseil.compte_de(name, pr, wts.get(name)),
        }  # fmt: skip
        if summary and summary["etat"] == "OPEN":
            summary["relecteur_conseille"] = conseil.de_la_pr(name, pr, wts.get(name))
        modules.appeler("carte", item, name, wts.get(name))
        branches.append(item)
        if ahead > 0 and kind in ("active", "dormante", "livraison", "fermee"):
            tips.append(head)

    closed = github.closed_prs(prs)
    tips += [pr["headRefOid"] for pr in closed]
    fmt = historique.SEP.join(["%H", "%P", "%ct", "%s", "%(trailers:key=Claude-Session,valueonly,separator=%x2C)"])
    log_out = depot.brut("log", "--date-order", f"--format={fmt}", *dict.fromkeys(tips), timeout=60)
    commits = []
    for line in log_out.split("\n"):
        parts = line.split(historique.SEP)
        if len(parts) < 4:
            continue
        sha, parents, when, subject = parts[:4]
        item = {"s": sha[:12], "p": [p[:12] for p in parents.split()], "t": int(when), "m": subject}
        if numero := contenu.numero(subject):
            item["pr"] = numero
        url = parts[4].split(",")[0].strip() if len(parts) > 4 else ""
        if SESSION_URL_RE.match(url):
            item["c"] = url  # la conversation Claude qui a écrit ce commit
        commits.append(item)
    on_main = historique.reach(main_sha[:12], {c["s"]: c["p"] for c in commits})
    quota.join(3)  # prêt depuis longtemps d'ordinaire ; en retard, il servira au prochain relevé

    merged = {}
    for pr in prs or []:
        if pr["state"] == "MERGED":
            merged[pr["number"]] = {"numero": pr["number"], "titre": pr["title"], "branche": pr["headRefName"],
                                    "url": pr["url"], "ajouts": pr.get("additions"), "retraits": pr.get("deletions"),
                                    "fichiers": pr.get("changedFiles"), "auteur": (pr.get("author") or {}).get("login")}  # fmt: skip

    donnees = {
        "genere": genere,
        "github": prs is not None,
        "a_relire": github.a_relire(prs),
        "depot": adresse_du_depot(),
        "main": {"tete": main_sha[:12], "locale": local_main[:12], "date": int(depot.brut("log", "-1", "--format=%ct", main_sha).strip())},
        "branches": sorted(branches, key=lambda b: -b["date"]),
        "passees": historique.past_prs(closed, commits, on_main, releve.lire()),  # avant `commits` : pose leur `f`
        "commits": commits,
        "fusions": merged,
        "points": points.ouverts(prs),
        "agents": cartes.agents_info(procs, codex_busy),
        "nouveaute": nouveaute.constater()["etat"] == "nouvelle",  # le détail : la route « outil »
    }
    du_noyau = set(donnees)
    modules.appeler("donnees", donnees)
    for cle in set(donnees) - du_noyau:  # ce qu'un module ajoute et qui ne s'écrit pas en JSON ne prive pas la page de tout le reste
        try:
            json.dumps(donnees[cle])
        except (TypeError, ValueError) as exc:
            commun.dire(f"module (donnees) : « {cle} » écartée : {type(exc).__name__}")
            del donnees[cle]
    dire_livraison(donnees, prs, main_sha)
    if "livraisons" not in donnees:  # ni module, ni registre ne disent de livraisons, le projet se compare à sa dernière version publiée
        donnees["publication"] = dire_publication(prs, main_sha)  # au propriétaire seul (service.py)
    parcours.poser(donnees["branches"], "Livraison" if donnees.get("livraison") else "Publication" if donnees.get("publication") else "Archivage")
    noter_ce_qui_attend(donnees, wts, pretes if prs is not None else decider.GARDER)
    return donnees


def noter_ce_qui_attend(donnees, wts, pretes):
    """Le relevé de pr/decider.py suit la page : ce qu'elle vient de calculer n'attend pas le prochain tour du suivi."""
    try:
        questions = [q for t in wts.values() for q in decider.questions_de(t["nom"], t["conversation"])]
        decider.retenir(questions, pretes, en_service(donnees))
    except Exception as exc:  # noqa: BLE001  la page se passe de ce relevé
        commun.dire(f"ce qui attend : {type(exc).__name__} : {str(exc)[:200]}")


def en_service(donnees):
    """Les versions en production, ou la dernière publiée ; vide : on ne sait pas."""
    if donnees.get("livraison"):
        sures = all(x.get("version") and not x.get("doute") for x in donnees.get("livraisons") or () if isinstance(x, dict) and x.get("retenue"))
        return donnees["livraison"]["production"] if sures else []
    return [f"version {donnees['publication']['derniere']}"] if donnees.get("publication") else []


def dire_livraison(donnees, prs, main_sha):
    """Si le projet ou le registre d'Atboard disent des livraisons (croiser.py) : ce qui est en production, ce qui attend (None : contenu
    inconnu), l'opération en route, celle de chaque tâche de livraison, et ce que porte chaque `release/…`."""
    try:
        if not reglages.ESSAI:
            registre.constater(donnees.get("livraisons"))
        ops = registre.toutes()
        if croisees := croiser.croiser(donnees.get("livraisons"), registre.lignes(ops[::-1])):
            donnees["livraisons"] = croisees
        demandent = {t["nom"] for b in donnees["branches"] if (t := b.get("tache") or {}).get("livraison") is not None and any(q["livraison"] for q in decider.questions_de(t["nom"], t["conversation"]))}
        for b in donnees["branches"]:
            t = b.get("tache") or {}
            if t.get("livraison") is not None and (op := next((op for op in ops if registre.tache_de(op) == t["nom"]), None)):
                t["livraison"] = {"id": op["id"], "etat": operations.etat_vu(op, demandent), "reste": op.get("reste")}
        for n, commit in contenu.fusionnees(prs, main_sha).items():
            if n in donnees.get("fusions", ()):
                donnees["fusions"][n]["commit"] = commit
        vu = contenu.etat(donnees.get("livraisons"), prs, main_sha)
        if vu:
            elements = vu["elements"][::-1]  # le plus récent d'abord
            donnees["livraison"] = {"attente": len(elements) if vu["connu"] else None, "prs": sum(bool(e["numero"]) for e in elements), "titres": nouveaute.titres([e["titre"] or e["sujets"][-1] for e in elements]),
                                    "production": [f"{x['composant']} {x['version']}".strip() for x in vu["production"]],
                                    "tourne": [{k: x[k] for k in ("composant", "version", "date", "doute") if x.get(k)} for x in vu["production"]]}  # fmt: skip
            donnees["livraison"]["contenu"] = contenu.par_composant(donnees["livraisons"], prs, main_sha)
            if op := operations.courante(ops):
                donnees["livraison"]["operation"] = {"id": op["id"], "etat": operations.etat_vu(op, demandent), "reserves": op.get("reserves") or [], **({"genre": op["genre"]} if op.get("genre") else {})}
        for b in donnees["branches"]:
            if b["type"] == "livraison":
                b["livraison"] = contenu.de_branche(b["tete"], main_sha, vu, donnees.get("livraisons"))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:  # la page se passe de ce compte
        commun.dire(f"livraison : {type(exc).__name__} : {str(exc)[:200]}")


def dire_publication(prs, main_sha):
    """Ce qui attend une version (publication.py), et les commits que la dernière publiée n'a pas."""
    if not (vu := publication.constater()):
        return vu
    try:
        return {**vu, "contenu": contenu.de_la_version(vu["derniere"], prs, main_sha)}
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:  # la page se passe de ce compte
        commun.dire(f"publication : {type(exc).__name__} : {str(exc)[:200]}")
        return vu


def _recompute():
    with gardees._payload_lock:
        gardees._payload["perimee"] = False
    try:
        donnees = build_data()
        body = json.dumps(donnees, ensure_ascii=False, separators=(",", ":")).encode()
        with gardees._payload_lock:
            gardees._payload.update(body=body, at=0.0 if gardees._payload["perimee"] else time.monotonic(), vite=bool(donnees.get("a_relire")))
    except Exception as exc:  # noqa: BLE001  la page garde les dernières données ; le journal dit pourquoi
        commun.dire(f"donnees : {type(exc).__name__} : {exc}")
    finally:
        with gardees._payload_lock:
            gardees._payload["busy"] = False


def data_payload():
    """Les données, tout de suite : la dernière version calculée (la page la redemande vite si elle a plus
    d'une minute), recalculée en arrière-plan au plus toutes les 30 s (fetch de GitHub + gh : ≈ 4 s) ; 4 s tant que GitHub calcule si les
    PR ouvertes se fusionnent encore (pr/github.py, `a_relire`)."""
    with gardees._payload_lock:
        body, age, busy = gardees._payload["body"], time.monotonic() - gardees._payload["at"], gardees._payload["busy"]
        start = age > (4 if gardees._payload["vite"] else 30) and not busy
        if start:
            gardees._payload["busy"] = True
    if body is None:
        if start:
            _recompute()
        else:
            while gardees._payload["busy"]:
                time.sleep(0.2)
        return gardees._payload["body"] or b"{}"
    if start:
        threading.Thread(target=_recompute, daemon=True).start()
    return body
