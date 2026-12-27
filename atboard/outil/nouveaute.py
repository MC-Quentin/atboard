"""La version de l'outil qui tourne ici : laquelle, si une plus récente est publiée, et si ce qu'elle a posé sur la machine va bien.

À ne pas confondre avec version.py, qui suit ce que le dépôt du PROJET dit de son installation. Ici, on compare le commit installé à la
dernière version PUBLIÉE : l'étiquette `vX.Y.Z` la plus haute du dépôt de l'outil, sur GitHub, demandée une fois par heure. Une branche
fusionnée n'est donc proposée à personne tant qu'aucune version ne la porte (versions/publication.py en publie, depuis le projet de l'outil
lui-même). Le commit est celui que l'installateur a noté à la racine de la version (`source.json` : {depot, commit, version, t}) ; lancé
depuis un clone, celui du clone.
La page le dit, et son bouton lance miseajour.py. Rien ne se met à jour seul, sauf `[outil] automatique` (versions/automatique.py)."""

import re
import subprocess
import time

from atboard.socle import commun, depot, reglages, systeme

SOURCE = "source.json"  # écrit par installation/installer.py
GARDE, ESSAI_SUIVANT, FRAIS = 3600, 600, 10  # s entre deux demandes à GitHub ; après un échec ; quand on regarde le volet
TITRES = 6
NOTES = 20000  # caractères, par version
DEPOT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[\w.-]+")
ETIQUETTE = re.compile(r"v(\d{1,6})\.(\d{1,6})\.(\d{1,6})")
_vu = {"cle": None, "a": 0.0, "dit": None}
_marque = {"ou": "", "etag": ""}  # la dernière réponse de `a_change`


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


def a_change():
    """Les étiquettes ont-elles changé depuis la dernière fois (oui, la première) ? Demandé sous condition : tant que rien n'a bougé, GitHub
    répond 304, sans contenu et sans le décompter du quota. `gh` en fait un échec, comme d'une panne : dans les deux cas, rien de neuf."""
    ou = chez()
    if not ou:
        return False
    connue = _marque["etag"] if _marque["ou"] == ou else ""
    try:
        lu = subprocess.run(["gh", "api", "--include", f"repos/{ou}/tags?per_page=100", *(["-H", f"If-None-Match: {connue}"] if connue else [])],
                            capture_output=True, text=True, timeout=40, stdin=subprocess.DEVNULL)  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return False
    etag = re.search(r"^etag:[ \t]*(\S+)", lu.stdout, re.I | re.M)
    if lu.returncode or not etag or etag[1] == connue:
        return False
    _marque.update(ou=ou, etag=etag[1])
    oublier()
    return True


def comparer(ou, de, a):
    """{nombre, sujets, tete} de ce que `a` a de plus que `de`, le plus récent d'abord ; None si GitHub ne répond pas."""
    lu = depot.gh("api", f"repos/{ou}/compare/{de}...{a}", "--jq", "{nombre: .ahead_by, tete: .commits[-1].sha, sujets: [.commits[].commit.message | split(\"\\n\")[0]]}")
    if not isinstance(lu, dict) or not isinstance(lu.get("nombre"), int):
        return None
    return {"nombre": lu["nombre"], "sujets": [str(x) for x in reversed(lu.get("sujets") or [])], "tete": str(lu.get("tete") or "")}


def franchies(ou, trouvees, commit):
    """Les versions de `trouvees` (« publiees ») que ce commit n'a pas encore, la plus haute en tête ; None si GitHub ne répond pas. Un
    commit pris entre deux versions se compare à chacune : aucune étiquette ne dit où il en est."""
    if commit in trouvees.values():
        return list(trouvees)[:list(trouvees.values()).index(commit)]
    out = []
    for numero in trouvees:
        lu = comparer(ou, commit, f"v{numero}")
        if lu is None:
            return None
        if not lu["nombre"]:  # il l'a déjà, et donc celles d'avant
            break
        out.append(numero)
    return out


def titres(sujets):
    """Les premiers, sans leur numéro de PR ; un commit de fusion ne dit rien de plus que ceux qu'il apporte."""
    return [re.sub(r"\s*\(#\d+\)$", "", x) for x in sujets if not x.startswith("Merge pull request #")][:TITRES]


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
    """Une version vient d'être publiée : la prochaine demande la voit."""
    _vu.update(cle=None)


def ici():
    """{version, commit, date} de ce qui tourne, tels que la page les montre."""
    source = posee()
    return {"version": str(source.get("version") or reglages.VERSION), "commit": str(source.get("commit") or "")[:8], "date": source.get("t")}


def constater(frais=False):
    """Ce que la page en dit : {etat: a_jour | nouvelle | inconnu, version, commit, date, nombre, titres, plus_recente}. `frais` : quelqu'un
    regarde, la réponse d'il y a une heure ne suffit pas."""
    ou, commit = chez(), str(posee().get("commit") or "")
    dit = {"etat": "inconnu", **ici(), "nombre": 0, "titres": [], "plus_recente": ""}
    if not ou or not reglages.SHA_RE.match(commit):
        return dit
    garde = FRAIS if frais else GARDE if _vu["dit"] else ESSAI_SUIVANT
    if _vu["cle"] != (ou, commit) or time.monotonic() > _vu["a"] + garde:
        _vu.update(cle=(ou, commit), dit=_demander(ou, commit), a=time.monotonic())
    return {**dit, **(_vu["dit"] or {})}


def _notes(ou):
    """{étiquette: {date, notes}} de ce qu'a écrit chaque publication ; None si GitHub ne répond pas."""
    lu = depot.gh("api", f"repos/{ou}/releases?per_page=100", "--jq", "[.[] | select(.draft | not) | {nom: .tag_name, date: (.published_at | fromdateiso8601), notes: .body}]")
    return {x.get("nom"): x for x in lu} if isinstance(lu, list) else None


def versions():
    """[{version, commit, date, notes, nombre, etat: en_service | nouvelle | ""}] de toutes les versions publiées, la plus récente en tête ;
    None si GitHub ne répond pas. `notes` : du Markdown, où chaque PR a son lien ; `nombre` : ce qu'elles énumèrent."""
    ou = chez()
    trouvees = publiees(ou) if ou else None
    notees = _notes(ou) if trouvees else {}
    if trouvees is None or notees is None:
        return None
    rang = lambda numero: tuple(map(int, numero.split(".")))  # noqa: E731
    commit = str(posee().get("commit") or "")
    pose = next((n for n in trouvees if trouvees[n] == commit), ici()["version"].partition("+")[0])  # « 0.2.0+3 » : la 0.2.0, et trois commits
    out = []
    for numero in trouvees:
        notee = notees.get(f"v{numero}") or {}  # une étiquette posée à la main n'a pas de notes
        notes = str(notee.get("notes") or "").replace("\r", "").strip()[:NOTES]
        notes = re.sub(r"\(#(\d+)\)$", rf"([#\1](https://github.com/{ou}/pull/\1))", notes, flags=re.M)
        etat = "en_service" if numero == pose else "nouvelle" if ETIQUETTE.fullmatch(f"v{pose}") and rang(numero) > rang(pose) else ""
        out.append({"version": numero, "commit": trouvees[numero], "date": notee.get("date"), "notes": notes, "nombre": len(re.findall(r"^[-*] ", notes, re.M)), "etat": etat})
    return out


# ── Ce qui tourne ─────────────────────────────────────────────────────────────────────────────

MINUTEURS = {"suivi-pr": "Suivi des PR", "jetons": "Relevé des jetons", "sync-main": f"Synchro de {reglages.BRANCHE}", "menage": "Ménage"}


def _unites():
    """[(ce que la page en dit, ses unités)] : pour un minuteur, lui et ce qu'il lance, qui peut avoir échoué."""
    yield "Page", (reglages.PAGE_UNITE,)
    yield "Relevé de la machine", (reglages.MACHINE_UNITE,)
    for nom, dit in MINUTEURS.items():
        yield dit, (f"{reglages.PREFIXE}-{nom}.timer", f"{reglages.PREFIXE}-{nom}.service")
    for compte in reglages.RC_CAPACITY:
        if systeme.serveur_voulu(compte):  # éteint exprès, il ne manque à personne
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
