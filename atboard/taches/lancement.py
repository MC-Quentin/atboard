"""La session d'un agent dans un worktree : la lancer, la reprendre, lui écrire, la fermer.

Claude Code crée le worktree lui-même (par le crochet de l'outil) et tient sa session. Pour les autres programmes, l'outil crée le
worktree, et la session est la sienne (atboard/moteurs/)."""

import argparse
import contextlib
import json
import os
import re
import shlex
import shutil
import subprocess
import time

from atboard import conversations
from atboard.chantiers import registre as chantiers
from atboard.chantiers import transmettre
from atboard.contexte import archives, constats, fiche, passation
from atboard.discord import annonces, niveaux
from atboard.jumelage import registre as jumelees
from atboard.memoire import epingles
from atboard.moteurs import ecriture, lecture, tour
from atboard.pr import github, validation
from atboard.seuils import accord
from atboard.socle import ajustes, commun, comptes, connecteurs, depot, modules, reglages, systeme
from atboard.taches import attente, depart, discussions, nommer, place, registre, trouver, worktrees


def tmux(*args, check=True):
    return commun.run(["tmux", "-u", "-S", reglages.SOCK, *args], check=check, timeout=30)


def as_prompt(text):
    """Un texte qui commence par un tiret (une liste) serait pris par `claude` pour une option, par « / », « ! »,
    « # » ou « & » pour une commande."""
    return f"Consigne :\n{text}" if text.startswith(("-", "/", "!", "#", "&")) else text


def reglage_args(p, fichiers=False):
    if fichiers:
        p.add_argument("--joindre", action="append", default=[], metavar="FICHIER")
    p.add_argument("--modele")
    p.add_argument("--effort", choices=reglages.EFFORTS)


def reglage(account, modele, effort):
    """Les options de `claude` pour ce modèle et cette réflexion ; s'arrête si le compte n'accepte pas ce modèle."""
    connus = comptes.modeles(account)
    if modele and modele not in connus and not (modele.startswith("claude-") if comptes.est_claude(account) else not connus):
        commun.die(f"modèle « {modele} » refusé sur {comptes.nom(account)} : {', '.join(connus)}.")
    return (["--model", modele] if modele else []) + (["--effort", effort] if effort else [])


def avec_defaut(account, modele, effort):
    """Ce qu'une conversation neuve prend : ce qui est demandé, sinon ce que le propriétaire a réglé pour ce compte."""
    defaut = comptes.defaut(account)
    return modele or defaut["modele"], effort or defaut["effort"]


def launch_hidden(name, cwd, command, account):
    """Lance `command` dans une fenêtre tmux cachée (le propriétaire n'y touche jamais : il suit dans l'app)."""
    os.makedirs(reglages.SOCK_DIR, mode=0o700, exist_ok=True)
    line = " ".join(shlex.quote(c) for c in command)
    # Le compte : le dossier de Claude Code que son propriétaire a connecté, et rien de celui qu'aurait le tmux déjà lancé.
    # Une session d'agent d'un autre programme choisit elle-même son dossier, à chaque tour (systeme.env_agent).
    dossier = systeme.dossier_claude(account) if comptes.est_claude(account) else None
    env_prefix = "env -u ANTHROPIC_API_KEY -u CLAUDE_CONFIG_DIR " + (f"CLAUDE_CONFIG_DIR={shlex.quote(dossier)} " if dossier else "")
    if not comptes.est_claude(account) and reglages.CONFIG:
        env_prefix += f"ATBOARD_CONFIG={shlex.quote(os.path.abspath(reglages.CONFIG))} "
    # Par un fichier : tmux refuse une commande de plus de 12 Ko environ (mesuré), une consigne en fait jusqu'à 48.
    script = f"{reglages.SOCK_DIR}/{name}.lancement"
    with open(os.open(script, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(f'rm -f "$0"\nexec {env_prefix}{line}\n')
    shell_cmd = f"sh {shlex.quote(script)}"
    server_up = commun.run(["tmux", "-S", reglages.SOCK, "has-session"], check=False, quiet=True).returncode == 0
    base = ["tmux", "-S", reglages.SOCK, "new-session", "-d", "-s", name, "-x", "200", "-y", "50", "-c", cwd, shell_cmd]
    if not server_up and os.geteuid() == 0 and shutil.which("systemd-run"):
        # Le serveur tmux (et donc chaque session) vit dans la tranche des agents, hors de la commande qui le lance.
        # --description : par défaut la commande entière, dont les lignes d'une consigne cassent le fichier de l'unité.
        base = ["systemd-run", "--scope", "--quiet", "--collect", f"--slice={reglages.SLICE}", f"--description={reglages.PREFIXE} — sessions des tâches", *base]
    try:
        commun.run(base, timeout=30, env=systeme.claude_env(account) if comptes.est_claude(account) else systeme.env_neutre())
    except Exception:
        os.unlink(script)
        raise
    finally:
        place.rendre(name)


class Echec(Exception):
    """La tâche n'est pas partie : la raison, dite au terminal, à la page et à #tâches."""


def reserver(base, cle="", brouillon=""):
    """Un nom de tâche libre, retenu dès maintenant : la page le suit avant que son worktree existe."""
    os.makedirs(reglages.DEPARTS, mode=0o755, exist_ok=True)
    with commun.verrou(reglages.DEPARTS):
        name = worktrees.unique_name(base, depart.pris())
        depart.ouvrir(name, cle, brouillon)
    return name


def ranger(name, chemins):
    """Les noms rangés de ces fichiers, joints à cette tâche."""
    noms = []
    for chemin in chemins:
        nom, err = conversations.joindre_fichier(name, chemin)
        if err:
            raise Echec(f"« {os.path.basename(chemin)} » pas joint : {err}")
        noms.append(nom)
    return noms


def avec_fichiers(name, message, chemins):
    texte, err = conversations.avec_jointes(name, message, ranger(name, chemins))
    if err:
        raise Echec(err)
    return texte


def exiger_programme(account):
    connu = connecteurs.CONNECTEURS[comptes.connecteur(account)]
    if not systeme.pret(account):
        raise Echec(f"{connu.agent} n'est pas installé sur cette machine" + (f" ({connu.installer})" if connu.installer else ""))


def exiger_crochet():
    """Claude Code demande le worktree d'une tâche à l'outil, par un crochet que l'installation pose si un compte Claude peut servir. Un
    compte ajouté depuis sur une machine qui n'en avait pas : sans lui, Claude Code ferait son worktree ailleurs, et rien ne le suivrait."""
    if reglages.INSTALLE and not any(worktrees.CROCHET in commun.lire(f"{reglages.MAIN}/.claude/{nom}") for nom in ("settings.json", "settings.local.json")):
        raise Echec(f"{reglages.MAIN} n'a pas encore le crochet qui donne son worktree à Claude Code : relance l'installation d'Atboard (install.sh --config {reglages.CONFIG})")


def exiger_place(name):
    """La session de cette tâche en serait-elle une de trop (`[charge] sessions`) ?"""
    manque = place.faire(name)
    if manque:
        raise Echec(manque)


def lancer_agent(name, path, account, message, modele=None, effort=None, neuve=True):
    """La session d'un agent autre que Claude, dans ce worktree qui existe déjà ; elle commence par ce message."""
    exiger_programme(account)
    os.makedirs(reglages.SOCK_DIR, mode=0o700, exist_ok=True)
    tour.preparer(name, message, modele or "", effort or "")
    atboard = reglages.ATBOARD if reglages.INSTALLE else reglages.COMMANDE
    launch_hidden(name, path, [atboard, systeme.SESSION_AGENT, name, account, *(["--neuve"] if neuve else [])], account)


def lancer_tache(name, prompt, account, modele, effort):
    """Le worktree et la session d'une tâche neuve ; rend le worktree. Echec, ou l'erreur de git, si elle n'est pas partie."""
    exiger_programme(account)  # avant le worktree : rien ne reste d'une tâche qui ne peut pas partir
    if comptes.est_claude(account):
        exiger_crochet()
    exiger_place(name)  # en dernier : elle peut en mettre une autre en veille
    if comptes.est_claude(account):
        launch_hidden(name, reglages.MAIN, [reglages.CLAUDE, "-w", name, "--remote-control", name, "-n", name, *attente.reglage_session(name), *reglage(account, modele, effort), prompt], account)
        return attendre_worktree(name)
    path, branch = worktrees.create_worktree(name)
    registre.reg_write(name, {"nom": name, "chemin": path, "branche": branch, "cree": commun.now_iso(), "compte": account})
    lancer_agent(name, path, account, prompt, modele, effort)
    return path


def lancer_discussion(name, prompt, account, modele, effort):
    """La session d'une discussion neuve ; rend son dossier. Rien ne s'ouvre avec un compte qu'on ne sait pas tenir en lecture seule."""
    exiger_programme(account)
    if refus := lecture.refus(account):
        raise Echec(refus)
    exiger_place(name)
    path = discussions.ouvrir(name)
    registre.reg_write(name, {"nom": name, "chemin": path, "cree": commun.now_iso(), "compte": account})
    if comptes.est_claude(account):
        launch_hidden(name, path, session_claude(name, path) + reglage(account, modele, effort) + [prompt], account)
        attendre_session(name, path)
    else:
        lancer_agent(name, path, account, prompt, modele, effort)
    return path


def session_claude(name, path, suite=False):
    """`claude` ouvert dans ce dossier : la conversation d'avant (`suite`), ou une neuve ; en lecture seule si c'est celui d'une discussion."""
    return [reglages.CLAUDE, *(["--continue"] if suite else []), *discussions.options(path), "--remote-control", name, "-n", name, *attente.reglage_session(name)]


def suivre_ou(name, account):
    """Où se lit la conversation de cette tâche."""
    return f"app Claude › Code › session « {name} »" if comptes.est_claude(account) else reglages.ADRESSE_PAGE


def attendre_worktree(name, delai=120):
    """Le worktree que crée la session. Echec si elle s'arrête avant, avec ce qu'elle a écrit."""
    path, cible, fin = f"{reglages.WT_ROOT}/{name}", f"={name}:", time.monotonic() + delai
    tmux("set-option", "-w", "-t", cible, "remain-on-exit", "failed", check=False)  # son dernier écran reste lisible
    while not os.path.isdir(path):  # « 0 » : elle vit ; « 1 » : arrêtée sur une erreur ; rien : partie
        morte = tmux("display-message", "-p", "-t", cible, "#{pane_dead}", check=False)
        if morte != "0" or time.monotonic() > fin:
            raise _manquee(name, "la session s'est arrêtée" if morte != "0" else f"son worktree n'est pas apparu en {delai // 60} min")
        time.sleep(1)
    tmux("set-option", "-w", "-t", cible, "remain-on-exit", "off", check=False)
    return path


def _manquee(name, dit):
    """L'échec de cette session, avec ce qu'elle a écrit en dernier ; elle est fermée : elle partirait plus tard, en double."""
    # -S : en annonçant la mort du panneau, tmux pousse la première ligne, souvent la seule, dans l'historique.
    ecran = tmux("capture-pane", "-p", "-S", "-50", "-t", f"={name}:", check=False).splitlines()
    lignes = [x.strip() for x in ecran if x.strip() and not x.startswith("Pane is dead")]
    tmux("kill-session", "-t", f"={name}", check=False)
    return Echec(f"{dit} ({' / '.join(lignes)[-300:]})" if lignes else dit)


def attendre_session(name, path, essais=20):
    """Une discussion n'a pas de worktree à attendre : ses premières secondes disent si elle tient. Echec si elle s'arrête avant de parler."""
    cible = f"={name}:"
    tmux("set-option", "-w", "-t", cible, "remain-on-exit", "failed", check=False)
    for _ in range(essais):
        if conversations.journal(path):
            break
        if tmux("display-message", "-p", "-t", cible, "#{pane_dead}", check=False) != "0":
            raise _manquee(name, "la session s'est arrêtée")
        time.sleep(1)
    tmux("set-option", "-w", "-t", cible, "remain-on-exit", "off", check=False)


def renoncer(name, raison):
    """Rien ne reste d'un départ manqué, que sa raison : le même envoi doit pouvoir repartir."""
    place.rendre(name)
    if discussions.fermer_le_dossier(name) and not os.path.isdir(f"{reglages.WT_ROOT}/{name}"):
        conversations.effacer_jointes(name)
        registre.reg_effacer(name)
        archives.oublier(name)
        with contextlib.suppress(OSError, ValueError):
            if chantiers.de(name):
                chantiers.rattacher(name, "")
    depart.noter(name, "echec", erreur=raison)


commande = commun.commande  # la commande de l'outil, telle qu'un agent doit l'écrire


# Si le projet valide ses PR (`[pr] validation`, ce qu'il fait sauf réglage contraire), l'agent s'arrête au brouillon. Le crochet `pre-push` y
# remet de lui-même une PR validée qu'un changement touche ; là où il n'est pas posé, le suivi des PR le fait après coup (pr/pousser.py).
BROUILLON = ("Une PR en brouillon le reste : travail fini, vérifié et poussé, dis au propriétaire quoi essayer et arrête-toi, sans gh pr ready. C'est lui "
             "qui la valide, et sa CI passe alors, une seule fois. S'il redemande un changement sur une PR qu'il a validée, remets-la en brouillon avant de "
             f"pousser (gh pr ready --undo) ; pour une question, un conflit avec {reglages.BRANCHE} ou une CI à corriger, non.")  # fmt: skip


# Jusqu'où va une tâche : l'agent en décide si le propriétaire ne l'a pas dit. Une PR à chaque conversation ferait payer une CI et une
# fusion à une simple question. `[taches] consignes` le dit autrement, essais compris ; ce qui tient l'outil debout (le worktree, la branche,
# qui fusionne, la PR d'un projet qui n'accepte qu'elles, le brouillon qu'il valide) reste dit à côté.
def _niveaux():
    if reglages.CONSIGNES:
        dites = reglages.CONSIGNES + ("" if reglages.CONSIGNES[-1] in ".!?…" else ".")
        return dites + (" Du code, même un petit changement, passe toujours par une PR." if reglages.TOUJOURS_PR else "") + (f" {BROUILLON}" if ajustes.valeur("pr.validation") else "")
    # Si le projet passe toujours par une PR, pas un mot d'un commit sans elle : l'agent s'y arrêterait, et personne ne pourrait le poser.
    code = ("Du code, même un petit changement : toujours" if reglages.TOUJOURS_PR else
            "Un petit changement sûr : un commit sur ta branche, poussé (git push -u origin HEAD), sans PR ; le propriétaire le pose sur "
            f"{reglages.BRANCHE} depuis la page. Un changement plus gros ou risqué :")  # fmt: skip
    pr = (f"en brouillon (gh pr create --draft). {BROUILLON} Si GitHub refuse les brouillons dans ce dépôt, ouvre-la prête et "
          f"attends sa CI ({commande()} pr-attendre)." if ajustes.valeur("pr.validation") else
          f"(gh pr create --draft tant que ce n'est pas fini, gh pr ready ensuite), puis attends sa CI ({commande()} pr-attendre).")  # fmt: skip
    return (
        "Si le propriétaire ne dit pas jusqu'où aller, choisis le plus léger qui convient. Une question, une analyse : réponds ici, sans commit "
        f"ni PR. {code} une PR {pr} S'il complète une PR déjà ouverte, rejoins-la avant de rien changer "
        f"({commande()} rejoindre <numéro>) au lieu d'en ouvrir une autre."
    )


ESSAIS = ("Pendant le travail, ne lance que les tests de ce que tu touches ; la suite entière passe une fois, à la fin : par la CI de la PR "
          "si elle le fait, sinon par toi.")  # fmt: skip


def _noter():
    """La fiche de la tâche (contexte/) : la seule façon que ses décisions passent à un autre agent, sans payer personne pour les résumer."""
    return (f"Au fil du travail, note en une phrase ce qu'il faudrait savoir pour prendre ta suite : {commande()} noter <genre> \"<phrase>\" "
            f"(decision, contrainte, probleme, verifie, reste, question, ref) ; un test qui compte : {commande()} noter --test <commande>. "
            f"Une question qui t'arrête : pose-la avec ton outil de question si tu en as un, sinon {commande()} demander \"<question>\", puis finis ton tour. ")  # fmt: skip


def _lab():
    """Le Lab, s'il est allumé : la commande, et quand s'en servir. Rien de plus : le reste, la commande le dit elle-même."""
    if not ajustes.valeur("lab.actif"):
        return ""
    if reglages.APP_MAIN and "apercu" in modules.capacites():
        return _tester() + (f"Où part le temps, fonction par fonction, dans le dernier profil de Chrome : {commande()} lab trace fonctions ; l'écart entre deux : {commande()} lab trace comparer <avant> <apres>. ")  # fmt: skip
    quand = "Si ton changement peut peser sur la vitesse ou la consommation, mesure-le une fois le travail fini, jamais après chaque retouche : "
    return quand + f"{commande()} lab cibles dit ce qui se mesure, {commande()} lab mesurer <cible> le mesure, avant et après. "


def _tester():
    """« Tester » (docs/tester.md), en trois phrases : à quoi il sert, comment l'attendre, et quand s'en passer."""
    return (f"Pour te servir de ta version dans le navigateur du propriétaire, la voir et tout mesurer d'un coup, une fois le travail fini, jamais après chaque retouche : commité et poussé, "
            f"lance {commande()} tester <gestes> en tâche de fond (`tester -h`), et dis-lui de toucher « Tester ». Si ton changement peut peser sur la vitesse, ajoute --comparer : mêmes gestes, "
            f"et l'écart entre {reglages.BRANCHE} et ta version. S'il ne touche pas, finis sans. ")  # fmt: skip


def _navigateur():
    """Le navigateur d'une machine jumelée, si le propriétaire l'a accordé à l'une d'elles."""
    accorde = any("navigateur" in m["capacites"] for m in jumelees.machines(jumelees.JUMELEE).values())
    if not accorde:
        return ""
    ecart = f"Pour savoir quelles fonctions ta version rend plus lourdes que {reglages.BRANCHE}, sans le propriétaire : {commande()} navigateur profiler --comparer <gestes>. " if ajustes.valeur("lab.actif") else ""
    return f"Pour voir l'app dans un vrai navigateur, avec sa carte graphique, et t'en servir : {commande()} navigateur -h. {ecart}"


def accueil(name, account=reglages.COMPTE_DEFAUT, titre=""):
    """Ce que l'outil ajoute à la consigne d'une tâche neuve : ses règles à lui (répondre, un commit ou une PR, selon le travail),
    rien du projet, dont il ne suppose ni les règles ni les commandes. Son nom est donné (`titre`), ou à donner une fois. Son
    début, jusqu'au premier point, est ce que la conversation reconnaît pour ne montrer que les mots du propriétaire
    (conversations/transcription.py) : seul le nom de la commande y varie d'une installation à l'autre."""
    regles = "" if comptes.est_claude(account) else tour.regles()
    nom = f" Elle s'appelle « {titre} », du début à la fin : si elle a sa PR, donne-lui ce nom, sous la forme que veut le projet." if titre else ""
    decrire = '"<une phrase>"' if titre else '"<titre précis, qui ne changera plus>" "<une phrase>"'
    return (
        f"(Tâche « {name} », lancée par `{reglages.NOM} tache`. Tu travailles dans ton worktree, sur la branche tache/{name} du projet, "
        f"jamais sur {reglages.BRANCHE}. {_niveaux()} {'' if reglages.CONSIGNES else ESSAIS + ' '}{_lab()}{_navigateur()}{_noter()}Le propriétaire fusionne, jamais toi.{nom} {regles}Les règles que le projet se donne "
        f"passent avant celles-ci. Pour commencer, dis ce que tu fais : {commande()} decrire {decrire}.)"
    )


def contexte(name, branch, pr, path, titre="", rejointe=None, account=""):
    """Ce que l'outil dit, avant la consigne, à une session neuve qui reprend une tâche déjà commencée. Un seul paragraphe, qui
    commence par `Tu reprends la tâche «` : la conversation le retire de même, avec les échanges d'avant qui le suivent.
    `rejointe` : {numero, branche} de la PR d'une autre tâche, à laquelle celle-ci contribue (taches/rejoindre.py). `account` : qui le
    reçoit ; Claude Code lit les règles du projet de lui-même, on le demande aux autres."""
    numero = pr["number"] if pr else rejointe["numero"] if rejointe else None
    where = f"branche {branch}" + (f", PR #{numero}" if numero else "") + (f", nommée « {titre} »" if titre else "")
    look = f"gh pr view {numero} --comments, puis {commande()} pr-attendre {numero}" if numero else f"git log {reglages.ORIGINE}..HEAD et git status"
    if pr:
        suite = f"Tout passe par cette branche et sa PR, jamais par {reglages.BRANCHE}"
    elif rejointe:
        suite = f"Cette PR est celle d'une autre tâche, à laquelle tu contribues : pousse par git push origin HEAD:{rejointe['branche']}, jamais sur {reglages.BRANCHE}"
    else:
        suite = f"{_niveaux()} Rien ne va sur {reglages.BRANCHE} par toi"
    if numero and ajustes.valeur("pr.validation"):
        suite = f"{BROUILLON} {suite}"
    lire = tour.regles() if account and not comptes.est_claude(account) else ""
    return (f"Tu reprends la tâche « {name} » ({where}), dans son worktree {path}. {lire}Commence par voir où elle en est : {look}. {_lab()}{_navigateur()}{_noter()}"
            f"{suite} ; le propriétaire fusionne, et les règles que le projet se donne passent avant celles-ci.")  # fmt: skip


def passer(wt, prs=None, account=""):
    """Tout ce que reçoit une session neuve de ce compte qui prend la suite, avant le message du propriétaire ; la page montre ce même texte
    avant de changer d'agent, avec les PR qu'elle connaît déjà (`prs`, par branche)."""
    path, name, branch, declare = wt["chemin"], wt["nom"], wt.get("branche") or "", registre.reg_read(wt["nom"])
    if depot.en_lecture(path):
        dite, constates = discussions.contexte(name, declare.get("titre"), account), ()
    else:
        prs = github.prs() if prs is None else prs
        dite, constates = contexte(name, branch, prs.get(branch) if branch else None, path, declare.get("titre"), declare.get("rejointe"), account), constats.de(trouver.pr_de(name, branch, prs))
    notes = epingles.texte()
    blocs = passation.preparer(name, path, branch, conversations.recit(path, declare.get("consigne")), constates)
    return "\n".join(x for x in (dite, notes, transmettre.bloc(name), blocs) if x)


def _noter_au_depart(name, points):
    """La fiche que la page a montrée dans la saisie (une discussion devenue tâche) : ses points sont au propriétaire, qui les a envoyés."""
    points = json.loads(points or "[]")
    if points:
        fiche.changer(name, lambda f: f.update(depart=time.time()))  # son worktree n'est pas là : le ménage la croirait finie
    for p in points:
        fiche.ajouter(name, p["genre"], p["texte"], fiche.LUI)


def cmd_discuter(argv):
    return cmd_tache(["--discussion", *argv])


def cmd_tache(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard discuter" if argv[:1] == ["--discussion"] else "atboard tache"))
    p.add_argument("consigne", nargs="+")
    p.add_argument("--titre")
    p.add_argument("--description")
    p.add_argument("--nom")
    p.add_argument("--reserve", action="store_true", help=argparse.SUPPRESS)  # la page a déjà retenu ce --nom (reserver)
    p.add_argument("--brouillon", help=argparse.SUPPRESS)  # <id>:<version>, celui de la page dont elle part : retiré une fois la tâche là
    p.add_argument("--chantier", help="celui auquel la rattacher, par son nom ; créé s'il n'existe pas")
    p.add_argument("--fiche", help=argparse.SUPPRESS)  # [{genre, texte}] en JSON : ce que sa fiche dit déjà (versions/echanges.py)
    p.add_argument("--discussion", action="store_true", help=argparse.SUPPRESS)  # `atboard discuter`
    p.add_argument("--livraison", action="store_true", help=argparse.SUPPRESS)  # elle prépare une mise en production (versions/livrer.py)
    p.add_argument("--compte", default=reglages.COMPTE_DEFAUT, help=f"un de : {', '.join(comptes.tous())}")
    reglage_args(p, fichiers=True)
    a = p.parse_args(argv)
    systeme.exiger_compte(a.compte)
    a.modele, a.effort = avec_defaut(a.compte, a.modele, a.effort)
    reglage(a.compte, a.modele, a.effort)
    consigne = " ".join(a.consigne).strip()
    # La page a déjà cherché le nom de celles qu'elle a réservées.
    titre = " ".join((a.titre or "").split()) or ("" if a.reserve else nommer.nommer(consigne, a.compte))
    name = a.nom if a.reserve and a.nom else reserver(commun.slug(a.nom) if a.nom else nommer.base(consigne, titre))
    declare = {k: x for k, x in (("titre", titre), ("description", (a.description or "").strip()), ("livraison", a.livraison), ("discussion", a.discussion)) if x}
    quoi = "Discussion" if a.discussion else "Tâche"
    try:
        registre.reg_effacer(name)  # celle d'une tâche partie sans la reprendre : son titre ne serait pas le bon
        if declare:
            registre.reg_write(name, {"nom": name, **declare})  # avant son worktree : sa carte naît avec son nom
        if a.chantier:
            chantiers.rattacher(name, chantiers.ouvrir(a.chantier)["id"])
        _noter_au_depart(name, a.fiche)
        dite = discussions.accueil(name, a.compte) if a.discussion else accueil(name, a.compte, titre)
        prompt = "\n".join(x for x in (f"{as_prompt(avec_fichiers(name, consigne, a.joindre))}\n\n{dite}", epingles.texte(), transmettre.bloc(name), passation.au_depart(name)) if x)
        path = (lancer_discussion if a.discussion else lancer_tache)(name, prompt, a.compte, a.modele, a.effort)
    except (Echec, RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        renoncer(name, str(exc))
        annonces.publish("taches", f"✗ {quoi} « {name} » non lancée ({reglages.NOMS_COMPTES[a.compte]}) : {commun.court(str(exc), 200)}")
        commun.die(str(exc), 1)
    depart.noter(name, "lancee")
    conversations.brouillons.retirer(a.brouillon)
    conversations.brouillons.envoyes(depart.lire(name).get("cle"))  # réenregistré depuis, la réponse du lancement s'étant perdue
    conversations.oublier_brouillon(a.joindre)
    registre.reg_write(name, {"nom": name, "consigne": consigne[:500], "compte": a.compte, "lancee_par": "atboard tache"})
    if a.discussion:  # ni worktree ni branche à dire, et rien à annoncer ailleurs : elle ne livrera rien
        print(f"▶ Discussion « {name} » ouverte, en lecture seule ({reglages.NOMS_COMPTES[a.compte]}) : {lecture.de(a.compte)['dit']}.\nSuivre : {suivre_ou(name, a.compte)}.")
        return 0
    resume = titre or conversations.titrer(consigne)[0] or (consigne if len(consigne) <= 160 else consigne[:157] + "…")
    msg = f"▶ Tâche « {name} » lancée ({reglages.NOMS_COMPTES[a.compte]}) : {resume}\nSuivre : {suivre_ou(name, a.compte)}."
    niveaux.signaler("tache", msg, detache=True)
    print(msg)
    print(f"Worktree : {path} · branche tache/{name}")
    return 0


def cmd_reprendre(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard reprendre"))
    p.add_argument("nom")
    p.add_argument("--compte", help=f"un de : {', '.join(comptes.tous())} ; sinon celui de sa dernière conversation")
    p.add_argument("--consigne")
    reglage_args(p)
    a = p.parse_args(argv)
    if a.compte:
        systeme.exiger_compte(a.compte)
    wt = trouver.find_conversation(a.nom)
    if "chemin" not in wt:
        commun.die(f"la PR #{wt['pr']['number']} n'a pas de worktree ici.")
    path, name = wt["chemin"], wt["nom"]
    if systeme.session_alive(path):
        print(f"La session de « {name} » tourne déjà : {suivre_ou(name, (conversations.journal(path) or [reglages.COMPTE_DEFAUT])[0])}.")
        return 0
    if depart.en_route(name):
        commun.die(depart.EN_ROUTE, 1)
    manque = depart.constater(name)  # jamais démarrée : aucun message à continuer, même si un journal est né
    # La conversation la plus récente décide : une tâche lancée sous un compte a pu continuer sous un autre. Sans conversation,
    # celui de sa fiche ; s'il n'est plus de l'installation, celui par défaut.
    found = conversations.journal(path)
    account = a.compte or (found[0] if found else None) or systeme.compte_connu(registre.reg_read(name).get("compte"))
    if refus := lecture.refus(account) if depot.en_lecture(path) else "":
        commun.die(refus, 1)
    # Claude Code garde de lui-même le modèle d'une conversation reprise, pas sa réflexion : elle retomberait au réglage du
    # compte (mesuré). On lui repasse celle de la dernière réponse.
    effort = a.effort
    if not effort and found and found[0] == account:
        effort = (conversations.resume(path, False) or {}).get("effort")
    # Un autre compte prend la suite : sa conversation commence ici, même s'il en a déjà eu une. Elle en est restée à ce qu'il savait.
    ailleurs = bool(found) and found[0] != account
    consigne = (a.consigne or "").strip()
    if refus := accord.refus(name) if consigne else None:
        commun.die(refus, 1)
    # Les conversations sont rangées par dossier : une session née ailleurs (dans le dépôt principal) n'a rien à continuer
    # ici → une session neuve dans le worktree, avec le contexte de la tâche.
    if comptes.est_claude(account):
        project = f"{reglages.PROFILS[account]}/projects/{re.sub(r'[^A-Za-z0-9]', '-', path)}"
        has_conversation = not manque and not ailleurs and os.path.isdir(project) and any(f.endswith(".jsonl") for f in os.listdir(project))
    else:
        has_conversation = not manque and not ailleurs and bool(ecriture.derniere(account, path)[0])
    modele, effort = (a.modele, effort) if has_conversation else avec_defaut(account, a.modele, effort)
    options = reglage(account, modele, effort)
    complet = place.faire(name)
    if complet:
        commun.die(complet, 1)
    tmux("kill-session", "-t", f"={name}", check=False)
    if has_conversation:
        command = session_claude(name, path, suite=True) + options + ([as_prompt(consigne)] if consigne else [])
    else:
        prompt = passer(wt, account=account) + "\n\n" + (consigne or "Fais le point en quelques lignes, ne modifie rien et ne pousse rien, puis attends ma consigne.")
        command = [*session_claude(name, path), *options, prompt]
    if manque and consigne:
        depart.rouvrir(name)
    if comptes.est_claude(account):
        launch_hidden(name, path, command, account)
    else:
        try:
            lancer_agent(name, path, account, consigne if has_conversation else prompt, modele, effort, neuve=not has_conversation)
        except Echec as exc:
            place.rendre(name)
            commun.die(str(exc), 1)
    if consigne:
        resume = consigne if len(consigne) <= 160 else consigne[:157] + "…"
        niveaux.signaler("tache", f"↻ {'Discussion' if depot.en_lecture(path) else 'Tâche'} « {name} » reprise ({reglages.NOMS_COMPTES[account]}) : {resume}", detache=True)
    print(f"« {name} » reprise ({account}) : {suivre_ou(name, account)}.")
    return 0


def cmd_ecrire(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard ecrire"))
    p.add_argument("nom")
    p.add_argument("--consigne", default="")
    reglage_args(p, fichiers=True)
    a = p.parse_args(argv)
    if not (a.consigne.strip() or a.joindre or a.modele or a.effort):
        commun.die("message vide.")
    wt = trouver.find_conversation(a.nom)
    if "chemin" not in wt:
        commun.die(f"la PR #{wt['pr']['number']} n'a pas de worktree ici.")
    name = wt["nom"]
    try:
        message = avec_fichiers(name, a.consigne.strip(), a.joindre)
    except Echec as exc:
        commun.die(str(exc), 1)
    if refus := accord.refus(name) if message else None:  # ni l'outil ni un autre agent ne relancent une tâche arrêtée par son seuil
        commun.die(refus, 1)
    if not systeme.session_alive(wt["chemin"]):
        return cmd_reprendre([name, f"--consigne={message}", *([f"--modele={a.modele}"] if a.modele else []),
                              *([f"--effort={a.effort}"] if a.effort else [])])  # fmt: skip
    if a.modele or a.effort:
        found = conversations.journal(wt["chemin"])
        reglage(found[0] if found else reglages.COMPTE_DEFAUT, a.modele, a.effort)
        error = conversations.regler(name, a.modele, a.effort)
        if error:
            commun.die(f"« {name} » : {error}.", 1)
        print(f"« {name} » : {' · '.join(x for x in (a.modele, a.effort) if x)}, pour cette session.")
    if message:
        error = conversations.envoyer(name, message)
        if error:
            commun.die(f"message non envoyé à « {name} » : {error}.", 1)
        print(f"Message envoyé à « {name} ».")
    return 0


def cmd_avertir_ci(argv):
    """<tâche> <N° de PR> <commit> <message> : dit à l'agent que la CI de la PR validée a échoué (pr/suivi.py). Noté seulement si c'est parti :
    `cmd_ecrire` sort sinon, et le tour suivant du suivi recommence."""
    if len(argv) != 4 or not argv[1].isdigit():
        commun.die(f"usage : {commun.commande()} avertir-ci <tâche> <N° de PR> <commit> <message>")
    nom, numero, commit, message = argv
    code = cmd_ecrire([nom, f"--consigne={message}"])
    if not code:
        validation.ajouter(int(numero), averti=commit)
    return code


def cmd_interrompre(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard interrompre"))
    p.add_argument("nom")
    wt = trouver.find_conversation(p.parse_args(argv).nom)
    if "chemin" not in wt:
        commun.die(f"la PR #{wt['pr']['number']} n'a pas de worktree ici.")
    fait, erreur = conversations.interrompre(wt["nom"], wt["chemin"])
    if erreur:
        commun.die(f"« {wt['nom']} » : {erreur}.", 1)
    print({"agent": f"« {wt['nom']} » arrêté.", "message": f"« {wt['nom']} » arrêté avant d'avoir commencé : son message est à renvoyer.",
           "sous_agents": f"Sous-agents de « {wt['nom']} » arrêtés."}[fait])  # fmt: skip
    return 0


def cmd_clore(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard clore"))
    p.add_argument("nom")
    p.add_argument("--attendre", type=int, default=0)
    a = p.parse_args(argv)
    name = a.nom
    if not conversations.joignable(name):  # nom partiel, branche ou n° de PR ; un worktree déjà retiré ne gêne pas
        name = trouver.find_conversation(a.nom).get("nom") or commun.die(f"« {a.nom} » n'a pas de worktree ici.")
    done = conversations.fermer(name, max(0, a.attendre))
    print({"close": f"Conversation de « {name} » fermée ; `{reglages.NOM} reprendre {name}` la rouvre.",
           "occupee": f"« {name} » travaille encore : sa conversation reste ouverte.",
           "absente": f"« {name} » n'a pas de session lancée par {reglages.NOM} : rien à fermer."}[done])  # fmt: skip
    return 1 if done == "occupee" else 0
