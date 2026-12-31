"""La relecture d'une PR : la lire dans un worktree à elle, la commenter sur GitHub, garder ses remarques.

GitHub : par la commande `gh` du propriétaire, sur le dépôt des réglages (`[projet] github`)."""

import contextlib
import datetime as dt
import os
import subprocess
import tempfile
import time

from atboard.discord import annonces, niveaux
from atboard.discord.journal import noter
from atboard.relecture import consignes, relecteurs
from atboard.socle import commun, depot, reglages

MARQUE = "<!-- relecture-codex -->"  # ce qui fait reconnaître LE commentaire de la relecture, quel que soit le relecteur
# Les étiquettes qui résument la dernière relecture : {nom: (couleur, description)}, créées dans le dépôt au premier besoin.
ETIQUETTES = {"relecture:ok": ("0e8a16", "Relecture sans point bloquant"), "relecture:bloquant": ("b60205", "Relecture : des points bloquants")}


def commentaire(rel, sha, qui):
    ouvertes = [r for r in rel["remarques"] if r["statut"] != "résolu"]
    resolues = [r for r in rel["remarques"] if r["statut"] == "résolu"]
    compte = {g: sum(1 for r in ouvertes if r["gravite"] == g) for g in ("bloquant", "important", "mineur")}
    pastille = {"bloquant": "🔴", "important": "🟠", "mineur": "⚪"}
    lignes = [MARQUE, f"## Relecture {qui} — `{sha[:8]}`", rel["resume"], ""]
    if ouvertes:
        lignes.append(f"**Ouvertes** : {compte['bloquant']} bloquante(s), {compte['important']} importante(s), {compte['mineur']} mineure(s)")
        ordre = {"bloquant": 0, "important": 1, "mineur": 2}
        for r in sorted(ouvertes, key=lambda r: ordre[r["gravite"]]):
            lignes.append(f"- {pastille[r['gravite']]} **{r.get('titre') or r['id']}** ({r['gravite']}, {r['id']}) — `{r['ou']}` — {r['texte']}")
    else:
        lignes.append("**Aucune remarque ouverte.**")
    if resolues:
        lignes += ["", "**Résolues**"] + [f"- ✅ ~~{r.get('titre') or r['id']}~~ ({r['id']}) `{r['ou']}` — {r['texte']}" for r in resolues]
    lignes += ["", f"_Relue par {qui} (lecture seule) sur la machine, à la demande du propriétaire._"]
    return "\n".join(lignes), compte


def controler(texte):
    """Ce que l'outil publie passe d'abord par la commande du projet (`[pr] controle`), sur son entrée. Un refus, une panne, une
    commande absente : rien n'est publié, et on dit pourquoi, sans répéter le texte."""
    if not reglages.CONTROLE:
        return
    try:
        vu = subprocess.run(reglages.CONTROLE, input=texte, capture_output=True, text=True, timeout=60, cwd=reglages.MAIN)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"rien n'est publié : le contrôle du projet ne tourne pas ({type(exc).__name__})") from None
    if vu.returncode != 0:
        raise RuntimeError(f"rien n'est publié : le contrôle du projet refuse ce texte (code {vu.returncode})")


def poser_commentaire(n, corps):
    """Un seul commentaire par PR, mis à jour à chaque relecture."""
    controler(corps)
    depot_api = reglages.DEPOT_GITHUB or "{owner}/{repo}"  # sans réglage : `gh` y met le dépôt du dossier où il tourne
    ids = commun.sh("gh", "api", f"repos/{depot_api}/issues/{n}/comments", "--paginate", "--jq",
                    f'.[] | select(.body | startswith("{MARQUE}")) | .id', timeout=90)  # fmt: skip
    if ids:
        commun.sh("gh", "api", "-X", "PATCH", f"repos/{depot_api}/issues/comments/{ids.splitlines()[0]}", "-f", f"body={corps}")
    else:
        commun.sh("gh", "api", f"repos/{depot_api}/issues/{n}/comments", "-f", f"body={corps}")


def etiqueter(n, bloque):
    """L'étiquette qui résume la relecture (`atboard taches` et le bilan la lisent). Un dépôt qui ne les a pas encore refuse :
    on les crée, puis on repose. Un second refus ne compte pas : la relecture est commentée et gardée de toute façon."""
    pose, retire = ("relecture:bloquant", "relecture:ok") if bloque else ("relecture:ok", "relecture:bloquant")
    poser = ["gh", "pr", "edit", str(n), *depot.depot_gh(), "--add-label", pose, "--remove-label", retire]
    if commun.run(poser, check=False, quiet=True).returncode == 0:
        return
    for nom, (couleur, sens) in ETIQUETTES.items():
        commun.run(["gh", "label", "create", nom, *depot.depot_gh(), "--color", couleur, "--description", sens], check=False, quiet=True)
    commun.run(poser, check=False, quiet=True)


@contextlib.contextmanager
def au_calme(pr, relecteur):
    """(le dossier, la base) : la tête de cette PR dans un worktree à elle, le temps de la lire."""
    if relecteur not in relecteurs.disponibles():  # avant de préparer quoi que ce soit : la demande échoue en le disant
        raise RuntimeError(f"{reglages.RELECTEURS.get(relecteur, relecteur)} ne peut pas relire ici : pas installé sur cette machine, ou plus dans les réglages")
    n, sha = pr["number"], pr["headRefOid"]
    commun.sh("git", "fetch", "-q", "origin", reglages.BRANCHE, f"+refs/pull/{n}/head:refs/remotes/origin/pr/{n}", timeout=180)
    base = commun.sh("git", "merge-base", reglages.ORIGINE, sha)
    # Dans le dossier des réglages (`[chemins] relectures` ; hors de /tmp, souvent en mémoire). Ce dossier et ce nom font
    # reconnaître à la page les processus d'une relecture (machine/autres.py).
    dossier = tempfile.mkdtemp(prefix=f"{reglages.PREFIXE}-relecture-{n}-", dir=reglages.RELECTURE_TMP)
    os.rmdir(dossier)
    commun.sh("git", "worktree", "add", "-q", "--detach", dossier, sha)
    try:
        yield dossier, base
    finally:
        commun.sh("git", "worktree", "remove", "--force", dossier, check=False)


def interroger(pr, relecteur, dossier, prompt, depuis, **note):
    """Ce que répond ce relecteur, noté au journal des automatismes, échec compris. `depuis` : le commit d'où part le diff à lire."""
    debut = time.time()
    dite = lambda ok, **plus: noter("relecture_pr", ok=ok, pr=pr["number"], relecteur=relecteur, **plus, duree_s=round(time.time() - debut), essai=annonces.ESSAI)  # noqa: E731
    try:
        rel, jetons = relecteurs.lancer(relecteur, dossier, prompt, depuis)
    except Exception:
        dite(False)
        raise
    dite(True, **note, jetons=jetons)
    return rel


def relire(pr, relecteur):
    n, sha = pr["number"], pr["headRefOid"]
    path = f"{reglages.RELECTURE}/{n}.json"
    avant = commun.lire_json(path)
    with au_calme(pr, relecteur) as (dossier, base):
        precedentes = ""
        anciennes = avant.get("remarques") or []
        if anciennes:
            numeros = [int(r["id"][1:]) for r in anciennes if r["id"][1:].isdigit()] or [0]
            precedentes = consignes.PRECEDENTES.format(
                sha=avant.get("sha", "?")[:8], suivant=max(numeros) + 1, suivant2=max(numeros) + 2,
                liste="\n".join(f"- {r['id']} « {r.get('titre') or 'sans titre'} » [{r['gravite']}] {r['ou']} — {r['texte']} (statut : {r['statut']})" for r in anciennes),
            )  # fmt: skip
        else:
            precedentes = "Première relecture de cette PR : ids R1, R2…, statut « nouveau »."
        # Suite d'une relecture : seulement les changements depuis (5 à 10 fois moins de lecture).
        ancien = avant.get("sha") or ""
        suite = bool(ancien and ancien != sha and depot.est_ancetre(ancien, sha))
        portee = consignes.PORTEE_SUITE.format(avant=ancien[:12]) if suite else consignes.PORTEE_TOUT.format(base=base[:12])
        prompt = consignes.PROMPT.format(n=n, titre=pr["title"], sha=sha[:8], base=base[:12], portee=portee, projet=consignes.du_projet(sha, base), regles=consignes.regles(), branche=reglages.BRANCHE,
                                         corps=(pr.get("body") or "(vide)")[:3000], precedentes=precedentes)  # fmt: skip
        rel = interroger(pr, relecteur, dossier, prompt, ancien if suite else base, suite=suite)
    qui = reglages.RELECTEURS[relecteur]
    corps, compte = commentaire(rel, sha, qui)
    if annonces.ESSAI:
        print(corps)
        return
    poser_commentaire(n, corps)
    bloque = compte["bloquant"] > 0
    etiqueter(n, bloque)
    date = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    passage = {"relecteur": relecteur, "sha": sha, "date": date, **compte}
    commun.ecrire_json(path, {"sha": sha, "date": date, "relecteur": relecteur, "tours": int(avant.get("tours", 0)) + 1,
                              "resume": rel["resume"], "remarques": rel["remarques"],
                              "historique": [*(avant.get("historique") or []), passage][-20:]})  # fmt: skip
    try:
        os.unlink(f"{reglages.RELECTURE}/{n}.corriges.json")  # ce que l'agent avait déclaré corrigé vient d'être relu
    except OSError:
        pass
    if bloque:
        etat = f"{compte['bloquant']} bloquante(s), {compte['important']} importante(s) — à corriger"
    elif compte["important"] or compte["mineur"]:
        etat = f"rien de bloquant ({compte['important']} importante(s), {compte['mineur']} mineure(s))"
    else:
        etat = "rien à signaler"
    niveaux.signaler("relecture", f"🔎 PR #{n} « {pr['title']} » — relecture ({qui}{', suivi' if suite else ''}) : {etat}. {pr['url']}")
