"""La version de l'outil qui tourne ici : laquelle, si une plus récente est publiée, et si ce qu'elle a posé sur la machine va bien.

À ne pas confondre avec version.py, qui suit ce que le dépôt du PROJET dit de son installation. Ici, on compare le commit installé à la
dernière version PUBLIÉE : l'étiquette `vX.Y.Z` la plus haute du dépôt de l'outil, sur GitHub, demandée une fois par heure. Une branche
fusionnée n'est donc proposée à personne tant qu'aucune version ne la porte (versions/publication.py la publie). Le commit est celui que
l'installateur a noté à la racine de la version (`source.json` : {depot, commit, version, t}) ; lancé depuis un clone, celui du clone.
Rien ne se met à jour seul : la page le dit, et son bouton lance miseajour.py."""

import re
import subprocess
import time

from atboard.socle import commun, depot, reglages

SOURCE = "source.json"  # écrit par installation/installer.py
GARDE, ESSAI_SUIVANT, FRAIS = 3600, 600, 10  # s entre deux demandes à GitHub ; après un échec ; quand on regarde le volet
TITRES = 6
DEPOT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[\w.-]+")
ETIQUETTE = re.compile(r"v(\d{1,6})\.(\d{1,6})\.(\d{1,6})")
_vu = {"cle": None, "a": 0.0, "dit": None}


def posee():
    """{depot, commit, version, t} de ce qui tourne ; vide si on ne le sait pas."""
    if reglages.INSTALLE:
        return commun.lire_json(f"{reglages.OUTIL}/{SOURCE}")
    dit = lambda *args: (depot.essayer(*args, cwd=reglages.OUTIL) or "").strip()  # noqa: E731
    trouve = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", dit("remote", "get-url", "origin"))
    return {"commit": dit("rev-parse", "HEAD"), "depot": trouve[1] if trouve else "", "version": depot.numero(dit(*depot.DECRIRE))}


def chez():
    """« compte/depot » de l'outil, où ses versions se publient ; vide si on ne le sait pas."""
    ou = reglages.OUTIL_DEPOT or str(posee().get("depot") or "")
    return ou if DEPOT_RE.fullmatch(ou) else ""


# ── Ce que dit GitHub ─────────────────────────────────────────────────────────────────────────


def publiees(ou):
    """{numéro: commit} des versions publiées, la plus haute en tête ; None si GitHub ne répond pas."""
    lu = depot.gh("api", f"repos/{ou}/tags?per_page=100", "--jq", "[.[] | {nom: .name, commit: .commit.sha}]")
    if not isinstance(lu, list):
        return None
    trouvees = {tuple(map(int, m.groups())): x["commit"] for x in lu if (m := ETIQUETTE.fullmatch(str(x.get("nom")))) and reglages.SHA_RE.match(str(x.get("commit")))}
    return {".".join(map(str, rang)): trouvees[rang] for rang in sorted(trouvees, reverse=True)}


def comparer(ou, de, a):
    """{nombre, sujets, tete} de ce que `a` a de plus que `de`, le plus récent d'abord ; None si GitHub ne répond pas."""
    lu = depot.gh("api", f"repos/{ou}/compare/{de}...{a}", "--jq", "{nombre: .ahead_by, tete: .commits[-1].sha, sujets: [.commits[].commit.message | split(\"\\n\")[0]]}")
    if not isinstance(lu, dict) or not isinstance(lu.get("nombre"), int):
        return None
    return {"nombre": lu["nombre"], "sujets": [str(x) for x in reversed(lu.get("sujets") or [])], "tete": str(lu.get("tete") or "")}


def titres(sujets):
    """Les premiers, sans leur numéro de PR."""
    return [re.sub(r"\s*\(#\d+\)$", "", x) for x in sujets[:TITRES]]


def _demander(ou, commit):
    """{etat, nombre, titres, plus_recente} d'après GitHub ; None s'il ne répond pas."""
    trouvees = publiees(ou)
    if trouvees is None:
        return None
    derniere = next(iter(trouvees), "")
    rien = {"etat": "a_jour", "nombre": 0, "titres": [], "plus_recente": ""}
    if not derniere or trouvees[derniere] == commit:
        return rien
    lu = comparer(ou, commit, f"v{derniere}")
    if lu is None:
        return None
    # Rien de plus que nous : installée depuis main, elle est en avance sur la dernière publiée.
    return {"etat": "nouvelle", "nombre": lu["nombre"], "titres": titres(lu["sujets"]), "plus_recente": derniere} if lu["nombre"] else rien


def oublier():
    """Une version vient d'être publiée d'ici : la prochaine demande la voit."""
    _vu.update(cle=None)


def constater(frais=False):
    """Ce que la page en dit : {etat: a_jour | nouvelle | inconnu, version, commit, date, nombre, titres, plus_recente}. `frais` : quelqu'un
    regarde, la réponse d'il y a une heure ne suffit pas."""
    ici, ou = posee(), chez()
    commit = str(ici.get("commit") or "")
    dit = {"etat": "inconnu", "version": str(ici.get("version") or reglages.VERSION), "commit": commit[:8], "date": ici.get("t"), "nombre": 0, "titres": [], "plus_recente": ""}
    if not ou or not reglages.SHA_RE.match(commit):
        return dit
    garde = FRAIS if frais else GARDE if _vu["dit"] else ESSAI_SUIVANT
    if _vu["cle"] != (ou, commit) or time.monotonic() > _vu["a"] + garde:
        _vu.update(cle=(ou, commit), dit=_demander(ou, commit), a=time.monotonic())
    return {**dit, **(_vu["dit"] or {})}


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
