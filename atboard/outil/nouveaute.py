"""La version de l'outil qui tourne ici : laquelle, si une plus récente existe, et si ce qu'elle a posé sur la machine va bien.

À ne pas confondre avec version.py, qui suit ce que le dépôt du PROJET dit de son installation. Ici, on compare le commit installé à
la branche `main` du dépôt de l'outil, sur GitHub, une fois par heure. Le commit est celui que l'installateur a noté à la racine
de la version (`source.json` : {depot, commit, dossier, t}) ; lancé depuis un clone, celui du clone. Rien ne se met à jour d'ici : la page le dit, et donne la commande."""

import base64
import os
import re
import shlex
import subprocess
import time

from atboard.socle import commun, depot, reglages

SOURCE = "source.json"  # écrit par installation/installer.py
GARDE, ESSAI_SUIVANT = 3600, 600  # s entre deux demandes à GitHub ; après un échec
TITRES = 6
DEPOT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[\w.-]+")
_vu = {"cle": None, "jusqua": 0.0, "dit": None}


def posee():
    """{depot, commit, dossier, t} de ce qui tourne ; vide si on ne le sait pas."""
    if reglages.INSTALLE:
        return commun.lire_json(f"{reglages.OUTIL}/{SOURCE}")
    commit = (depot.essayer("rev-parse", "HEAD", cwd=reglages.OUTIL) or "").strip()
    trouve = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", (depot.essayer("remote", "get-url", "origin", cwd=reglages.OUTIL) or "").strip())
    return {"commit": commit, "depot": trouve[1] if trouve else "", "dossier": reglages.OUTIL}


def _version(ou):
    """Le numéro que porte la dernière version, ou « »."""
    lu = depot.gh("api", f"repos/{ou}/contents/VERSION?ref=main")
    try:
        return base64.b64decode(lu["content"]).decode().strip()[:20]
    except (TypeError, KeyError, ValueError):
        return ""


def _demander(ou, commit):
    """{etat, nombre, titres, version} d'après GitHub ; None s'il ne répond pas."""
    lu = depot.gh("api", f"repos/{ou}/compare/{commit}...main", "--jq", "{status, ahead_by, sujets: [.commits[].commit.message | split(\"\\n\")[0]]}")
    if not isinstance(lu, dict) or not isinstance(lu.get("ahead_by"), int):
        return None
    if not lu["ahead_by"]:
        return {"etat": "a_jour", "nombre": 0, "titres": [], "version": ""}
    titres = [re.sub(r"\s*\(#\d+\)$", "", str(x)) for x in reversed(lu.get("sujets") or [])][:TITRES]
    return {"etat": "nouvelle", "nombre": lu["ahead_by"], "titres": titres, "version": _version(ou)}


def constater():
    """Ce que la page en dit : {etat: a_jour | nouvelle | inconnu, version, commit, date, nombre, titres, plus_recente, commande}."""
    ici = posee()
    ou, commit = reglages.OUTIL_DEPOT or str(ici.get("depot") or ""), str(ici.get("commit") or "")
    dit = {"etat": "inconnu", "version": reglages.VERSION, "commit": commit[:8], "date": ici.get("t"), "nombre": 0, "titres": [], "plus_recente": "", "commande": ""}
    if not DEPOT_RE.fullmatch(ou) or not reglages.SHA_RE.match(commit):
        return dit
    if _vu["cle"] != (ou, commit) or time.monotonic() > _vu["jusqua"]:
        trouve = _demander(ou, commit)
        _vu.update(cle=(ou, commit), dit=trouve, jusqua=time.monotonic() + (GARDE if trouve else ESSAI_SUIVANT))
    if not _vu["dit"]:
        return dit
    dit.update({k: _vu["dit"][k] for k in ("etat", "nombre", "titres")}, plus_recente=_vu["dit"]["version"])
    if dit["etat"] == "nouvelle" and not reglages.OUTIL_INSTALLE and reglages.CONFIG:  # sinon, c'est le dépôt du projet qui fixe la version
        dossier = ici.get("dossier") or ""
        dit["commande"] = f"{f'cd {shlex.quote(dossier)} && ' if dossier and os.path.isdir(dossier) else ''}git pull && ./install.sh --config {shlex.quote(os.path.abspath(reglages.CONFIG))}"
    return dit


# ── Ce qui tourne ─────────────────────────────────────────────────────────────────────────────

MINUTEURS = {"suivi-pr": "Suivi des PR", "jetons": "Relevé des jetons", "sync-main": "Synchro de main", "menage": "Ménage"}


def _unites():
    """[(ce que la page en dit, ses unités)] : pour un minuteur, lui et ce qu'il lance, qui peut avoir échoué."""
    yield "Page", (reglages.PAGE_UNITE,)
    yield "Relevé de la machine", (reglages.MACHINE_UNITE,)
    for nom, dit in MINUTEURS.items():
        yield dit, (f"{reglages.PREFIXE}-{nom}.timer", f"{reglages.PREFIXE}-{nom}.service")
    for compte, places in reglages.RC_CAPACITY.items():
        if places:
            yield f"Sessions de l'app Claude · {reglages.NOMS_COMPTES[compte]}", (reglages.RC_UNITE.format(compte),)


def services():
    """[{nom, etat: ok | arrete | echec | absent, depuis}] des services de cette installation ; vide si systemd ne répond pas."""
    voulues = list(_unites())
    try:
        dit = subprocess.run(["systemctl", "show", "--timestamp=unix", "--property=Id,LoadState,ActiveState,Result,ActiveEnterTimestamp", *(u for _, unites in voulues for u in unites)],
                             capture_output=True, text=True, timeout=20).stdout  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return []
    lues = {}
    for bloc in dit.split("\n\n"):
        champs = dict(ligne.partition("=")[::2] for ligne in bloc.splitlines())
        lues[champs.get("Id")] = champs
    out = []
    for nom, unites in voulues:
        siennes = [lues.get(u) or {} for u in unites]
        tete = siennes[0]
        # « Result » reste celui du dernier passage : un minuteur debout peut lancer un service qui échoue à chaque fois.
        rate = any(x.get("ActiveState") == "failed" or x.get("Result") not in (None, "", "success") for x in siennes)
        etat = "absent" if tete.get("LoadState") != "loaded" else "echec" if rate else "ok" if tete.get("ActiveState") == "active" else "arrete"
        depuis = str(tete.get("ActiveEnterTimestamp") or "").lstrip("@")
        out.append({"nom": nom, "etat": etat, "depuis": int(depuis) if depuis.isdigit() and etat == "ok" else None})
    return out
