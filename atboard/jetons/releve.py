"""Le relevé : ce que chaque tâche et chaque compte ont consommé, tenu à jour en ne lisant que ce qui s'ajoute aux journaux.

Les journaux pèsent plus de 1 Go sur 7 jours, et Claude Code les efface au bout de 30 : un minuteur (`<préfixe>-jetons.timer`,
toutes les 2 min) les lit, dans la tranche des agents, et garde les totaux sur disque. Les services ne lisent que le résumé
(`lire`), quelques Ko.

Les comptes sont ceux de l'installation. Seuls leurs journaux de conversation sont lus : jamais un identifiant de compte.

Chaque compte garde aussi ses jours (`jours`), bien après que ses journaux sont effacés : ce que ses tâches ont pris, ce qu'ont pris
les relectures et le point quotidien, et ce qui s'est fait hors de l'outil avec le même compte sur cette machine.

Une tâche garde ses chiffres pour toujours, sa PR fusionnée et son worktree retiré compris : la page dit ce qu'une PR terminée a
coûté. Le résumé les tient conversation par conversation, à leurs dates : un nom qui ressert (« retouches ») ne mélange pas deux
tâches (`de_tache`, `de_pr`).

Un message compte une fois, quel que soit le nombre de ses lignes et des journaux où il est (un sous-agent recopie parfois
ceux de la conversation dont il part)."""

import os
import statistics
import subprocess
import time

from atboard.jetons import journaux, prix
from atboard.socle import commun, comptes, connecteurs, depot, reglages

VERSION = 2  # change avec la forme du relevé : un relevé d'une autre version se refait en entier
TRANCHE = 300  # la consommation d'un compte se range par 5 min : une fenêtre glissante se trompe d'autant, au plus
FENETRES = {"jour": 86400, "semaine": 7 * 86400}
JOURS = 8  # hors d'une tâche, un journal plus vieux ne compte dans aucune fenêtre
JOURS_GARDES, JOURS_DITS = 400, 90  # l'histoire d'un compte : ce qui en est gardé, ce qu'en dit le résumé
SOUS_AGENTS = "/subagents/"  # leurs journaux sont dans ce dossier, à côté de celui de leur conversation
TACHES, AUTOMATES, AILLEURS = PARTS = ("taches", "relectures", "autres")


def _etat():
    return f"{reglages.JETONS}/journaux.json"


def _resume():
    return f"{reglages.JETONS}/resume.json"


def _neuve(j, tache):
    return {"compte": j.compte, "tache": tache, "conversation": j.conversation, "lu": 0, "debut": None, "fin": None, "tarifs": {}, "tranches": {}, "ids": [], "suivi": {}}


def _appel(j, ligne, suivi):
    return journaux.appel_codex(ligne, suivi) if comptes.connecteur(j.compte) == connecteurs.CHATGPT else journaux.appel_claude(ligne)


def _jour(quand):
    return time.strftime("%Y-%m-%d", time.localtime(quand))


def _au_jour(jours, compte, tache, appel, quand):
    part = jours.setdefault(compte, {}).setdefault(_jour(quand), {}).setdefault(TACHES if tache else AILLEURS, {})
    prix.ajouter(part, appel.tarif, appel.nombres)


def _semer(fiches, now):
    """Les jours d'avant qu'on les garde : tout ce que disent les journaux encore là, une fois. De ce que `_suivre` va lire ensuite, il
    ne compte que les appels d'après sa borne : ceux d'avant se comptent ici, ou une vieille conversation reprise perdrait ses débuts."""
    jours, vus, vieux = {}, set(), now - JOURS * 86400
    for j in sorted((*journaux.conversations(), *journaux.sessions_codex()), key=lambda x: x.mtime):
        fiche, lu, suivi = fiches.get(j.chemin), 0, {}
        reecrit = bool(fiche) and j.taille < fiche["lu"]  # `_suivre` le relira du début
        fin = fiche["lu"] if fiche and not reecrit else 0
        borne = max(vieux, (fiche["fin"] if reecrit else fiche.get("deja")) or 0) if fiche else vieux
        tache = fiche["tache"] if fiche else journaux.tache_de(j.dossier or journaux.dossier_codex(j.chemin))
        try:
            for ligne in journaux.lignes(j.chemin):
                lu += len(ligne)
                appel = _appel(j, ligne, suivi)
                if not appel or appel.ident and appel.ident in vus:
                    continue
                quand = appel.quand or j.mtime
                if lu <= fin or quand <= borne:
                    vus.add(appel.ident)
                    _au_jour(jours, j.compte, tache, appel, quand)
        except OSError as exc:
            commun.dire(f"jetons : {type(exc).__name__}")
    return jours


def _lire_suite(j, fiche, vus, jours, vieux):
    """Compte ce qui s'est ajouté au journal depuis la dernière fois. Une ligne en cours d'écriture attend la suivante."""
    with open(j.chemin, "rb") as f:
        f.seek(fiche["lu"])
        for ligne in f:
            if not ligne.endswith(b"\n"):
                break
            fiche["lu"] += len(ligne)
            appel = _appel(j, ligne, fiche["suivi"])
            if not appel:
                continue
            if appel.ident:
                court = appel.ident[-12:]
                if court in vus:
                    continue
                vus.add(court)
                fiche["ids"].append(court)
            quand = appel.quand or j.mtime
            fiche["debut"], fiche["fin"] = min(fiche["debut"] or quand, quand), max(fiche["fin"] or quand, quand)
            prix.ajouter(fiche["tarifs"], appel.tarif, appel.nombres)
            prix.ajouter(fiche["tranches"].setdefault(str(int(quand // TRANCHE)), {}), appel.tarif, appel.nombres)
            # Un journal oublié puis rouvert, ou réécrit, se relit du début : ses jours d'avant sont déjà comptés.
            if quand > max(vieux, fiche.get("deja") or 0):
                _au_jour(jours, j.compte, fiche["tache"], appel, quand)


def _suivre(fiches, jours, now):
    """Met les fiches à jour ; dit si quelque chose a changé."""
    vieux, a_lire, presents, change = now - JOURS * 86400, [], set(), False
    for j in (*journaux.conversations(), *journaux.sessions_codex()):
        fiche = fiches.get(j.chemin)
        if j.dossier:
            tache = journaux.tache_de(j.dossier)
        else:  # Codex : dans le journal même, lu une seule fois
            tache = fiche["tache"] if fiche else journaux.tache_de(journaux.dossier_codex(j.chemin)) if j.mtime >= vieux else None
        if not tache and j.mtime < vieux:
            continue
        presents.add(j.chemin)
        if not fiche or j.taille < fiche["lu"]:  # inconnu, ou réécrit plus court
            fiche = fiches[j.chemin] = {**_neuve(j, tache), **({"deja": fiche["fin"]} if fiche else {})}
        elif fiche["compte"] != j.compte:  # le compte a changé de nom dans les réglages : ce journal est toujours le sien
            _renommer(jours, fiche["compte"], j.compte)
            fiche["compte"], change = j.compte, True
        if j.taille > fiche["lu"]:
            a_lire.append((j, fiche))
    for chemin in [c for c in fiches if c not in presents]:
        if not fiches[chemin]["tache"]:
            del fiches[chemin]
            change = True
        elif fiches[chemin]["ids"]:  # Claude Code vient d'effacer ce journal : il ne reste que ses totaux
            fiches[chemin].update(ids=[], tranches={})
            change = True
    vus = {i for f in fiches.values() for i in f["ids"]}
    for j, fiche in sorted(a_lire, key=lambda x: x[0].mtime):
        try:
            _lire_suite(j, fiche, vus, jours, vieux)
            change = True
        except OSError as exc:
            commun.dire(f"jetons : {type(exc).__name__}")
    borne = int(vieux // TRANCHE)
    for fiche in fiches.values():
        for k in [k for k in fiche["tranches"] if int(k) < borne]:
            del fiche["tranches"][k]
    ancien = _jour(now - JOURS_GARDES * 86400)
    for siens in jours.values():
        for jour in [x for x in siens if x < ancien]:
            del siens[jour]
    return change


def _renommer(jours, avant, apres):
    """Les jours d'un compte suivent son nouveau nom."""
    for jour, parts in jours.pop(avant, {}).items():
        for part, tarifs in parts.items():
            for t, n in tarifs.items():
                prix.ajouter(jours.setdefault(apres, {}).setdefault(jour, {}).setdefault(part, {}), t, n)


def _histoire(jours, now):
    """{compte: {jour: {part: [jetons, coût]}}} des derniers jours ; un coût inconnu est None. Les automatismes ont leur propre
    journal, relu en entier à chaque fois."""
    premier, sommes = _jour(now - (JOURS_DITS - 1) * 86400), {c: {} for c in comptes.tous()}
    for compte, siens in jours.items():
        for jour, parts in siens.items():
            if compte in sommes and jour >= premier:
                sommes[compte][jour] = dict(parts)
    for _, compte, quand, appels in journaux.automatismes():
        if compte in sommes and _jour(quand) >= premier:
            for a in appels:
                prix.ajouter(sommes[compte].setdefault(_jour(quand), {}).setdefault(AUTOMATES, {}), a.tarif, a.nombres)
    dit = lambda tarifs: [(b := prix.bilan(tarifs))["traites"], b["cout"]]  # noqa: E731
    return {c: {jour: {p: dit(siens[jour][p]) for p in PARTS if p in siens[jour]} for jour in sorted(siens)} for c, siens in sommes.items()}


def _branches(connues):
    """{branche: [tâches]} des branches renommées (`git branch -m`) : leur PR ne porte plus le nom de la tâche, et le worktree qui
    les relie sera retiré."""
    out = {branche: list(noms) for branche, noms in connues.items()}
    try:
        for w in depot.worktrees():
            if w["branche"] and w["branche"] != f"tache/{w['nom']}" and w["nom"] not in out.get(w["branche"], []):
                out.setdefault(w["branche"], []).append(w["nom"])
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:  # on garde celles qu'on connaît
        commun.dire(f"jetons : {type(exc).__name__}")
    return out


def _comptes(fiches, now):
    """{compte: {jour, semaine}} : le total et chaque modèle, sur les dernières 24 h et les 7 derniers jours."""
    sommes = {c: {f: {} for f in FENETRES} for c in comptes.tous()}

    def compter(compte, fin, tarif, n):
        for fenetre, duree in FENETRES.items():
            if compte in sommes and fin > now - duree:  # un compte qui n'est plus de l'installation ne compte nulle part
                prix.ajouter(sommes[compte][fenetre], tarif, n)

    for f in fiches:
        for k, tarifs in f["tranches"].items():
            for t, n in tarifs.items():
                compter(f["compte"], (int(k) + 1) * TRANCHE, t, n)  # la tranche entamée compte : aucun appel de la fenêtre ne manque
    for _, compte, quand, appels in journaux.automatismes():
        for a in appels:
            compter(compte, quand, a.tarif, a.nombres)
    return {c: {f: {**prix.bilan(x), "modeles": prix.par_modele(x)} for f, x in s.items()} for c, s in sommes.items()}


def _conversations(fiches):
    """Une tâche, conversation par conversation (ses sous-agents compris) : ses dates, et ses compteurs par compte. Ce que ses sous-agents y
    ont pris est redit à part (`delegue`), s'il y en a."""
    out = {}
    for chemin, f in fiches:
        c = out.setdefault(f["conversation"], {"debut": f["debut"], "fin": f["fin"], "comptes": {}})
        c.update(debut=min(c["debut"], f["debut"]), fin=max(c["fin"], f["fin"]))
        for t, n in f["tarifs"].items():
            prix.ajouter(c["comptes"].setdefault(f["compte"], {}), t, n)
            if SOUS_AGENTS in chemin:
                prix.ajouter(c.setdefault("delegue", {}), t, n)
    return sorted(out.values(), key=lambda c: c["debut"])


def resumer(fiches, branches, jours, now):
    taches, autres = {}, {}
    for chemin, f in fiches.items():
        if f["tache"] and f["tarifs"]:
            taches.setdefault(f["tache"], []).append((chemin, f))
        elif comptes.connecteur(f["compte"]) != connecteurs.CHATGPT:
            for t, n in f["tarifs"].items():
                prix.ajouter(autres.setdefault(f["conversation"], {}), t, n)
    return {"v": VERSION, "releve": int(now), "taches": {t: _conversations(x) for t, x in taches.items()}, "branches": branches,
            "conversations": {c: prix.bilan(x) for c, x in autres.items()}, "comptes": _comptes(fiches.values(), now), "jours": _histoire(jours, now)}  # fmt: skip


def relever():
    """Lit ce qui s'est ajouté aux journaux et réécrit le résumé, qu'il rend. Le premier passage lit tout (quelques secondes pour un gros historique)."""
    os.makedirs(reglages.JETONS, mode=0o755, exist_ok=True)
    with commun.verrou(reglages.JETONS):
        now, etat = time.time(), commun.lire_json(_etat())
        etat = etat if etat.get("v") == VERSION else {}
        fiches = etat.get("fichiers")
        fiches = fiches if isinstance(fiches, dict) else {}  # vide n'est pas neuf : les jours restent quand le dernier journal part
        avant = etat.get("branches") or {}
        branches = _branches(avant)
        jours, semes = etat.get("jours"), False
        if not isinstance(jours, dict):  # la forme du relevé ne change pas pour eux : il perdrait les tâches dont les journaux sont partis
            jours, semes = _semer(fiches, now), True
        if _suivre(fiches, jours, now) or branches != avant or semes and jours:
            commun.ecrire_json(_etat(), {"v": VERSION, "fichiers": fiches, "branches": branches, "jours": jours}, indent=None)
        resume = resumer(fiches, branches, jours, now)
        commun.ecrire_json(_resume(), resume, indent=None)
    return resume


def lire():
    """Le dernier résumé : {releve, taches, branches, conversations (hors d'une tâche), comptes, jours} ; vide tant qu'aucun relevé n'est
    passé. Une tâche s'y lit par `de_tache` ou `de_pr`."""
    resume = commun.lire_json(_resume())
    return resume if resume.get("v") == VERSION else {}


def _somme(conversations_):
    """Ce que montre une tâche : le total de ces conversations, chaque modèle de chaque compte, et le coût de ses sous-agents si elle en a
    eu ; None s'il n'y a pas de conversation."""
    if not conversations_:
        return None
    total, comptes, delegue = {}, {}, {}
    for c in conversations_:
        for t, n in c.get("delegue", {}).items():
            prix.ajouter(delegue, t, n)
        for compte, tarifs in c["comptes"].items():
            for t, n in tarifs.items():
                prix.ajouter(total, t, n)
                prix.ajouter(comptes.setdefault(compte, {}), t, n)
    lignes = [{"compte": c, **x} for c in sorted(comptes) for x in prix.par_modele(comptes[c])]
    return {**prix.bilan(total), "debut": int(min(c["debut"] for c in conversations_)), "conversations": len(conversations_), "lignes": lignes,
            **({"cout_delegue": prix.bilan(delegue)["cout"]} if delegue else {})}  # fmt: skip


def de_tache(resume, nom):
    """Ce qu'a consommé cette tâche, dont le worktree existe. Une conversation finie avant sa création était à une autre, du même nom."""
    cree = commun.epoch(commun.lire_json(f"{reglages.REGISTRE}/{nom}.json").get("cree")) or 0
    return _somme([c for c in resume.get("taches", {}).get(nom) or [] if c["fin"] >= cree])


def recentes(resume, jours=30):
    """Ce qu'ont coûté les tâches des derniers jours : {jours, combien, mediane, max} ; None si aucune n'a de coût connu. C'est l'échelle qui
    aide à choisir un seuil (seuils/)."""
    depuis = (resume.get("releve") or 0) - jours * 86400
    couts = [b["cout"] for x in (resume.get("taches") or {}).values() if max(c["fin"] for c in x) >= depuis and (b := _somme(x))["cout"]]
    return {"jours": jours, "combien": len(couts), "mediane": statistics.median(couts), "max": max(couts)} if couts else None


def habitudes(resume, genres, assez=4):
    """{genre: {compte: {combien, cout, traites}}} : la médiane de ce qu'a pris une tâche finie, par genre (`genres` : {tâche: son genre}) et
    pour toutes (« »). Une tâche passée d'un compte à l'autre ne dit rien d'aucun des deux ; moins de `assez` tâches, rien ne se dit.
    `cout` : None dès qu'une part n'a pas de prix connu."""
    vues = {}
    for nom, genre in genres.items():
        b = _somme((resume.get("taches") or {}).get(nom))
        siens = {x["compte"] for x in b["lignes"]} if b else ()
        if len(siens) == 1:
            for g in {"", genre}:
                vues.setdefault(g, {}).setdefault(*siens, []).append(b)
    mediane = lambda siens, cle: statistics.median(b[cle] for b in siens)  # noqa: E731
    return {g: {c: {"combien": len(x), "cout": None if any(b["sans_prix"] or b["cout"] is None for b in x) else mediane(x, "cout"), "traites": mediane(x, "traites")}
                for c, x in par_compte.items() if len(x) >= assez} for g, par_compte in vues.items()}  # fmt: skip


def de_pr(resume, branche, close, avant=0):
    """Ce qu'a coûté une PR terminée : les conversations de sa tâche commencées avant sa clôture, et après celle de la PR
    précédente de la même branche (`avant`)."""
    noms = {branche.removeprefix("tache/"), *resume.get("branches", {}).get(branche, [])}
    return _somme([c for nom in noms for c in resume.get("taches", {}).get(nom) or [] if avant < c["debut"] <= close])


def _dit(b):
    """Les jetons, puis leur coût s'il se connaît ; « > » : une part seulement est comptée, l'autre n'a pas de prix ici."""
    m = f"{b['traites'] / 1e6:9.1f} M jetons"
    return f"{m}{'':15}" if b["cout"] is None else f"{m}   {'>' if b['sans_prix'] else ' '}{b['cout']:9.2f} $"


def cmd_jetons(argv):
    resume = relever()
    large = max(map(len, resume["comptes"]), default=0) + 1  # un compte porte le nom que lui donnent les réglages
    for compte, fenetres in resume["comptes"].items():
        for fenetre, b in fenetres.items():
            print(f"{compte:<{large}}{fenetre:<10}{_dit(b)}")
    for tache, b in sorted(((t, _somme(x)) for t, x in resume["taches"].items()), key=lambda x: (-(x[1]["cout"] or 0), -x[1]["traites"])):
        print(f"{_dit(b)}   {tache}")
    return 0
