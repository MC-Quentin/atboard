"""Les règles d'une PR, écrites ici seulement : la CI attendue, le risque, ce qu'exige une fusion, ce qui la refuse.

Ce qui est propre à un projet vient de ses réglages (`[pr]`, `[outil]`) : le contrôle requis et ceux qu'on attend, l'étiquette de
risque que pose sa CI, ce qui se voit dans son aperçu, ce qui décrit son installation de l'outil. Sans aucun de ces réglages, une
PR prête se fusionne dès qu'aucun contrôle n'échoue ni ne tourne, au risque `reglages.RISQUE_DEFAUT`, sans aperçu à regarder.
L'aperçu regardé n'est exigé que d'un projet qui a un site ET sait servir un commit à l'essai (la capacité « apercu » d'un de
ses modules) : on n'exige jamais ce que personne ne peut ouvrir.
"""

import re

from atboard.relecture import points
from atboard.socle import modules, reglages

CI_RUNNING = ("", "PENDING", "QUEUED", "IN_PROGRESS", "EXPECTED", "WAITING", "REQUESTED")


RUN_RE = re.compile(r"/actions/runs/(\d+)")


def latest_checks(pr):
    """[(état, nom, adresse)] du dernier passage de chaque workflow. Un passage se lit d'un bloc : `gh pr ready` juste après une
    poussée en lance deux sur le même commit, et celui du brouillon, sauté en entier, ne doit ni masquer le vrai ni le compléter
    (un contrôle qui naît après un autre : absent du vrai passage, rien n'est encore testé)."""
    checks, passages, retenus = pr.get("statusCheckRollup") or [], {}, {}

    def passage(c):
        found = RUN_RE.search(c.get("detailsUrl") or "")
        return int(found[1]) if found else 0  # leurs numéros croissent

    for c in checks:
        passages.setdefault((c.get("workflowName"), passage(c)), []).append(c)
    for (workflow, n), siens in passages.items():
        retenus[workflow] = max(retenus.get(workflow, (False, -1)), (any(c.get("conclusion") != "SKIPPED" for c in siens), n))
    last = {}
    running = lambda c: not c.get("conclusion") and (c.get("state") or "PENDING").upper() in ("PENDING", "EXPECTED")  # noqa: E731
    for c in sorted(checks, key=lambda c: (running(c), c.get("startedAt") or "")):  # relancé, encore en file : sans date
        if passage(c) == retenus[c.get("workflowName")][1]:
            last[c.get("workflowName"), c.get("name") or c.get("context")] = c
    return [((c.get("conclusion") or c.get("state") or c.get("status") or "").upper(), name,
             c.get("detailsUrl") or c.get("targetUrl") or "") for (_, name), c in last.items()]  # fmt: skip


def failed_checks(pr):
    return [{"nom": name, "url": url if url.startswith("https://") else None} for state, name, url in latest_checks(pr)
            if state not in (*CI_RUNNING, "SUCCESS", "SKIPPED", "NEUTRAL")]  # fmt: skip


def echecs_notes(pr, avant):
    """Les contrôles qui ont échoué sur cette PR, à garder d'un tour du suivi à l'autre : GitHub ne montre que le dernier
    commit, et l'échec disparaîtrait avec la correction."""
    casses = {name for state, name, _ in latest_checks(pr) if state in ("FAILURE", "ERROR", "TIMED_OUT", "STARTUP_FAILURE", "ACTION_REQUIRED")}
    return sorted(casses | set(avant or []))


def echecs_passes(pr, notes):
    """[{nom, corrige}] : ceux de ces contrôles qui n'échouent plus. `corrige` : repassé ; sinon son nouveau passage est en route."""
    seen = {name: s for s, name, _ in latest_checks(pr)}
    encore = {c["nom"] for c in failed_checks(pr)}
    return [{"nom": name, "corrige": seen.get(name) in ("SUCCESS", "SKIPPED", "NEUTRAL")} for name in notes if name not in encore]


def attendus():
    """Les contrôles que le projet attend sur toute PR prête : le requis, puis ceux de `CI_CONTROLES`. Aucun : rien n'attend."""
    return [nom for nom in dict.fromkeys([reglages.CI_REQUISE, *reglages.CI_CONTROLES]) if nom]


def ci_state(pr):
    """'ok' seulement si chaque contrôle a réussi (ou n'avait pas lieu d'être), que ceux qu'on attend sont tous là ET que le
    contrôle requis a réussi : des contrôles tous ignorés, ou un état inconnu, ne valent jamais une réussite.

    Sans contrôle requis (`[pr] ci_requise` vide), il suffit qu'un contrôle au moins ait vraiment tourné : un passage sauté en
    entier n'a rien vérifié. Et un projet qui n'attend AUCUN contrôle n'attend rien : sa PR prête sans le moindre contrôle
    est verte (pas de CI, ou une CI qui ne part pas pour ces fichiers). Dès qu'un projet a une CI, lui nommer son contrôle
    requis : sinon une PR se fusionnerait pendant que GitHub tarde à créer ses contrôles."""
    states = latest_checks(pr)
    if not states:
        return "aucune" if pr.get("isDraft") else "attente" if attendus() else "ok"
    if failed_checks(pr):
        return "echec"
    if any(s in CI_RUNNING for s, _, _ in states):
        return "en_cours"
    done = {name: s for s, name, _ in states}
    verifie = done.get(reglages.CI_REQUISE) == "SUCCESS" if reglages.CI_REQUISE else any(s != "SKIPPED" for s in done.values())
    return "ok" if verifie and all(name in done for name in reglages.CI_CONTROLES) else "attente"


def ci_steps(pr):
    """[{nom, etat}] : chaque contrôle, dans l'ordre où la CI les passe (en attente s'il n'est pas encore né)."""
    seen = {name: s for s, name, _ in latest_checks(pr)}
    said = lambda s: "ok" if s in ("SUCCESS", "SKIPPED", "NEUTRAL") else "en_cours" if s == "IN_PROGRESS" else "attente" if s in CI_RUNNING else "echec"  # noqa: E731
    return [{"nom": name, "etat": said(seen[name]) if name in seen else "attente"} for name in dict.fromkeys([*reglages.CI_CONTROLES, *seen])]


def risk_of(pr, files=()):
    """Le niveau de risque d'une PR. Si la CI du projet le pose en étiquette « risque:<niveau> » (`reglages.RISQUE_ETIQUETE`) :
    ce niveau ; None s'il manque, s'il est inconnu ou s'il y en a plusieurs ; et une PR qui touche à la CI (ou dont on ignore
    les fichiers) est de risque élevé : c'est son propre code qui calcule l'étiquette. Sinon le projet n'en pose pas : toute PR
    vaut `reglages.RISQUE_DEFAUT`, et rien n'attend une étiquette."""
    if not reglages.RISQUE_ETIQUETE:
        return reglages.RISQUE_DEFAUT
    found = {l["name"].split(":", 1)[1] for l in pr.get("labels") or [] if l["name"].startswith("risque:")}
    if len(found) != 1 or not found <= set(reglages.RISQUES):
        return None
    return "eleve" if files is None or any(f.startswith(".github/") for f in files) else found.pop()


def a_un_site():
    """Le projet a-t-il un site qui se regarde dans un aperçu (`[pr] site`) ? Sans lui, rien n'exige jamais l'aperçu."""
    return reglages.SITE is not None


def a_un_apercu():
    """Le projet sait-il servir un commit à l'essai (un de ses modules déclare la capacité « apercu », socle/modules.py) ? Sans
    lui personne ne peut ouvrir d'aperçu : ce qui se voit reste une information, jamais une condition de la fusion."""
    return bool(reglages.APP_MAIN) and "apercu" in modules.capacites()  # la page ne montre « Voir » qu'à ces deux conditions


def du_site(chemin):
    """Un fichier du site (`reglages.SITE`), hors tests et documentation (`reglages.SANS_RENDU`). Un `sans_rendu` réglé vide
    n'écarte rien : une expression vide se trouverait dans tous les chemins, et plus rien ne serait du site."""
    sans = reglages.SANS_RENDU
    return bool(a_un_site() and reglages.SITE.match(chemin) and not (sans.pattern and sans.search(chemin)))


def installe(files):
    """Cette PR change-t-elle l'installation de l'outil que décrit le dépôt du projet (`reglages.OUTIL_INSTALLE`) ? Jamais si
    elle n'est pas suivie."""
    return reglages.OUTIL_INSTALLE is not None and any(map(reglages.OUTIL_INSTALLE.match, files or []))


def merge_requirements(risk, files, vu=None):
    """Ce que le propriétaire atteste en fusionnant : {rendu, accord, hors}, ce qui l'explique {site, invisible, ecartee}, et
    `installe` : la fusion change l'installation de l'outil, la page propose de la mettre aussi en service.

    `rendu`, l'aperçu ouvert et regardé : dès que le code du site change, sauf s'il est déclaré que rien ne se voit (`vu` :
    pr/rendu.py ; absent, on suppose que ça se voit, si le projet a un site), et seulement si le projet sait servir un aperçu
    (`a_un_apercu`) : sans lui, {site, invisible, ecartee} se disent encore, rien n'en est exigé. Regardé avant de valider la PR
    (`essaye`), il ne se redemande pas. `accord` : risque élevé
    toujours, risque moyen pour ce que l'aperçu ne montre pas (`reglages.HORS_APERCU` : les dossiers de tête qu'il ne lance
    pas, et leur nom)."""
    vu = vu or {"site": a_un_site(), "invisible": None, "ecartee": None}
    hors = sorted({reglages.HORS_APERCU[f.split("/")[0]] for f in files or [] if f.split("/")[0] in reglages.HORS_APERCU})
    return {"rendu": risk != "faible" and vu["site"] and not vu["invisible"] and not vu.get("essaye") and a_un_apercu(),
            "accord": risk == "eleve" or risk == "moyen" and (bool(hors) or files is None), "hors": hors, "installe": installe(files), **vu}  # fmt: skip


def fusionnable(pr, risque):
    """Cette PR peut-elle être fusionnée, au regard d'elle seule ? La page montre alors « Fusionner ». Sa relecture est facultative, et
    ses points n'empêchent pas : ils se confirment (`merge_refusal`)."""
    return bool(pr["state"] == "OPEN" and not pr["isDraft"] and pr.get("baseRefName") == "main" and pr.get("headRefOid") and risque
                and ci_state(pr) == "ok" and pr.get("mergeable") != "CONFLICTING")  # fmt: skip


def merge_refusal(pr, tete, regarde, accord, opened, files, vu=None, malgre=False):
    """Pourquoi cette PR ne se fusionne pas, ou None. `malgre` : le propriétaire fusionne avec des points bloquants encore ouverts ;
    il l'a vu et dit, et ils restent dans la liste des points ouverts (relecture/points.py)."""
    if pr["state"] != "OPEN" or pr["isDraft"]:
        return "PR fermée ou en brouillon"
    if pr.get("baseRefName") != "main":
        return "cette PR ne vise pas main"
    if not tete or pr["headRefOid"] != tete:
        return "la PR a changé depuis : relis sa carte"
    if ci_state(pr) != "ok":
        return "CI pas verte"
    review = points.review_of(pr)  # à la demande : seule une relecture de CETTE version demande cette confirmation
    if review and review["a_jour"] and review["bloquantes"] and malgre is not True:
        return "relecture avec des points bloquants : confirme que tu fusionnes quand même"
    risk = risk_of(pr, files)
    if not risk:
        return "niveau de risque inconnu"
    need = merge_requirements(risk, files, vu)
    if need["rendu"] and tete not in opened:
        return "ouvre d'abord l'aperçu"
    if need["rendu"] and regarde is not True:
        return "confirme que tu as vérifié le rendu"
    if need["accord"] and accord is not True:
        return "ton accord explicite est requis"
    return None


def ci_annoncee(pr):
    """L'état que le suivi annonce dans Discord et dans le bilan : None, en_cours, echec ou ok. PLUS LÂCHE que ci_state : il
    juge tous les passages d'un contrôle, pas le dernier seul, et n'attend pas les contrôles requis. Écart connu, gardé tel
    quel : « CI réussie » peut s'annoncer avant que les tests soient nés, et un passage annulé puis relancé compte comme un
    échec. Le remède, le jour venu : y lire ci_state."""
    checks = pr.get("statusCheckRollup") or []
    if not checks:
        return None
    etats = [(c.get("conclusion") or c.get("state") or c.get("status") or "").upper() for c in checks]
    if any(e in ("FAILURE", "ERROR", "TIMED_OUT", "STARTUP_FAILURE", "ACTION_REQUIRED", "CANCELLED") for e in etats):
        return "echec"
    if any(e in ("", "PENDING", "QUEUED", "IN_PROGRESS", "EXPECTED", "WAITING") for e in etats):
        return "en_cours"
    return "ok"


def echecs_annonces(pr):
    """Les contrôles que le suivi dit en échec (même règle que ci_annoncee ; autre écart connu : un contrôle en
    STARTUP_FAILURE ou ACTION_REQUIRED met la CI en échec sans être nommé ici)."""
    return [c.get("name") or c.get("context") or "?" for c in pr.get("statusCheckRollup") or []
            if (c.get("conclusion") or c.get("state") or "").upper() in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED")]  # fmt: skip


def ci_summary(pr):
    """ci_state, en mots de terminal."""
    return {"aucune": "pas de CI", "attente": "CI en attente", "echec": "CI ✗", "en_cours": "CI en cours", "ok": "CI ✓"}[ci_state(pr)]


def review_summary(pr):
    labels = {l["name"] for l in pr.get("labels") or []}
    if "relecture:bloquant" in labels:
        return "relecture : à corriger"
    if "relecture:ok" in labels:
        return "relecture ✓"
    return "relecture en attente" if not pr.get("isDraft") else ""
