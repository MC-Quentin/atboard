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

from atboard.socle import commun, comptes, connecteurs, reglages, systeme
from installation import exemple, forme, machine, rendre

OK, ATTENTION, BLOQUE = "✓", "⚠", "✗"
ICI = os.path.dirname(os.path.abspath(__file__))
COMPATIBILITE = os.path.join(ICI, "COMPATIBILITE")
ESSAYES = {connecteurs.CLAUDE: "claude", connecteurs.CHATGPT: "codex"}  # les agents dont ce fichier dit une version
VERSION = re.compile(r"\d+(?:\.\d+)+[a-z]?")
GITHUB = re.compile(r"github\.com[:/]+([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
# Ce que deux installations de la même machine ne peuvent pas partager : son nom dans reglages.py, et comment on le dit.
# La tranche des agents, la file des traitements lourds et les dossiers des comptes peuvent, eux, être communs ; et l'adresse, quand
# l'une se montre dans la page de l'autre (`[page] chez`).
A_SOI = {
    "PREFIXE": "le préfixe (`prefixe`)", "MAIN": "`[projet] depot`", "WT_ROOT": "`[projet] worktrees`", "HOTE": "l'adresse de la page (`[projet] domaine`, `[page] hote`)",
    "ATBOARD": "`[outils] commande`", "INSTALLATION": "`[chemins] installation`", "LIBEXEC": "`[chemins] libexec`", "STATE": "`[chemins] etat`",
    "STATE_DISCORD": "`[chemins] etat_discord`", "SOCK_DIR": "`[chemins] sessions`", "RC_DIR": "`[chemins] rc`",
    "APERCU_STATE": "`[chemins] apercu`", "APERCU_ACTIF": "`[chemins] apercu_actif`",
}  # fmt: skip
FILE = "`[chemins] verrou`"
# Ce que des processus lancés de partout ouvrent par le même chemin : absolu, donc. Les autres sont vus au rendu (rendre.py), avec ce que les
# unités et nginx en interpréteraient.
ABSOLUS = {nom: A_SOI[nom] for nom in ("WT_ROOT", "STATE_DISCORD", "SOCK_DIR", "APERCU_STATE", "APERCU_ACTIF")} | {"VERROU": FILE, "RELECTURE_TMP": "`[chemins] relectures`", "DOCKER": "`[chemins] docker`"}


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


def _git(m, *args):
    """(code, sortie, erreur) de git dans `[projet] depot` ; en anglais, pour lire pourquoi il refuse."""
    return m.sonder(["git", "-C", m.ici(reglages.MAIN), *args], env={**os.environ, "LC_ALL": "C"}, delai=20)


def est_un_depot(m):
    """`[projet] depot` est-il un dépôt git ?"""
    return _git(m, "rev-parse", "--git-dir")[0] == 0


def _depot(m):
    """Le dépôt du projet : git le lit, y travaille vraiment, et il a la branche que les réglages disent principale."""
    code, _, erreur = _git(m, "rev-parse", "--git-dir")
    if code and "dubious ownership" in erreur:
        return [(BLOQUE, f"`[projet] depot` : {reglages.MAIN} n'est pas au compte qui lance l'outil, et git refuse d'y travailler — `git config --global --add safe.directory {reglages.MAIN}` l'autorise")]
    if code:
        return [(BLOQUE, f"`[projet] depot` : {reglages.MAIN} n'est pas un dépôt git — clone le projet d'abord")]
    if ailleurs := detourne(m):
        return [(BLOQUE, f"`[projet] depot` : dans {reglages.MAIN}, git travaille en fait dans {ailleurs} — regarde `git config --local core.worktree`")]
    ici = _git(m, "symbolic-ref", "--short", "-q", "HEAD")[1].strip()
    if ici == reglages.BRANCHE:
        return []
    if _git(m, "rev-parse", "--verify", "-q", f"refs/heads/{reglages.BRANCHE}")[0]:
        return [(BLOQUE, f"`[projet] branche` : {reglages.MAIN} n'a pas de branche « {reglages.BRANCHE} »" + (f" ; il est sur « {ici} » : si c'est sa branche principale, écris `branche = \"{ici}\"`" if ici else ""))]
    return [(ATTENTION, f"{reglages.MAIN} est sur « {ici or 'aucune branche'} », pas sur « {reglages.BRANCHE} » : l'outil ne le ramènera pas sur GitHub tant qu'il n'y revient pas")]


def detourne(m):
    """Le dossier où git travaille quand on le lance dans `[projet] depot`, si ce n'est pas celui-là ; None sinon."""
    code, sortie, _ = _git(m, "rev-parse", "--show-toplevel")
    vu = sortie.strip()
    return None if code == 0 and os.path.realpath(vu) == os.path.realpath(m.ici(reglages.MAIN)) else vu or "un dossier qui n'existe plus"


def depot_github(m):
    """« compte/depot », lu dans l'adresse d'`origin` du dépôt du projet ; None si elle ne mène pas à GitHub. Rien d'autre
    de cette adresse n'est repris ni dit : elle peut porter un jeton."""
    code, sortie, _ = _git(m, "remote", "get-url", "origin")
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
    yield _programme(m, "tmux", ["tmux", "-V"], essaye["tmux"], (BLOQUE, "tmux est absent : les sessions des agents y tournent, cachées"))
    gh = _programme(m, "gh", ["gh", "--version"], essaye["gh"], (BLOQUE, "gh (GitHub CLI) est absent : les PR se lisent par lui"))
    yield gh
    if gh[0] != BLOQUE and m.sonder(["gh", "auth", "status"], env=_environnement(), delai=30, muet=True)[0] != 0:
        yield BLOQUE, "gh n'est pas connecté à GitHub : `gh auth login`, par toi (l'installation ne lit ni ne pose aucun identifiant)"


def _agents(m):
    """Les programmes d'agents : ceux des comptes de CETTE installation, et d'eux seuls. Aucun n'est exigé par son nom : il en faut un,
    n'importe lequel, que les services sachent trouver aussi bien que ce terminal."""
    essaye, utilisables = essayees(), 0
    for voulu in dict.fromkeys(comptes.connecteur(nom) for nom in comptes.tous()):
        connu, trouve = connecteurs.CONNECTEURS[voulu], systeme.programme(voulu)
        siens = commun.enumerer([f"« {nom} »" for nom in comptes.de(voulu)])
        reglage = f"`[connecteurs.{voulu}] programme`" if connu.lignes else f"`[outils] {connu.programme}`"
        if not trouve:
            yield ATTENTION, f"{connu.agent} n'est pas sur cette machine : {siens} ne travaillera pas — installe-le{f' ({connu.installer})' if connu.installer else ''}, ou dis où il est ({reglage})"
        elif not connecteurs.chercher(voulu, reglages.PROGRAMMES.get(voulu, ""), reglages.DOMICILE, os.pathsep.join(rendre.CHEMIN_SYSTEME)):
            yield ATTENTION, f"{connu.agent} est à {trouve}, que ce terminal trouve et que les services ne trouveront pas : écris ce chemin dans les réglages ({reglage})"
        else:
            utilisables += 1
            yield _programme(m, connu.agent, [trouve, "--version"], essaye[ESSAYES[voulu]], None) if voulu in ESSAYES else (OK, f"{connu.agent} ({trouve})")
    if not utilisables:
        connus = commun.enumerer([c.agent for c in connecteurs.CONNECTEURS.values()], "ou")
        yield BLOQUE, f"aucun programme d'agent n'est utilisable ici : il en faut un, celui que tu veux ({connus} ; un autre se déclare dans `[connecteurs.<nom>]`)"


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
    for nom, pourquoi in reglages.CONNECTEURS_REFUSES.items():
        yield ATTENTION, f"le connecteur « {nom} » est ignoré : {pourquoi}"
    ecrits = contenu.get("comptes") if isinstance(contenu.get("comptes"), dict) else {}
    for nom in ecrits:
        if nom not in reglages.COMPTES:
            yield ATTENTION, f"le compte « {nom} » est ignoré : son nom est une minuscule suivie de minuscules ou de chiffres (ni « codex » ni « github »), et son `connecteur` l'un de {', '.join(connecteurs.CONNECTEURS)}"
    if not ecrits and reglages.COMPTE_DEFAUT:
        agent = connecteurs.CONNECTEURS[comptes.connecteur(reglages.COMPTE_DEFAUT)].agent
        yield ATTENTION, f"aucun compte dans les réglages (`[comptes.<nom>]`) : un seul, « {reglages.COMPTE_DEFAUT} », pour {agent}, qui est sur cette machine"
    for nom, quoi in ABSOLUS.items():
        if not os.path.isabs(getattr(reglages, nom)):
            yield BLOQUE, f"{quoi} : « {getattr(reglages, nom)} » n'est pas un chemin absolu, qui commence par « / » ; un service ne part pas du dossier où tu es"
    if reglages.HOTE == "localhost":
        yield ATTENTION, "`[projet] domaine` manque : la page n'a pas d'adresse (https://dev.<domaine>, ou celle de `[page] hote`)"
    if reglages.ACCES_MODE == "delegue" and not reglages.ACCES_ROUTES:
        yield ATTENTION, "accès « delegue » sans adresse où demander (`[acces] routes`) : personne n'entrera"


def ressources(config):
    """Ce qu'une installation a à elle, d'après son fichier de réglages : {nom: valeur} ; None s'il ne se lit pas."""
    lire = "import json; from atboard.socle import reglages as r; print(json.dumps({n: getattr(r, n) for n in %r}))" % ([*sorted(A_SOI), "CHEZ", "VERROU"],)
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
        if a_elle["VERROU"] != reglages.VERROU:
            yield ATTENTION, f"{autre} a une autre file de traitements lourds ({a_elle['VERROU']}, ici {reglages.VERROU}) : les deux projets en lanceront en même temps — une seule file, c'est le même {FILE} des deux côtés"


def verifier(m, avec_nginx=False):
    """Les constats, dans l'ordre où on les dit : [(niveau, texte)]."""
    vus = [*_programmes(m), *_agents(m), *_reglages(m)]
    if not groupe_existe(reglages.SOCKET_GROUP):
        vus.append((BLOQUE, f"le groupe « {reglages.SOCKET_GROUP} » n'existe pas : c'est à lui que les sockets de la page s'ouvrent (celui de nginx ; `[machine] groupe_socket`)"))
    vus += _depot(m)
    for rendu in (rendre.unites, rendre.tranche):  # tout ce qui sera posé : une erreur trouvée en route laisserait la machine à moitié changée
        try:
            rendu()
        except rendre.Erreur as exc:
            vus.append((BLOQUE, str(exc)))
    if avec_nginx and not reglages.CHEZ:
        vus += _nginx(m)
    return [*vus, *_porte(m, avec_nginx), *_voisines(m)]
