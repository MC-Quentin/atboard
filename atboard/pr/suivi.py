"""Suivi des PR du projet (un minuteur, toutes les 3 min) et bilan du jour.

    python3 -m atboard.pr.suivi            # un tour : événements, et le départ d'une relecture demandée
    python3 -m atboard.pr.suivi --essai    # affiche sans publier ni commenter
    python3 -m atboard.pr.suivi --bilan    # bilan des tâches dans le salon « taches » de Discord, s'il est réglé (bilan.py)
    (demander une relecture : `atboard relire <n° de PR> [--avec <relecteur>]`, ou l'étiquette relire:<relecteur> ; un
    relecteur : « codex », ou le nom d'un compte de l'installation)

À chaque tour :
1. Ce qui attend le propriétaire (decider.py), relevé pour traitements.json, le point du matin et le bilan du soir.
   Salon « taches » (Discord est facultatif : sans lui, rien n'est annoncé) : une ligne par PR, tenue à jour, et un message qui
   sonne quand c'est à lui de décider (annoncer.py) ; les questions des agents (questions.py) ; les événements (PR ouverte, prête,
   CI, fusionnée, fermée), chacun au niveau de son genre (discord/niveaux.py). L'état de chaque PR se garde ici avec ou sans
   Discord : la page y lit les échecs de CI d'un tour à l'autre.
2. Relecture À LA DEMANDE du propriétaire, jamais à chaque poussée (une relecture lit beaucoup : le quota d'un relecteur
   s'épuise en quelques heures) : par un compte de l'installation, en lecture seule. Une relecture qui
   suit une autre ne lit que les changements depuis la précédente, et reprend ses remarques (résolue / toujours
   ouverte). Un seul commentaire par PR, mis à jour ; étiquette relecture:bloquant ou relecture:ok ; résumé dans le
   salon « taches ». Quota épuisé : le relecteur est mis en pause jusqu'à sa remise à zéro, UNE alerte.
   Elle tourne dans son unité, une à la fois : le tour suivant ne l'attend pas.
3. Les PR que le propriétaire a validées (`[pr] validation`, validation.py). L'une a changé sans que le crochet `pre-push` la remette en
   brouillon : c'est fait ici (pousser.py). La CI d'une autre échoue : son agent en est averti, une fois.
   Et les tests que le propriétaire fait passer ailleurs que chez GitHub partent pour toute PR prête qui n'en a pas (tests.py).
4. Conversation d'une tâche dont la PR est fusionnée : fermée dès que son agent attend (`atboard clore`). Celles où rien ne se
   passe depuis des heures sont mises en veille (`atboard veille`), la tâche d'une livraison réussie est rangée
   (`atboard livraison ranger`), et celle dont tout le travail est dans la branche principale aussi (`atboard archiver`).
Le premier tour ne fait que relever l'état (aucune avalanche de messages).
"""

import datetime as dt
import fcntl
import os
import subprocess
import sys
import time

from atboard.ci import lieux, minutes
from atboard.discord import annonces, api, niveaux
from atboard.pr import annoncer, bilan, decider, pousser, questions, regles, tests, validation
from atboard.relecture import demandes
from atboard.seuils import regle as seuils
from atboard.socle import ajustes, commun, depot, reglages

# La commande du dossier d'où tourne ce suivi : le même code que lui, que ce soit la version installée ou un dépôt à l'essai.
ATBOARD = reglages.COMMANDE


CHAMPS = "number,title,headRefName,headRefOid,baseRefName,isCrossRepository,state,isDraft,url,labels,statusCheckRollup,mergeable,body,mergedAt,closedAt"
# Qui a jugé la CI notée dans l'état. Une note d'avant n'a pas ce mot : elle suivait une règle plus lâche que celle de la page, et la
# comparer à la nouvelle annoncerait d'un coup des CI finies depuis longtemps. Elle se reprend donc en silence.
JUGE = "ci_state"
SUIVIES = 10  # PR plus anciennes, demandées une à une à chaque tour


def lister():
    """Les quarante plus récentes, et celles d'avant dont la ligne de Discord attend encore sa fin."""
    prs = depot.gh_json("pr", "list", *depot.depot_gh(), "--state", "all", "--limit", "40", "--json", CHAMPS)
    vues = {pr["number"] for pr in prs}
    for n in [n for n in annoncer.suivies() if n not in vues][:SUIVIES]:
        pr = depot.gh("pr", "view", str(n), *depot.depot_gh(), "--json", CHAMPS)
        prs += [pr] if pr else []
    return prs


def evenements(prs, suivi):
    """Annonce ce qui a changé et le note dans `suivi`. Rend les PR déjà là avant que le projet fasse valider les siennes (`[pr] validation`
    vient d'arriver, ou de s'allumer) : leurs brouillons se proposent dans la page sans faire sonner Discord, tous d'un coup."""
    premier, deja_la = not suivi, set()
    now = time.time()
    for pr in prs:
        n = str(pr["number"])
        avant = suivi.get(n)
        ci = regles.ci_state(pr)
        apres = {"etat": pr["state"], "brouillon": pr["isDraft"], "sha": pr["headRefOid"], "ci": ci, "juge": JUGE, "validation": ajustes.valeur("pr.validation"),
                 "vu_sha": avant["vu_sha"] if avant and avant.get("sha") == pr["headRefOid"] else now,
                 # Ce que lit pr/acquis.py. La branche d'un fork porte parfois le nom d'une des nôtres : elle ne se note pas.
                 "branche": None if pr.get("isCrossRepository") else pr["headRefName"], "base": pr.get("baseRefName"), "fusion": commun.epoch(pr.get("mergedAt"))}  # fmt: skip
        echecs = regles.echecs_notes(pr, (avant or {}).get("echecs"))
        if echecs:
            apres["echecs"] = echecs
        suivi[n] = apres
        if premier or avant and not avant.get("validation"):
            deja_la.add(pr["number"])
        if premier or (avant is None and pr["state"] != "OPEN"):
            continue
        lien = f"#{n} « {pr['title']} »"
        if avant is None:
            etat = "brouillon" if pr["isDraft"] else "prête à relire"
            niveaux.signaler("pr", f"🆕 PR {lien}, {etat} — {pr['url']}")
            continue
        if avant["etat"] == "OPEN" and pr["state"] == "MERGED":
            niveaux.signaler("fusion", f"✅ PR {lien} fusionnée dans {reglages.BRANCHE}.")
        elif avant["etat"] == "OPEN" and pr["state"] == "CLOSED":
            niveaux.signaler("fusion", f"✖ PR {lien} fermée sans fusion.")
        elif pr["state"] == "OPEN":
            if avant["brouillon"] and not pr["isDraft"]:
                relire = f" ; relecture sur demande (`{reglages.NOM} relire {n}`, ou l'étiquette relire:{'|'.join(reglages.RELECTEURS)})" if reglages.RELECTEURS else ""
                niveaux.signaler("pr", f"📝 PR {lien} prête{relire} — {pr['url']}")
            change = pr["headRefOid"] != avant.get("sha") or avant.get("juge") == JUGE and ci != avant.get("ci")
            if change and ci in ("ok", "echec", "refusee") and (pr.get("statusCheckRollup") or regles.hors_de_github(pr)):  # sans contrôle, elle est verte et rien n'a réussi
                quoi, ou = ("tests", "") if regles.hors_de_github(pr) else ("CI", f" — {pr['url']}/checks")
                if ci == "refusee":
                    niveaux.signaler("ci", f"🟡 PR {lien} : {regles.dire_refus(pr)}. Le code n'y est pour rien{ou}")
                elif ci == "ok":
                    niveaux.signaler("ci", f"🟢 PR {lien} : {f'tests réussis sur {lieux.nom(lieux.de(pr))}' if quoi == 'tests' else 'CI réussie'}.")
                else:
                    niveaux.signaler("ci", f"🔴 PR {lien} : {quoi} en échec ({', '.join(c['nom'] or '?' for c in regles.failed_checks(pr))}){ou}")
    return deja_la


def ce_qui_attend(prs, suivi, deja_la=()):
    """Relève ce qui attend le propriétaire, et met Discord d'accord. Une panne ici n'arrête ni les veilles ni les relectures."""
    try:
        siennes = decider.taches()
        pretes = decider.pretes(prs, siennes)
        for p in pretes:
            suivi[str(p["numero"])]["a_faire"] = p["a_faire"]
            p["sans_bruit"] = bool(p.get("essai")) and p["numero"] in deja_la
        if not annonces.ESSAI:
            decider.retenir(prs=pretes)
        annoncer.accorder(prs, pretes, siennes)
        questions.accorder()
        if not annonces.ESSAI:
            relever_production()
    except Exception as exc:  # noqa: BLE001
        print(f"ce qui attend le propriétaire : {type(exc).__name__} : {exc}", file=sys.stderr)


def relever_production(age=3600):
    """Une version neuve en production se dit au prochain point. Elle se lit avec les données de la page ; si personne ne l'a ouverte depuis
    une heure, `atboard livraison` les refait, et les note. Un projet dont on n'a jamais vu de version en service n'est pas concerné."""
    dernier = decider.lire()
    if dernier.get("production") and time.time() - dernier["production_vue"] > age:
        try:
            commun.sh(sys.executable, ATBOARD, "livraison", check=False, timeout=180)
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"versions en production : {type(exc).__name__}", file=sys.stderr)


def sessions_tmux():
    """{tâche: heure d'ouverture} des sessions lancées par `atboard` (tmux caché)."""
    lignes = commun.sh("tmux", "-S", reglages.SOCK, "list-sessions", "-F", "#{session_created} #{session_name}", check=False).splitlines()
    return {nom: int(ouverte) for ouverte, _, nom in (l.partition(" ") for l in lignes) if ouverte.isdigit()}


def a_clore(prs, sessions, taches, maintenant):
    """Les tâches dont la conversation est à fermer : PR fusionnée depuis moins de 24 h, session ouverte avant la
    fusion (rouverte depuis : c'est voulu), et pas de PR plus récente sur la même branche."""
    out, vues = [], set()
    for pr in prs:  # la plus récente d'abord
        branche = pr["headRefName"]
        if branche in vues:
            continue
        vues.add(branche)
        nom = taches.get(branche)
        if pr["state"] != "MERGED" or not pr.get("mergedAt") or nom not in sessions:
            continue
        fusion = dt.datetime.fromisoformat(pr["mergedAt"].replace("Z", "+00:00")).timestamp()
        if maintenant - fusion < 86400 and sessions[nom] < fusion:
            out.append(nom)
    return out


def en_unite(unite, *commande, memoire="300M", plus=()):
    """Une commande `atboard` hors de ce tour, qui ne l'attend pas. Une unité ne reçoit rien de l'environnement de qui la lance : le dossier
    personnel et les réglages lui sont redits. `$$` : systemd remplacerait `${…}` dans un message. `plus` : d'autres options de systemd-run."""
    commun.sh("systemd-run", f"--unit={unite}", "--collect", "--quiet", f"--slice={reglages.SLICE}", f"--setenv=HOME={reglages.DOMICILE}",
              *([f"--setenv=ATBOARD_CONFIG={reglages.CONFIG}"] if reglages.CONFIG else []),
              "-p", "Nice=10", "-p", f"MemoryMax={memoire}", *plus, sys.executable, ATBOARD, *(a.replace("$", "$$") for a in commande))  # fmt: skip


def en_marche(*unites):
    return bool(commun.sh("systemctl", "list-units", "--plain", "--no-legend", "--state=active,activating", *unites, check=False))


def faire_relire(prs):
    """La prochaine relecture demandée part dans son unité : elle dure jusqu'à une demi-heure (`[relecture] delai`), et le tour suivant n'a pas à l'attendre. Un
    seul nom d'unité, donc une seule relecture à la fois. La demande reste écrite jusqu'à ce qu'elle soit faite (relecture/demandes.py)."""
    if annonces.ESSAI:
        with demandes.une_a_la_fois() as libre:  # elle lirait pour de vrai, sur le même quota
            return demandes.relectures(prs) if libre else print("[essai] une relecture est déjà en cours")
    unite = f"{reglages.PREFIXE}-relecture-pr"
    try:
        demandes.nettoyer(prs)
        n = demandes.suivante(prs)
        if n is None or en_marche(f"{unite}.service"):
            return
        # Le relecteur est un programme de la machine : il se cherche dans le même PATH qu'ici, et il lui faut la mémoire d'un agent.
        en_unite(unite, "relecture-demandee", str(n), memoire="2G", plus=(f"--setenv=PATH={os.environ.get('PATH', os.defpath)}", "-p", "IOSchedulingClass=idle", "-p", f"RuntimeMaxSec={reglages.RELECTURE_DELAI + 900}"))
    except Exception as exc:  # noqa: BLE001  la demande reste : au tour suivant
        print(f"relecture demandée : {type(exc).__name__} : {exc}", file=sys.stderr)


def avertir_des_echecs(prs):
    """La CI d'une PR validée a échoué : son agent, qui s'était arrêté, la corrige. Une fois par validation : ensuite il attend lui-même la CI
    de ce qu'il pousse, et une CI qui échoue toujours ne le relance pas sans fin. S'il travaille, au tour suivant. L'unité note qu'il est averti
    une fois le message parti (`atboard avertir-ci`) : session injoignable, le tour suivant recommence."""
    ratees = [pr for pr in prs if pr["state"] == "OPEN" and not pr["isDraft"] and not pr.get("isCrossRepository") and regles.ci_state(pr) == "echec"
              and validation.de(pr["number"]) and not validation.de(pr["number"]).get("averti")]  # fmt: skip
    if not ratees:
        return
    try:
        siennes = {branche: (nom, session, vue) for nom, branche, session, vue in decider.taches() if branche}
        for pr in ratees:
            n, (nom, session, vue) = pr["number"], siennes.get(pr["headRefName"], (None, False, None))
            if not nom or decider.au_travail(session, vue) or seuils.arret_de(nom):  # arrêté par son seuil : une fois la suite accordée
                continue
            journal = f" (le journal : `{commun.commande()} tests {n} --journal`)" if regles.hors_de_github(pr) else ""
            mots = (f"La CI de la PR #{n}, que le propriétaire a essayée et validée, a échoué : {', '.join(c['nom'] or '?' for c in regles.failed_checks(pr))}{journal}. "
                    f"Corrige-la sur cette PR, qui reste prête, pousse et attends sa CI ({commun.commande()} pr-attendre {n}) : il n'a pas à la valider de nouveau. "
                    f"Seulement si ta correction change ce qu'il a essayé : `gh pr ready {n} --undo` avant de pousser, puis dis-lui quoi essayer.")  # fmt: skip
            if annonces.ESSAI:
                print(f"[essai] à « {nom} » : {mots}")
                continue
            unite = f"{reglages.PREFIXE}-ci-{nom}"
            if not en_marche(f"{unite}.service"):
                en_unite(unite, "avertir-ci", nom, str(n), pr["headRefOid"], mots)
    except Exception as exc:  # noqa: BLE001  la suite du tour n'en dépend pas
        print(f"CI en échec à dire à l'agent : {type(exc).__name__} : {exc}", file=sys.stderr)


def tenir_les_tests(prs, lues):
    """Ceux que le propriétaire fait passer ailleurs que chez GitHub (pr/tests.py)."""
    try:
        lieux.oublier_closes([pr["number"] for pr in prs if pr["state"] != "OPEN"])
        tests.tenir(prs, lues)
    except Exception as exc:  # noqa: BLE001  la suite du tour n'en dépend pas
        print(f"tests hors de GitHub : {type(exc).__name__} : {exc}", file=sys.stderr)


def relever_les_minutes():
    """Celles du compte GitHub (ci/minutes.py) ; au seuil réglé, Discord le dit une fois par mois."""
    try:
        minutes.relever()
        if dit := minutes.a_dire():
            annonces.dire("alertes", dit, sonne=True)
    except Exception as exc:  # noqa: BLE001  la suite du tour n'en dépend pas
        print(f"minutes de CI : {type(exc).__name__} : {exc}", file=sys.stderr)


def clore_fusionnees(prs):
    """D'après l'état, pas l'événement : un tour manqué ou un agent resté occupé est repris au tour suivant."""
    try:
        sessions = sessions_tmux()
        noms = a_clore(prs, sessions, {w["branche"]: w["nom"] for w in depot.worktrees()}, time.time()) if sessions else []
    except Exception as exc:  # la suite du tour n'en dépend pas
        print(f"conversations à fermer : {exc}", file=sys.stderr)
        return
    for nom in noms:
        unite = f"{reglages.PREFIXE}-clore-{nom}"
        if annonces.ESSAI:
            print(f"[essai] conversation de « {nom} » à fermer")
            continue
        try:
            # La page des versions en lance une aussi après sa fusion (même nom, suivi de l'heure).
            if en_marche(f"{unite}.service", f"{unite}-[0-9]*.service"):
                continue
            en_unite(unite, "clore", nom, "--attendre", "1800")
        except Exception as exc:
            print(f"conversation de « {nom} » : {exc}", file=sys.stderr)


def tenir_le_crochet():
    """Le crochet `pre-push` que l'outil a posé dans le dépôt du projet, à jour de la version en service : l'installateur d'un projet a pu le poser
    sans la commande qui s'y ajoute (installation/crochets.py). Rien à relancer à la main ; celui d'un autre n'est pas touché."""
    if annonces.ESSAI or not (reglages.INSTALLE and reglages.CONFIG):
        return
    try:
        from installation import crochets, machine  # l'installateur d'un projet peut ne pas l'avoir posé avec le reste

        crochets.tenir(machine.Machine(sortie=commun.dire))
    except Exception as exc:  # noqa: BLE001  sans lui, `pousser.rattraper` fait la même chose après coup
        print(f"crochet pre-push : {type(exc).__name__} : {exc}", file=sys.stderr)


def ranger_les_livraisons():
    """La tâche d'une livraison réussie s'en va seule, si rien ne s'y perdrait (livraison/ranger.py)."""
    try:
        if dit := commun.sh(sys.executable, ATBOARD, "livraison", "ranger", *([] if annonces.ESSAI else ["--oui"])):
            print(dit)
    except Exception as exc:  # noqa: BLE001  la suite du tour n'en dépend pas
        print(f"livraisons à ranger : {exc}", file=sys.stderr)


def mettre_en_veille():
    try:
        if dit := commun.sh(sys.executable, ATBOARD, "veille", *([] if annonces.ESSAI else ["--oui"])):
            print(dit)
    except Exception as exc:  # la suite du tour n'en dépend pas
        print(f"mise en veille : {exc}", file=sys.stderr)


def archiver_les_finies():
    """Une tâche dont tout est dans la branche principale s'en va seule (taches/finies.py), une question répondue passé le délai réglé
    (taches/repondues.py). Après l'écriture de l'état : c'est là que se lisent les PR fusionnées, sans rien redemander à GitHub."""
    try:
        if dit := commun.sh(sys.executable, ATBOARD, "archiver", *([] if annonces.ESSAI else ["--oui"])):
            print(dit)
    except Exception as exc:  # noqa: BLE001  la suite du tour n'en dépend pas
        print(f"tâches à archiver : {exc}", file=sys.stderr)


def preparer_un_apercu():
    """Celui d'une PR que son agent a finie, si la machine est calme (taches/apercus_seuls.py) ; après `ce_qui_attend`, dont il lit le relevé."""
    try:
        if dit := commun.sh(sys.executable, ATBOARD, "apercu-seul", *([] if annonces.ESSAI else ["--oui"])):
            print(dit)
    except Exception as exc:  # noqa: BLE001  la suite du tour n'en dépend pas
        print(f"aperçu à préparer d'avance : {exc}", file=sys.stderr)


def main():
    if "--bilan" in sys.argv:  # il ne fait que lire : le tour en cours ne le retient pas
        if annonces.ESSAI or api.pret("taches"):  # il ne sert qu'à Discord : sans salon, on ne demande rien à GitHub
            bilan.publier(lister())
        return
    os.makedirs(reglages.STATE, exist_ok=True)
    verrou = open(f"{reglages.STATE}/suivi-pr.lock", "w")
    try:
        fcntl.flock(verrou, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return  # le tour précédent n'a pas fini
    lues = time.time()
    prs = lister()
    suivi = commun.lire_json(reglages.SUIVI)
    tenir_le_crochet()
    if not annonces.ESSAI:
        pousser.rattraper(prs, suivi)  # avant tout le reste : une PR qui revient en brouillon n'est plus « prête à décider »
    ce_qui_attend(prs, suivi, evenements(prs, suivi))
    if not annonces.ESSAI:
        tenir_les_tests(prs, lues)
        commun.ecrire_json(reglages.SUIVI, suivi)
    avertir_des_echecs(prs)
    clore_fusionnees(prs)
    ranger_les_livraisons()
    mettre_en_veille()
    archiver_les_finies()
    faire_relire(prs)
    preparer_un_apercu()
    relever_les_minutes()  # en dernier : GitHub peut y prendre son temps


if __name__ == "__main__":
    main()
