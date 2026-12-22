"""Ce qu'il faut à la machine pour que l'outil tourne, et ce qui diffère de ce avec quoi cette version a été essayée.

Rien n'est changé ici : des constats, chacun avec son niveau.

    OK          c'est là
    ATTENTION   l'installation continue, mais il faut le savoir : une version jamais essayée, un réglage ignoré
    BLOQUE      rien ne s'installe tant que ce n'est pas réglé

Aucun identifiant n'est lu : de `gh auth status`, seul le code de sortie compte, et ce qu'il écrit n'est ni lu ni gardé ;
de l'adresse d'`origin`, seul « compte/depot » est repris.
"""

import glob
import grp
import json
import os
import re
import shutil
import sys
import tomllib

from atboard.socle import comptes, connecteurs, reglages, systeme
from installation import exemple, forme, machine, rendre

OK, ATTENTION, BLOQUE = "✓", "⚠", "✗"
ICI = os.path.dirname(os.path.abspath(__file__))
COMPATIBILITE = os.path.join(ICI, "COMPATIBILITE")
VERSION = re.compile(r"\d+(?:\.\d+)+[a-z]?")
GITHUB = re.compile(r"github\.com[:/]+([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
# Ce que deux installations de la même machine ne peuvent pas partager : son nom dans reglages.py, et comment on le dit.
# La tranche des agents, le verrou des traitements lourds et les dossiers des comptes peuvent, eux, être communs ; et l'adresse, quand
# l'une se montre dans la page de l'autre (`[page] chez`).
A_SOI = {
    "PREFIXE": "le préfixe (`prefixe`)", "MAIN": "`[projet] depot`", "WT_ROOT": "`[projet] worktrees`", "HOTE": "`[projet] domaine`",
    "ATBOARD": "`[outils] commande`", "INSTALLATION": "`[chemins] installation`", "LIBEXEC": "`[chemins] libexec`", "STATE": "`[chemins] etat`",
    "STATE_DISCORD": "`[chemins] etat_discord`", "SOCK_DIR": "`[chemins] sessions`", "RC_DIR": "`[chemins] rc`",
    "APERCU_STATE": "`[chemins] apercu`", "APERCU_ACTIF": "`[chemins] apercu_actif`",
}  # fmt: skip


def essayees():
    """{programme: version} de ce avec quoi cette version de l'outil a été essayée (le fichier COMPATIBILITE)."""
    with open(COMPATIBILITE, encoding="utf-8") as f:
        lignes = [ligne.split("#", 1)[0] for ligne in f]
    return {nom.strip(): version.strip() for nom, egal, version in (ligne.partition("=") for ligne in lignes) if egal and version.strip()}


def version_dans(texte):
    """Le numéro de version que dit un programme : « tmux 3.3a » → « 3.3a » ; None s'il n'en dit pas."""
    trouve = VERSION.search(texte or "")
    return trouve[0] if trouve else None


def convient(vue, essayee):
    """« 2.39 » vaut pour 2.39 et pour 2.39.5 ; pas pour 2.4, ni pour 2.390."""
    return vue == essayee or vue.startswith(essayee + ".")


def groupe_existe(nom):
    try:
        grp.getgrnam(nom)
    except KeyError:
        return False
    return True


def est_un_depot(m):
    """`[projet] depot` est-il un dépôt git ?"""
    return m.sonder(["git", "-C", m.ici(reglages.MAIN), "rev-parse", "--git-dir"], delai=20)[0] == 0


def detourne(m):
    """Le dossier où git travaille quand on le lance dans `[projet] depot`, si ce n'est pas celui-là ; None sinon."""
    code, sortie, _ = m.sonder(["git", "-C", m.ici(reglages.MAIN), "rev-parse", "--show-toplevel"], delai=20)
    vu = sortie.strip()
    return None if code == 0 and os.path.realpath(vu) == os.path.realpath(m.ici(reglages.MAIN)) else vu or "un dossier qui n'existe plus"


def depot_github(m):
    """« compte/depot », lu dans l'adresse d'`origin` du dépôt du projet ; None si elle ne mène pas à GitHub. Rien d'autre
    de cette adresse n'est repris ni dit : elle peut porter un jeton."""
    code, sortie, _ = m.sonder(["git", "-C", m.ici(reglages.MAIN), "remote", "get-url", "origin"], delai=20)
    trouve = GITHUB.search(sortie.strip()) if code == 0 else None
    return f"{trouve[1]}/{trouve[2]}" if trouve else None


def _environnement():
    return {**os.environ, "HOME": reglages.DOMICILE}


def _programme(m, nom, cmd, essayee, absent):
    """Le constat d'un programme : là ou pas, et sa version comparée à celle qui a été essayée."""
    if not (shutil.which(cmd[0]) if os.sep not in cmd[0] else os.access(cmd[0], os.X_OK)):
        return absent
    code, sortie, erreur = m.sonder(cmd, env=_environnement(), delai=30)
    vue = version_dans(sortie or erreur) if code == 0 else None
    if not vue:
        return ATTENTION, f"{nom} : sa version ne se lit pas (`{' '.join(cmd)}`) ; cette version de l'outil a été essayée avec {essayee}"
    if not convient(vue, essayee):
        return ATTENTION, f"{nom} {vue} : cette version de l'outil a été essayée avec {essayee} — ce qu'elle lit de lui peut avoir changé"
    return OK, f"{nom} {vue}"


def _programmes(m):
    essaye = essayees()
    yield OK, f"Python {sys.version.split()[0]} ({rendre.PYTHON})"
    yield (OK, "systemd") if shutil.which("systemctl") else (BLOQUE, "systemd est absent (`systemctl`) : l'outil vit dans ses unités")
    yield _programme(m, "git", ["git", "--version"], essaye["git"], (BLOQUE, "git est absent"))
    yield _programme(m, "tmux", ["tmux", "-V"], essaye["tmux"], (BLOQUE, "tmux est absent : Claude Code y tourne, caché"))
    gh = _programme(m, "gh", ["gh", "--version"], essaye["gh"], (BLOQUE, "gh (GitHub CLI) est absent : les PR se lisent par lui"))
    yield gh
    if gh[0] != BLOQUE and m.sonder(["gh", "auth", "status"], env=_environnement(), delai=30, muet=True)[0] != 0:
        yield BLOQUE, "gh n'est pas connecté à GitHub : `gh auth login`, par toi (l'installation ne lit ni ne pose aucun identifiant)"
    yield _programme(m, "Claude Code", [reglages.CLAUDE, "--version"], essaye["claude"],
                     (BLOQUE, f"Claude Code est introuvable ({reglages.CLAUDE}) : installe-le, ou dis où il est (`[outils] claude`)"))  # fmt: skip
    if reglages.CODEX_ACTIF:
        codex = systeme.codex()
        yield _programme(m, "Codex", [codex or "codex", "--version"], essaye["codex"],
                         (OK, "Codex n'est pas installé : il ne relira rien et son quota ne se montrera pas (facultatif)"))  # fmt: skip
        if codex and not reglages.CODEX and os.path.dirname(codex) not in rendre.CHEMIN_SYSTEME:
            yield ATTENTION, f"Codex est à {codex}, hors du PATH des unités : écris `codex = \"{codex}\"` dans [outils], elles le lanceront avec ce qui l'accompagne"


def _autres_agents(m):
    """Les programmes des comptes Mistral et Gemini, si l'installation en a : facultatifs, ils ne bloquent rien."""
    for voulu in (connecteurs.MISTRAL, connecteurs.GEMINI):
        connu = connecteurs.CONNECTEURS[voulu]
        if comptes.de(voulu):
            trouve = systeme.programme(voulu)
            yield (OK, f"{connu.agent} ({trouve})") if trouve else (ATTENTION, f"{connu.agent} n'est pas installé : les comptes {connu.nom} attendent (`{connu.programme}`, {connu.installer})")


def _nginx(m):
    if not shutil.which("nginx"):
        yield BLOQUE, "nginx est absent (`--nginx`)"
        return
    _, sortie, erreur = m.sonder(["nginx", "-V"], delai=20)
    yield OK, f"nginx {version_dans(sortie + erreur) or '(version illisible)'}"
    try:
        valeurs, bancale = rendre.valeurs_du_nginx(), forme.fautes(rendre.nginx())
    except rendre.Erreur as exc:
        yield BLOQUE, str(exc)
        return
    if bancale:  # le gabarit et ces réglages donnent quelque chose d'inattendu : `nginx -t` tranchera, avant tout le reste
        yield ATTENTION, f"la configuration de nginx rendue a une forme inattendue ({' ; '.join(bancale[:3])})"
    else:
        yield OK, "la configuration de nginx se rend, et sa forme se tient (`nginx -t` la vérifie avant de la poser)"
    if reglages.APP_MAIN and reglages.ACCES_MODE == "proprietaire" and "http_auth_request_module" not in sortie + erreur:
        yield BLOQUE, "ce nginx n'a pas le module « auth_request », qui garde l'app du projet par la session de la page : installe un nginx qui l'a"
    for quoi, chemin in (("le certificat", valeurs["CERTIFICAT"]), ("la clé du certificat", valeurs["CLE"])):
        if not m.existe(chemin):
            yield BLOQUE, f"{quoi} de {valeurs['HOTE']} manque ({chemin}) : obtiens-le, ou dis où il est (`[page] certificat`, `cle`)"


def _reglages(m):
    """Le fichier de réglages : où il est, à qui il est, et ce qu'il contient que l'outil ne lira pas."""
    chemin = os.path.abspath(reglages.CONFIG)
    if os.path.dirname(chemin) != m.ici(reglages.DOSSIER_CONFIG):
        # Les unités le lisent où qu'il soit ; la commande `atboard`, tapée dans un terminal, ne le cherche que là.
        yield (ATTENTION if m.a_blanc else BLOQUE), f"{chemin} n'est pas dans {reglages.DOSSIER_CONFIG}/ : c'est là que la commande `atboard` cherche les réglages"
    etat = os.stat(chemin)
    if etat.st_uid != 0 or etat.st_mode & 0o022:
        yield ATTENTION, f"{chemin} peut être modifié par un autre que root : ce fichier dit quel code l'outil exécute (`[modules]`, `[worktree] preparer`)"
    with open(chemin, "rb") as f:
        contenu = tomllib.load(f)
    if "prefixe" in contenu and contenu["prefixe"] != reglages.PREFIXE:
        yield BLOQUE, f"le préfixe « {contenu['prefixe']} » n'en est pas un : une minuscule, puis des minuscules, des chiffres ou des tirets (31 au plus)"
    for nom, pourquoi in exemple.ecarts(contenu):
        yield ATTENTION, f"réglage {nom} : {pourquoi}"
    ecrits = contenu.get("comptes") if isinstance(contenu.get("comptes"), dict) else {}
    for nom in ecrits:
        if nom not in reglages.COMPTES:
            yield ATTENTION, f"le compte « {nom} » est ignoré : son nom est une minuscule suivie de minuscules ou de chiffres (ni « codex » ni « github »), et son `connecteur` l'un de {', '.join(connecteurs.CONNECTEURS)}"
    if not ecrits:
        yield ATTENTION, f"aucun compte dans les réglages (`[comptes.<nom>]`) : un seul, « {reglages.COMPTE_DEFAUT} », avec le dossier que Claude Code prend de lui-même"
    if not reglages.DOMAINE:
        yield ATTENTION, "`[projet] domaine` manque : la page n'a pas d'adresse (elle est toujours à https://dev.<domaine>)"
    if reglages.ACCES_MODE == "delegue" and not reglages.ACCES_ROUTES:
        yield ATTENTION, "accès « delegue » sans adresse où demander (`[acces] routes`) : personne n'entrera"


def ressources(config):
    """Ce qu'une installation a à elle, d'après son fichier de réglages : {nom: valeur} ; None s'il ne se lit pas."""
    lire = "import json; from atboard.socle import reglages as r; print(json.dumps({n: getattr(r, n) for n in %r}))" % ([*sorted(A_SOI), "CHEZ"],)
    code, sortie, _ = machine.lancer([rendre.PYTHON, "-B", "-c", lire], env={**os.environ, "ATBOARD_CONFIG": config}, cwd=os.path.dirname(ICI), delai=30)
    try:
        return json.loads(sortie) if code == 0 else None
    except ValueError:
        return None


def _connait_les_autres(m, installation):
    """La version en service de cette autre installation sait-elle vivre à côté d'une seconde ? Avant socle/voisins.py, sa commande
    ne trouvait plus ses réglages dès qu'il y en avait deux dans /etc/atboard, et sa page ne savait pas relayer."""
    courant = f"{installation}/courant/atboard"
    return not m.existe(courant) or m.existe(f"{courant}/socle/voisins.py")


def _porte(m, avec_nginx):
    """`[page] chez` : l'installation qui a la page doit être là, et nginx est à elle."""
    if not reglages.CHEZ:
        return
    if os.path.dirname(reglages.CHEZ) != reglages.DOSSIER_CONFIG:
        yield BLOQUE, f"`[page] chez` : {reglages.CHEZ} n'est pas dans {reglages.DOSSIER_CONFIG}/, sa page ne trouverait pas ce projet"
    elif not m.existe(reglages.CHEZ):
        yield BLOQUE, f"`[page] chez` : {reglages.CHEZ} n'existe pas — installe d'abord le projet qui a la page"
    if avec_nginx:
        yield BLOQUE, "`--nginx` : cette installation n'a pas d'adresse à elle (`[page] chez`), celle de sa page est servie par l'autre"


def _voisines(m):
    """Les autres installations de la machine : rien de ce qui est à l'une ne peut être à l'autre."""
    ici, a_nous = os.path.abspath(reglages.CONFIG), {nom: getattr(reglages, nom) for nom in A_SOI}
    for autre in sorted(glob.glob(f"{m.ici(reglages.DOSSIER_CONFIG)}/*.toml")):
        if os.path.abspath(autre) == ici:
            continue
        a_elle = ressources(autre)
        if a_elle is None:
            yield ATTENTION, f"{autre} ne se lit pas : cette autre installation n'a pas été comparée à celle-ci"
            continue
        meme_page = (a_elle["CHEZ"] or autre.removeprefix(m.racine)) == (reglages.CHEZ or ici)
        if not _connait_les_autres(m, a_elle["INSTALLATION"]):
            # Elle ne sera gênée que quand nos réglages seront à côté des siens : à blanc, ils sont souvent encore ailleurs.
            a_cote = os.path.dirname(ici) == m.ici(reglages.DOSSIER_CONFIG)
            yield BLOQUE if a_cote else ATTENTION, f"la version en service de {autre} ne sait pas vivre à côté d'une autre installation : mets-la à jour d'abord"
        for nom, quoi in A_SOI.items():
            if a_elle.get(nom) == a_nous[nom] and not (nom == "HOTE" and meme_page):
                yield BLOQUE, f"{quoi} vaut « {a_nous[nom]} » ici et dans {autre} : deux installations ne partagent rien (à chacune son préfixe)"


def verifier(m, avec_nginx=False):
    """Les constats, dans l'ordre où on les dit : [(niveau, texte)]."""
    vus = [*_programmes(m), *_autres_agents(m), *_reglages(m)]
    if not groupe_existe(reglages.SOCKET_GROUP):
        vus.append((BLOQUE, f"le groupe « {reglages.SOCKET_GROUP} » n'existe pas : c'est à lui que les sockets de la page s'ouvrent (celui de nginx ; `[machine] groupe_socket`)"))
    if not est_un_depot(m):
        vus.append((BLOQUE, f"`[projet] depot` : {reglages.MAIN} n'est pas un dépôt git — clone le projet d'abord"))
    elif ailleurs := detourne(m):
        vus.append((BLOQUE, f"`[projet] depot` : dans {reglages.MAIN}, git travaille en fait dans {ailleurs} — regarde `git config --local core.worktree`"))
    try:
        rendre.unites()
    except rendre.Erreur as exc:
        vus.append((BLOQUE, str(exc)))
    if avec_nginx and not reglages.CHEZ:
        vus += _nginx(m)
    return [*vus, *_porte(m, avec_nginx), *_voisines(m)]
