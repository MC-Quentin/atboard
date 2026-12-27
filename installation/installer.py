#!/usr/bin/python3
"""L'installation d'Atboard pour un projet, étape par étape : ce que lance `install.sh`.

    ATBOARD_CONFIG=/etc/atboard/<nom>.toml python3 installation/installer.py [--nginx] [--a-blanc]

Dans l'ordre : ce qu'il faut à la machine (prerequis.py), et ce que l'outil lui demandera, essayé pour de vrai (epreuves.py) ; avec
`--nginx`, sa configuration, vérifiée AVANT tout le reste
(la page et nginx vont ensemble : sockets, adresses) ; le code, d'un bloc dans un dossier daté, essayé, puis le lien
`courant` basculé d'un geste — une commande en route finit avec la version qu'elle a lue ; les unités ; la page et le relevé
de la machine redémarrés, qui doivent RÉPONDRE ; les crochets du dépôt du projet ; les minuteurs et les serveurs des comptes.

Tout ou rien : au premier échec, ce qui a été remplacé est remis et l'ancienne version reprend. La dernière ligne,
« ✗ … ; … », dit pourquoi, et dans quel état est la machine (atboard/outil/installer.py la relit). Relançable : ce qui est
déjà en place n'est pas refait. Les trois dernières versions restent sur la machine.

Aucun identifiant n'est lu ni écrit : chacun connecte lui-même ses comptes, et la fin le rappelle.
"""

import argparse
import json
import os
import re
import signal
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))

from atboard.socle import comptes, connecteurs, depot, reglages, systeme, voisins  # noqa: E402
from installation import crochets, epreuves, machine, prerequis, rendre  # noqa: E402

SYSTEMD, NGINX = machine.SYSTEMD, "/etc/nginx"  # où systemd et nginx lisent ce qu'on leur pose
CODE = ("bin", "atboard", "page", "installation", "VERSION", "LICENSE")  # ce qui fait une version de l'outil
# Sa documentation, quand elle est là, avec ce que ses liens nomment.
EN_PLUS = ("README.md", "README.en.md", "MODE_EMPLOI.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "docs", "exemples")
SOURCE = "source.json"  # d'où vient cette version : ce qui permet à la page de dire s'il y en a une plus récente
DATEE = re.compile(r"^\d{8}-\d{6}")
GARDEES = 3
MINUTEURS = ("sync-main", "suivi-pr", "jetons", "menage")  # activés ici
A_LA_DEMANDE = ("brief", "bilan", "relecture")  # posés ; ils parlent dans Discord et dépensent des jetons : au propriétaire de les activer
CONNEXIONS = {connecteurs.CHATGPT: "codex login", connecteurs.MISTRAL: "vibe --setup", connecteurs.GEMINI: "agy login"}  # Claude Code : `claude`, puis /login
PAGE, RELEVE = reglages.PAGE_UNITE, reglages.MACHINE_UNITE
SESSIONS_DE_L_APP = "import sys\nfrom atboard.taches import rc\nprint(rc.sessions(sys.argv[1]))"  # compté par le code qui le montre dans la page


class Echec(Exception):
    """L'installation s'arrête : pourquoi, et dans quel état elle laisse la machine."""

    def __init__(self, raison, etat):
        super().__init__(raison)
        self.raison, self.etat = raison, etat


class Etat:
    """Ce qu'une installation en route a déjà changé : de quoi revenir en arrière."""

    def __init__(self, m):
        self.avant = m.existe(f"{reglages.INSTALLATION}/courant")  # une version était en service
        self.unites = False  # des unités ont été posées : systemd doit les relire
        self.relance = False  # la page et le relevé ont été redémarrés
        self.recharge = False  # nginx a été rechargé avec la nouvelle configuration
        self.actives = []  # ce que cette installation a activé


def unite(nom):
    return f"{reglages.PREFIXE}-{nom}"


def site_nginx(m):
    """(le fichier de cette installation chez nginx, le lien qui l'active ou None) : la disposition de Debian si elle est là."""
    if m.existe(f"{NGINX}/sites-available") and m.existe(f"{NGINX}/sites-enabled"):
        return f"{NGINX}/sites-available/{rendre.site()}", f"{NGINX}/sites-enabled/{rendre.site()}"
    return f"{NGINX}/conf.d/{rendre.site()}", None


def source(m):
    """D'où vient le code qu'on installe : {depot, commit, version, modifie}. D'un clone, git le dit ; d'une version déjà installée
    (un projet de plus), ce qu'elle disait d'elle-même. Vide : ni l'un ni l'autre."""
    def git(*args):
        code, sortie, _ = m.sonder(["git", "-C", reglages.OUTIL, *args], delai=20)
        return sortie.strip() if code == 0 else ""

    if git("rev-parse", "--show-toplevel") != os.path.realpath(reglages.OUTIL):
        try:
            with open(f"{reglages.OUTIL}/{SOURCE}", encoding="utf-8") as f:
                dite = json.load(f)
        except (OSError, ValueError):
            return {}
        return dite if isinstance(dite, dict) else {}
    trouve = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", git("config", "--get", "remote.origin.url"))
    return {"depot": trouve[1] if trouve else "", "commit": git("rev-parse", "HEAD"), "version": depot.numero(git(*depot.DECRIRE)), "modifie": bool(git("status", "--porcelain"))}


def numero(vient):
    """Le numéro de ce qu'on installe : celui que git tire des étiquettes, sinon le fichier du dépôt (un code pris sans git)."""
    return vient.get("version") or reglages.VERSION


# ── Les étapes ─────────────────────────────────────────────────────────────────────────────────


def _nginx(m, e):
    """D'abord : si nginx refuse la configuration, l'ancienne est remise et RIEN d'autre n'est installé. Il n'est rechargé
    qu'une fois la page en place."""
    m.titre("nginx")
    fichier, lien = site_nginx(m)
    change = m.ecrire(fichier, rendre.nginx())
    change = bool(lien and m.lien(lien, fichier)) or change
    if not change:
        return m.dit("sa configuration est déjà celle-là")
    code, sortie, erreur = m.lancer(["nginx", "-t"], "nginx -t", tolere=True)
    if code != 0:
        m.sortie((erreur or sortie).rstrip())
        fautes = re.findall(r"\[emerg\] (?:\d+#\d+: )?(.*)", erreur or sortie)
        raise machine.Refus("nginx refuse la nouvelle configuration" + (f" ({fautes[0][:300]})" if fautes else ""))


def _code(m, e):
    """Le code, d'un bloc, essayé avant d'être mis en service ; puis ses liens, et les dossiers de l'état."""
    vient = source(m)
    datee = f"{reglages.INSTALLATION}/{time.strftime('%Y%m%d-%H%M%S')}-{numero(vient) or 'sans-version'}"
    version = next(v for v in (datee, *(f"{datee}-{n}" for n in range(2, 100))) if not m.existe(v))  # deux fois dans la même seconde
    m.titre(f"La version {os.path.basename(version)}")
    m.dossier(reglages.INSTALLATION)
    m.copier(reglages.OUTIL, [nom for nom in (*CODE, *EN_PLUS) if os.path.exists(f"{reglages.OUTIL}/{nom}")], version)
    m.ecrire(f"{version}/{SOURCE}", json.dumps({**vient, "t": int(time.time())}, ensure_ascii=False) + "\n")
    m.ecrire(f"{version}/VERSION", numero(vient) + "\n")
    for nom, texte in rendre.pages().items():  # les pages de secours que nginx sert lui-même
        m.ecrire(f"{version}/pages/{nom}", texte)
    reelle = m.ici(version)
    m.lancer([rendre.PYTHON, "-m", "compileall", "-q", f"{reelle}/atboard"], "le code ne se compile pas")
    m.lancer([f"{reelle}/bin/atboard", "--help"], "la commande `atboard` de cette version ne se lance pas (ses réglages, ses modules ?)", muet=True)
    m.lancer([rendre.PYTHON, "-c", "from atboard.machine import service; from atboard.versions import service"],
             "les services de cette version ne se chargent pas", cwd=reelle)  # fmt: skip
    m.lien(f"{reglages.INSTALLATION}/courant", version)
    commande, cible = reglages.ATBOARD, f"{reglages.INSTALLATION}/courant/bin/atboard"
    ailleurs = os.readlink(m.ici(commande)) if os.path.islink(m.ici(commande)) else ""
    if ailleurs and not ailleurs.startswith(m.ici(reglages.INSTALLATION) + "/"):
        raise machine.Refus(f"{commande} mène ailleurs ({ailleurs}) : une autre installation s'en sert — donne la sienne à celle-ci (`[outils] commande`)")
    m.lien(commande, cible)
    m.dossier(reglages.LIBEXEC)
    for lanceur in sorted(os.listdir(f"{reglages.OUTIL}/bin")):
        if lanceur != "atboard":
            m.lien(f"{reglages.LIBEXEC}/{lanceur}", f"{reglages.INSTALLATION}/courant/bin/{lanceur}")
    m.dossier(reglages.STATE, 0o700)
    m.dossier(reglages.STATE_DISCORD, 0o700)
    if not m.existe(reglages.WT_ROOT):  # celui du projet : s'il est là, ses droits sont les siens
        m.dossier(reglages.WT_ROOT)


def _comptes(m):
    """Montrée jusqu'ici dans la page d'une autre, cette installation prenait d'elle les comptes réglés depuis la page (`comptes.json`). Elle
    a maintenant sa page : elle en garde une copie, sans quoi ses tâches perdraient les leurs. L'unité encore en place dit chez qui elle
    était : celle de l'autre lui donnait son fichier d'environnement."""
    avant = re.search(r"(?m)^EnvironmentFile=-/etc/([a-z][a-z0-9-]{0,30})-versions\.env$", m.lire(f"{SYSTEMD}/{PAGE}") or "")
    if reglages.CHEZ or not avant or avant[1] == reglages.PREFIXE:
        return
    ici = f"{reglages.STATE}/comptes.json"
    for _, contenu in voisins.reglages_lus(m.ici(reglages.DOSSIER_CONFIG)):
        poses = m.lire(reglages.comptes_poses(contenu)) if reglages.prefixe_de(contenu) == avant[1] else None
        if poses and m.existe(ici):
            m.dit(f"⚠ {ici} existe déjà : ceux que « {avant[1]} » a réglés dans sa page n'y sont pas ajoutés")
        elif poses:
            m.titre(f"Les comptes réglés dans la page de « {avant[1]} », où ce projet se montrait")
            m.ecrire(ici, poses)


def _unites(m, e):
    m.titre("Les unités de systemd")
    e.unites = True
    poses = [m.ecrire(f"{SYSTEMD}/{nom}", texte) for nom, texte in {**rendre.unites(), **rendre.tranche()}.items()]
    if not rendre.plafond():  # celui d'avant, si les réglages n'en demandent plus
        poses.append(m.effacer(f"{SYSTEMD}/{rendre.fichier_du_plafond()}"))
    if not any(poses):
        m.dit("elles sont déjà celles-là")
    m.lancer(["systemctl", "daemon-reload"], "systemd ne relit pas ses unités")


def _services(m, e):
    """La page et le relevé de la machine, redémarrés avec la nouvelle version, et qui doivent répondre."""
    m.titre("La page et le relevé de la machine")
    e.actives += [PAGE, RELEVE]
    m.lancer(["systemctl", "enable", PAGE, RELEVE], "systemd n'active pas la page")
    e.relance = True
    m.lancer(["systemctl", "restart", PAGE, RELEVE], "la page ne redémarre pas")
    if not m.a_blanc and not _repondent(m):
        raise machine.Refus(f"la nouvelle page ne répond pas après son redémarrage (journalctl -u {PAGE} -u {RELEVE})")


def _repondent(m):
    return epreuves.repond(m.ici(reglages.SOCKET_PAGE), "/") and epreuves.repond(m.ici(reglages.SOCKET_MACHINE), "/traitements.json")


def _minuteurs(m, e):
    """Les minuteurs, et un serveur Remote Control par compte : démarré seulement s'il ne tourne pas, le relancer
    fermerait les sessions ouvertes depuis l'app Claude."""
    m.titre("Les minuteurs et les serveurs des comptes")
    minuteurs = [unite(f"{nom}.timer") for nom in MINUTEURS]
    e.actives += minuteurs
    m.lancer(["systemctl", "enable", "--now", *minuteurs], "les minuteurs ne s'activent pas")
    for compte, dossier in reglages.PROFILS.items():
        serveur = reglages.RC_UNITE.format(compte)
        eteint = m.existe(f"{reglages.RC_ETEINTS}/{compte}")
        if eteint or not reglages.RC_CAPACITY[compte]:  # pas de sessions depuis l'app Claude ici ; celui d'avant ce réglage s'arrête
            if m.sonder(["systemctl", "is-enabled", "--quiet", serveur], delai=20)[0] == 0:
                m.lancer(["systemctl", "disable", "--now", serveur], "", tolere=True)
            m.dit(f"le compte « {compte} » n'a pas de serveur ici (`capacite = 0`)" if not reglages.RC_CAPACITY[compte] else f"le serveur du compte « {compte} » reste éteint, comme choisi dans « Réglages »")
            continue
        e.actives.append(serveur)
        m.lancer(["systemctl", "enable", serveur], f"le serveur du compte « {compte} » ne s'active pas")
        if not m.existe(dossier):  # jamais connecté sur cette machine : il redémarrerait en boucle
            m.dit(f"⚠ le compte « {compte} » n'a pas encore son dossier ({dossier}) : connecte-le, puis touche « Oui » dans « Réglages », ou `systemctl start {serveur}`")
        elif m.a_blanc:
            m.geste(f"systemctl start {serveur} (s'il ne tourne pas déjà)")
        elif m.sonder(["systemctl", "is-active", "--quiet", serveur], delai=20)[0] != 0:
            if m.lancer(["systemctl", "start", serveur], "", tolere=True)[0] != 0:
                m.dit(f"⚠ le serveur du compte « {compte} » ne démarre pas : journalctl -u {serveur}")


def _serveurs_sans_compte(m):
    """Le serveur de l'app Claude d'un compte que les réglages n'ont plus : renommé, retiré, ou qui n'y avait jamais été écrit, du temps où l'outil
    l'ajoutait de lui-même. La page ne le montre pas : personne d'autre ne l'éteindrait. À la toute fin, comme le ménage, car rien n'en revient.
    Des sessions ouvertes ne se coupent pas sans qu'on l'ait vu : le leur ne repartira pas, et il s'arrête à la main ou la fois d'après."""
    siens = {reglages.RC_UNITE.format(compte) for compte in reglages.PROFILS}
    for serveur in m.instances(reglages.RC_UNITE.format("*")):
        if serveur in siens:
            continue
        compte = serveur.partition("@")[2].removesuffix(".service")
        ouvertes = m.sonder([rendre.PYTHON, "-B", "-c", SESSIONS_DE_L_APP, compte], cwd=reglages.OUTIL, delai=30)[1].strip()
        seul = ouvertes == "0"  # sans réponse, on ne sait pas : il finit comme s'il en avait
        rate = m.lancer(["systemctl", "disable", *(["--now"] if seul else []), serveur], "", tolere=True)[0] != 0
        suite = f"ne s'éteint pas : `systemctl disable --now {serveur}`" if rate else "est éteint" if seul else f"ne repartira pas ; il a encore des sessions ouvertes ({ouvertes or 'combien, on ne sait pas'}), que `systemctl stop {serveur}` fermerait"
        m.dit(f"{'· ' if seul and not rate else '⚠ '}le compte « {compte} » n'est plus dans les réglages : son serveur pour l'app Claude {suite}")


def _menage(m):
    """Les versions d'avant les trois dernières. À la toute fin : plus aucun service ne les lit, et rien ne reviendra dessus."""
    ici = m.ici(reglages.INSTALLATION)
    datees = sorted(nom for nom in (os.listdir(ici) if os.path.isdir(ici) else []) if DATEE.match(nom) and os.path.isdir(f"{ici}/{nom}"))
    en_service = os.path.basename(os.path.realpath(f"{ici}/courant"))
    gardees = GARDEES - 1 if m.a_blanc else GARDEES  # à blanc, la version neuve n'est pas sur le disque : elle compte quand même
    for nom in datees[: max(0, len(datees) - gardees)]:
        if nom != en_service:
            m.retirer(f"{reglages.INSTALLATION}/{nom}")


def _revenir(m, e):
    """Remet la machine comme avant, et dit dans quel état elle est."""
    if not e.avant and e.actives:  # une première installation : rien à remettre en service, tout à arrêter
        m.lancer(["systemctl", "disable", "--now", *dict.fromkeys(e.actives)], "", tolere=True)
    m.defaire()
    if e.unites:
        m.lancer(["systemctl", "daemon-reload"], "", tolere=True)
    if e.recharge:  # il a pris la nouvelle configuration : l'ancienne est revenue à sa place
        m.lancer(["systemctl", "reload", "nginx"], "", tolere=True)
    if not e.relance and not e.actives:
        return "rien n'est changé"
    if not e.avant:
        return "rien n'est installé"
    if e.relance and not (m.lancer(["systemctl", "restart", PAGE, RELEVE], "", tolere=True)[0] == 0 and (m.a_blanc or _repondent(m))):
        return f"⚠ l'ancienne version ne repart pas non plus : journalctl -u {PAGE}"
    return "l'ancienne version est toujours en service"


def poser(m, avec_nginx=False, fichiers=()):
    """Les gestes, dans l'ordre. Au premier qui échoue, tout revient : lève `Echec`."""
    e = Etat(m)
    try:
        if avec_nginx:
            _nginx(m, e)
        _code(m, e)
        _comptes(m)  # avant les unités : la leur dit encore chez qui l'on était
        _unites(m, e)
        _services(m, e)
        if avec_nginx:
            e.recharge = True
            m.lancer(["systemctl", "reload", "nginx"], "nginx ne se recharge pas")
        m.titre("Les crochets du dépôt du projet")
        if not crochets.poser(m, fichiers):
            m.dit("ils sont déjà en place" if fichiers else "aucun n'est posé")
        _minuteurs(m, e)
    except BaseException as exc:  # un arrêt en route compris (Ctrl-C, SIGTERM) : remettre aussi
        raison = str(exc) if isinstance(exc, (machine.Refus, rendre.Erreur)) else f"arrêtée en route ({type(exc).__name__}{f' : {exc}' if str(exc) else ''})"
        raise Echec(raison, _revenir(m, e)) from None
    _serveurs_sans_compte(m)
    _menage(m)


# ── Ce qu'on dit ───────────────────────────────────────────────────────────────────────────────


def _github(m):
    """`[projet] github` manque : ce que dit l'adresse d'`origin`, sans réécrire les réglages."""
    if reglages.DEPOT_GITHUB:
        return
    trouve = prerequis.depot_github(m)
    if trouve:
        m.dit(f"· `[projet] github` manque : `origin` mène à « {trouve} », que `gh` prendra de lui-même. Pour le fixer : github = \"{trouve}\" dans [projet].")
    else:
        m.dit(f"{prerequis.ATTENTION} `[projet] github` manque, et l'adresse d'`origin` n'est pas celle d'un dépôt GitHub : les PR ne se liront pas.")


def connexion(compte):
    """La commande qui connecte ce compte, telle qu'elle se tape."""
    connu = connecteurs.CONNECTEURS[comptes.connecteur(compte)]
    avec = "".join(f"{k}={v} " for k, v in systeme.variables(compte).items())
    if comptes.est_claude(compte):
        return f"cd {reglages.MAIN} && {avec}claude"
    return avec + (CONNEXIONS.get(comptes.connecteur(compte)) or connu.lignes.connexion or connu.programme)


def _rappels(m, avec_nginx):
    """Ce qui reste au propriétaire : ses comptes, que personne d'autre ne peut connecter, et ce que l'installation n'active pas."""
    m.titre("À faire toi-même : l'installation ne lit ni ne pose aucun identifiant")
    for compte in comptes.tous():
        suite = " ; accepte de faire confiance au dossier, puis /login s'il n'est pas connecté" if comptes.est_claude(compte) else ""
        m.dit(f"· {connecteurs.CONNECTEURS[comptes.connecteur(compte)].agent}, compte « {compte} » : `{connexion(compte)}`{suite}")
    if reglages.PROFILS:
        m.dit("  Claude Code demande cette confiance une fois par dossier et par compte : sans elle, aucune de ses tâches ne part")
    m.dit("· GitHub : `gh auth login`")
    m.dit("  ou, une fois la page ouverte : son bouton « Réglages » les connecte sans terminal")
    if reglages.ACCES_MODE == "proprietaire" and not reglages.CHEZ:
        m.dit(f"· le mot de passe de la page : `{os.path.basename(reglages.ATBOARD)} acces` (personne n'entre tant qu'il n'est pas choisi ; la même commande le change)")
    m.titre("À savoir")
    m.dit(f"· la page : {reglages.ADRESSE_PAGE}" + ("" if avec_nginx else f" — celle de {reglages.CHEZ}, où l'on choisit le projet : ni adresse, ni nginx, ni accès à régler ici" if reglages.CHEZ else " — nginx n'a pas été touché : `--nginx` rend, vérifie et pose sa configuration"))
    m.dit("· posés, pas activés (ils parlent dans Discord, et prennent sur le quota d'un compte) : " + ", ".join(f"`systemctl enable --now {unite(nom)}.timer`" for nom in A_LA_DEMANDE))
    if not reglages.MEMOIRE_AGENTS and (m.lire(f"{reglages.CGROUPS}/{reglages.SLICE}/memory.max") or "max").strip() == "max":
        m.dit("· rien ne limite la mémoire des agents : `memoire = \"75%\"` dans `[charge]`, puis cette commande de nouveau, garde la machine debout quand ils s'emballent")
    m.dit("· ce qui tourne à la fois (sessions, traitements lourds) se règle dans `[charge]`, selon ta machine")
    m.dit(f"· l'état : `{os.path.basename(reglages.ATBOARD)} taches` ; `systemctl status {PAGE} {RELEVE} '{reglages.RC_UNITE.format('*')}'`")


def _epreuves(m):
    """Ce que l'outil demandera à cette machine, essayé avant de rien poser : ce qui l'empêcherait d'y marcher. Là où il tourne déjà, un
    défaut se dit sans arrêter sa mise à jour, qui est parfois ce qui le corrige."""
    m.titre("Ce que l'outil lui demandera, essayé pour de vrai")
    if m.a_blanc:
        m.dit("· pas à blanc : la même commande avec `--verifier` à la place de `--a-blanc` le fait, sans rien installer")
        return []
    en_service, manques = m.existe(f"{reglages.INSTALLATION}/courant"), []
    for niveau, texte in epreuves.jouer(m):
        niveau = prerequis.ATTENTION if en_service and niveau == prerequis.BLOQUE else niveau
        m.dit(f"{niveau} {texte}")
        manques += [texte] if niveau == prerequis.BLOQUE else []
    return manques


def installer(m, avec_nginx=False):
    """Les constats, puis les gestes. 0 ; 1 si une installation à blanc a vu de quoi arrêter la vraie. Lève `Echec`."""
    m.sortie(f"Atboard {numero(source(m))} — l'installation « {reglages.PREFIXE} » du projet {reglages.PROJET} ({os.path.abspath(reglages.CONFIG)})")
    if m.a_blanc:
        m.sortie("À BLANC : rien n'est écrit, rien n'est lancé. « · » : ce qui serait fait.")
    m.titre("Ce qu'il faut à la machine")
    constats = prerequis.verifier(m, avec_nginx)
    for niveau, texte in constats:
        m.dit(f"{niveau} {texte}")
    _github(m)
    manques = [texte for niveau, texte in constats if niveau == prerequis.BLOQUE]
    fichiers, notes = [], []
    try:
        if prerequis.est_un_depot(m):  # sinon c'est déjà dit
            fichiers, notes = crochets.prevoir(m)
    except machine.Refus as exc:
        manques.append(str(exc))
        m.dit(f"{prerequis.BLOQUE} {exc}")
    for note in notes:
        m.dit(f"{prerequis.ATTENTION} {note}")
    if not manques or m.a_blanc:
        manques += _epreuves(m)
    if manques and not m.a_blanc:
        raise Echec(manques[0] if len(manques) == 1 else f"{len(manques)} choses manquent (les « ✗ » plus haut)", "rien n'est changé")
    poser(m, avec_nginx, fichiers)
    _rappels(m, avec_nginx)
    if manques:
        m.sortie(f"\n✗ {len(manques)} chose(s) à régler d'abord (les « ✗ » plus haut) : la vraie installation s'arrêterait avant de rien changer.")
        return 1
    m.sortie("\nÀ blanc : rien n'a été changé." if m.a_blanc else f"\nInstallé : Atboard {numero(source(m))}, {reglages.ADRESSE_PAGE}.")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="install.sh", description="Installe Atboard pour un projet (les réglages : --config).", add_help=False)
    p.add_argument("--nginx", action="store_true")
    p.add_argument("--a-blanc", action="store_true")
    a = p.parse_args(argv)
    os.umask(0o022)  # ce qui est posé se lit de nginx et des agents, quel que soit le réglage du terminal
    if not reglages.CONFIG:
        print(f"✗ aucun fichier de réglages (`--config {reglages.DOSSIER_CONFIG}/<nom>.toml`) ; rien n'est changé.", file=sys.stderr)
        return 2
    if not a.a_blanc and os.geteuid() != 0:
        print("✗ à lancer en root (`sudo`) : l'outil pose des unités, des liens et ses dossiers ; rien n'est changé.", file=sys.stderr)
        return 1
    for signe in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signe, lambda numero, _: sys.exit(128 + numero))  # arrêté en route : `poser` remet tout avant de sortir
    try:
        return installer(machine.Machine(a_blanc=a.a_blanc), a.nginx)
    except Echec as exc:
        print(f"✗ {exc.raison} ; {exc.etat}.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
