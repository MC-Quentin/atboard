"""Ce qui tourne hors du verrou : compilations, aperçu, relectures, conteneurs, CI."""

import glob
import os
import re
import time

from atboard.apercu import ouverts
from atboard.machine import mesure, processus, rattachement, releve_github
from atboard.socle import cache, commun, reglages, systeme

# Le worktree d'une relecture, nommé par sa PR (relecture/passe.py).
RELECTURE_DOSSIER = re.compile(rf"^{re.escape(reglages.RELECTURE_TMP)}/{re.escape(reglages.PREFIXE)}-relecture-(\d+)-")


def hors_verrou(procs, fils, pris):
    """Compilations, installations, captures, et tout gros processus des sessions, lancés sans le verrou."""
    sessions = (f"/{reglages.SLICE}", "/user.slice")  # là où travaillent les agents, et qui ouvre une session à la main
    apercus = (f"/{reglages.APERCU_UNIT}", f"/{reglages.APERCU_PREP}.service")  # comptés à part, avec leur état (apercu)
    racines = {}
    for pid, p in procs.items():
        if pid in pris or any(u in p.cgroup for u in apercus) or ouverts.UNITE_RE.search(p.cgroup) or "/docker-" in p.cgroup:
            continue
        nom, args = processus.programme(p.argv)
        connu = processus.outil(nom, args)
        if connu and connu[0] == "serveur" and not p.cgroup.startswith(sessions):
            continue  # un serveur de développement que tient une unité de la machine : un service, pas un traitement
        if not connu and p.mo >= reglages.GROS and p.cgroup.startswith(sessions) and not processus.est_agent(p, nom, procs):
            connu = "autre", (nom or p.nom)[:40]
        if connu:
            racines[pid] = connu
    out = []
    for pid, (genre, nom) in racines.items():
        parent = procs[pid].ppid
        while parent in procs and parent not in racines:
            parent = procs[parent].ppid
        if parent in racines:  # npm → vite → esbuild : un seul traitement, le plus haut
            continue
        path, pids = rattachement.dossier(pid, procs, fils), processus.arbre(pid, fils)
        out.append(rattachement.ligne(genre, nom, procs[pid].debut, verrou=False, pids=pids, **rattachement.mesure(pids, procs), **rattachement.appartenance(path)))
    return out


def cgroup_mo(*unites):
    return round(sum(mesure.entier(commun.lire(f"{reglages.CGROUPS}/{reglages.SLICE}/{u}/memory.current")) or 0 for u in unites) / mesure.MO)


def apercu():
    """L'aperçu en préparation ou ouvert, et ce qu'il occupe : deux unités de la tranche des agents, qu'un module du projet
    lance (ou personne : rien ne s'affiche). S'il en sert plusieurs : une ligne chacun."""
    if ouverts.ecrits():
        return [_ligne(x, x["etat"] == "preparation", *ouverts.unites(x["sha"])) for x in ouverts.constater()["apercus"] if x["servi"] or x["etat"] == "preparation"]
    prepare, sert = systeme.peuple(f"{reglages.APERCU_PREP}.service"), systeme.peuple(reglages.APERCU_UNIT)
    if not prepare and not sert:
        return []
    return [_ligne(commun.lire_json(reglages.APERCU_STATE), prepare, f"{reglages.APERCU_PREP}.service", reglages.APERCU_UNIT)]


def _ligne(etat, prepare, *unites):
    a = rattachement.appartenance(branche=etat.get("branche"))
    a = {**a, "titre": a["titre"] or etat.get("libelle"), "pr": a["pr"] or etat.get("pr")}
    mo = cgroup_mo(*unites)
    if prepare:
        return rattachement.ligne("preparation", "Préparation d'aperçu", commun.epoch(etat.get("debut")), verrou=False, mo=mo, **a)
    return rattachement.ligne("apercu", "Aperçu ouvert", commun.epoch(etat.get("pret") or etat.get("debut")), etat="ouvert", mo=mo, **a)


def relecteurs(procs, fils, lu=rattachement.cwd):
    """{numéro de PR: ses processus} : une relecture tourne dans son worktree à elle, nommé par la PR."""
    out = {}
    for pid in procs:
        if m := RELECTURE_DOSSIER.match(lu(pid) or ""):
            out.setdefault(int(m[1]), set()).update(processus.arbre(pid, fils))
    return out


def relectures(procs, par_pr):
    """Les relectures de PR en cours, d'après leur fichier d'état (aussi longtemps que la page les montre), avec leur mémoire."""
    etats = {}
    for path in glob.glob(f"{reglages.RELECTURE}/*.etat.json"):
        data, numero = commun.lire_json(path), mesure.entier(os.path.basename(path).split(".")[0])
        quand = commun.epoch(data.get("quand"))
        if data.get("etat") == "en_cours" and quand and time.time() - quand < reglages.RELECTURE_FIN:
            etats[numero] = quand, reglages.NOMS_COMPTES.get(data.get("relecteur") or "codex", "Codex")
    out = []
    for numero in {**etats, **par_pr}:
        pids = sorted(par_pr.get(numero, ()))
        quand, qui = etats.get(numero) or (min(procs[p].debut for p in pids), None)
        branche = next((b for b, pr in releve_github._github["prs"].items() if pr["numero"] == numero), None)
        a = rattachement.appartenance(branche=branche) if branche else {"tache": None, "branche": None, "titre": f"PR #{numero}"}
        out.append(rattachement.ligne("relecture", f"Relecture · {qui}" if qui else "Relecture", quand, pids=pids,
                                      **(rattachement.mesure(pids, procs) if pids else {}), **{**a, "pr": numero}))  # fmt: skip
    return out


_conteneurs = cache.Recents()  # {id: réglages} : un conteneur ne change ni d'image ni de politique


def conteneurs():
    """Les conteneurs passagers (un navigateur de capture…) ; ceux que Docker relance seul sont des services."""
    out = []
    for path in glob.glob(f"{reglages.CGROUPS}/*.slice/docker-*.scope"):  # une capture se range dans la tranche des agents
        ident = os.path.basename(path)[7:-6]
        c = _conteneurs.get(ident)
        if not c:
            conf, hote = commun.lire_json(f"{reglages.DOCKER}/{ident}/config.v2.json"), commun.lire_json(f"{reglages.DOCKER}/{ident}/hostconfig.json")
            if not conf or not hote:
                continue
            sources = [m.get("Source") for m in (conf.get("MountPoints") or {}).values()]
            c = _conteneurs[ident] = {
                "service": (hote.get("RestartPolicy") or {}).get("Name") not in ("", "no", None),
                "image": str((conf.get("Config") or {}).get("Image") or ""), "nom": str(conf.get("Name") or "").strip("/"),
                "debut": commun.epoch(re.sub(r"\.\d+", "", str((conf.get("State") or {}).get("StartedAt")))),
                "dossier": next((d for d in map(rattachement.dossier_de, sources) if d), None)}  # fmt: skip
        if c["service"]:
            continue
        navigateur = re.search(r"playwright|puppeteer|chrom|firefox|selenium|browser", f"{c['image']} {c['nom']}", re.I)
        genre, nom = ("captures", "Captures d'écran") if navigateur else ("autre", f"Conteneur {c['nom']}"[:40])
        mo = round((mesure.entier(commun.lire(f"{path}/memory.current")) or 0) / mesure.MO)
        out.append(rattachement.ligne(genre, nom, c["debut"], verrou=False, mo=mo, **rattachement.appartenance(c["dossier"])))
    return out


RESULTATS = {"success": "ok", "failure": "echec", "timed_out": "echec", "startup_failure": "echec", "cancelled": "coupe"}


def passes_ci(runs):
    """(en cours, en file, terminées) sur GitHub."""
    cours, file, finies = [], [], []
    for r in runs:
        debut, url = commun.epoch(r.get("startedAt")), str(r.get("url") or "")
        plus = {"url": url if url.startswith("https://github.com/") else None, **rattachement.appartenance(branche=r.get("headBranch"))}
        nom = str(r.get("workflowName") or "CI")[:40]
        if r.get("status") == "in_progress":
            cours.append(rattachement.ligne("ci", nom, debut, ou="github", **plus))
        elif r.get("status") != "completed":
            file.append(rattachement.ligne("ci", nom, debut, ou="github", etat="attend", **plus))
        elif r.get("conclusion") in RESULTATS and debut:
            fin = commun.epoch(r.get("updatedAt")) or debut
            finies.append({"genre": "ci", "nom": nom, "ou": "github", "debut": debut, "fin": fin, "duree_s": fin - debut,
                           "resultat": RESULTATS[r["conclusion"]], **plus})  # fmt: skip
    return cours, file, finies
