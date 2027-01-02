"""Ce que la page règle : les comptes des connecteurs, les projets, et ce qu'elle dit de l'outil lui-même.

Un compte ajouté ici est un nom, un sigle et un DOSSIER que le service choisit (jamais la page) : son propriétaire le connecte
ensuite, par le programme officiel (connexions.py). Tout tient dans un fichier de l'installation qui a la page
(`reglages.COMPTES_POSES`), que tous ses projets lisent et changent, chacun par son service : un verrou de fichier les met à la file.
Aucun identifiant de connexion n'y entre. Les réglages écrits à la main ne sont jamais modifiés : un nom, un
sigle ou un défaut changé ici passe devant le leur (socle/connecteurs.py)."""

import contextlib
import os
import re
import time

from atboard.jetons import releve
from atboard.outil import fixee, miseajour, nouveaute, projets
from atboard.socle import ajustes, commun, comptes, connecteurs, reglages, systeme
from atboard.taches import rc
from atboard.versions import connexions, echanges, gardees, jumelage, lab, lancer, maj_par_pr, navigateur, quotas, tester

COMPTES_MAX = 24


@contextlib.contextmanager
def _poses():
    """Ce que la page a réglé, tenu le temps de le changer : relu sous le verrou, réécrit si rien n'a été refusé."""
    if not reglages.COMPTES_POSES:
        raise ValueError("cette installation ne garde pas de comptes ajoutés depuis la page")
    dossier = os.path.dirname(reglages.COMPTES_POSES)
    os.makedirs(dossier, mode=0o755, exist_ok=True)
    with commun.verrou(dossier, ".comptes"):
        reglages.rafraichir()
        lu = commun.lire_json(reglages.COMPTES_POSES)
        poses = {"comptes": dict(lu.get("comptes") or {}), "retouches": dict(lu.get("retouches") or {}), "retires": list(lu.get("retires") or [])}
        yield poses
        commun.ecrire_json(reglages.COMPTES_POSES, poses)
        reglages.rafraichir()


def _change(ident):
    connexions.oublier(ident)
    quotas.redemander()
    gardees.expire_payload()


def _nom_et_sigle(data, sauf=None):
    """Ce que le propriétaire a écrit, relu ; ValueError si ça ne va pas."""
    nom = " ".join(str(data.get("nom") or "").split())
    sigle = str(data.get("sigle") or "").strip()
    if not nom or len(nom) > 40:
        raise ValueError("un compte a un nom, de 40 caractères au plus")
    if not connecteurs.sigle_valide(sigle):
        raise ValueError("un sigle a une à trois lettres ou chiffres")
    autre = next((c for c, s in reglages.SIGLES.items() if c != sauf and c in comptes.tous() and s.casefold() == sigle.casefold()), None)
    if autre:
        raise ValueError(f"« {sigle} » est déjà le sigle de {comptes.nom(autre)}")
    return nom, sigle


def _defaut(data, ident):
    """Ce que la page change au modèle et à la réflexion que ce compte prend sans choix ; ce qu'elle redit tel quel n'y est pas : le
    fichier de réglages continue d'en décider."""
    change = {cle: str(data[cle]) for cle, ici in comptes.defaut(ident).items() if cle in data and data[cle] != ici}
    _, err = echanges.setting_args(ident, change.get("modele", ""), change.get("effort", ""))
    if err:
        raise ValueError(err)
    return change


def _identifiant(sigle, poses):
    """Ce qui le nomme dans les réglages, les fiches des tâches et ses conversations : tiré du sigle, gardé quand le sigle change, et
    jamais rendu à un autre. Celui d'un compte parti mènerait à ses conversations, chez un programme qui ne les connaît pas."""
    pris = {*reglages.COMPTES, *poses["comptes"], *poses["retires"], connecteurs.CODEX, connecteurs.GITHUB}
    with contextlib.suppress(OSError):
        pris.update(os.listdir(reglages.AGENTS))  # celui qu'on a ôté du fichier de réglages
    base = re.sub(r"[^a-z0-9]", "", sigle.lower().encode("ascii", "ignore").decode())
    base = base if re.match(r"[a-z]", base) else f"c{base}"
    return next(i for n in range(1, 1000) if (i := base if n == 1 else f"{base}{n}") not in pris)


def regler_compte(data):
    """Ajoute un compte (sans `id`), ou change le nom, le sigle et le défaut de celui-là. Rend son identifiant ; ValueError : pourquoi pas."""
    with _poses() as poses:
        ident = str(data.get("id") or "")
        if ident and ident not in comptes.tous():
            raise ValueError("compte inconnu")
        nom, sigle = _nom_et_sigle(data, ident or None)
        if ident:
            avant = poses["retouches"].get(comptes.dossier(ident)) or {}
            defaut = {**(avant.get("defaut") or {}), **_defaut(data, ident)}
            poses["retouches"][comptes.dossier(ident)] = {"nom": nom, "sigle": sigle, **({"defaut": defaut} if defaut else {})}
        else:
            voulu = data.get("connecteur")
            if voulu not in connecteurs.CONNECTEURS:
                raise ValueError("connecteur inconnu")
            if len(reglages.COMPTES) >= COMPTES_MAX:
                raise ValueError(f"{COMPTES_MAX} comptes au plus")
            ident = _identifiant(sigle, poses)
            natif = f"{reglages.DOMICILE}/{connecteurs.CONNECTEURS[voulu].natif}"
            # Celui du programme, si aucun compte ne l'a ; celui de `[codex]` éteint, les réglages le laissent exprès de côté.
            libre = not any(c.dossier == natif for c in reglages.COMPTES.values()) and not (voulu == connecteurs.CHATGPT and not reglages.CODEX_ACTIF)
            dossier = connecteurs.dossier_de(voulu, ident, reglages.DOMICILE, libre)
            os.makedirs(dossier, mode=0o700, exist_ok=True)  # Codex refuse un dossier qui n'existe pas
            poses["retouches"].pop(dossier, None)
            poses["comptes"][ident] = {"connecteur": voulu, "dossier": dossier, "nom": nom, "sigle": sigle}
    _change(ident)
    return ident


def retirer_compte(ident):
    """Il quitte la page ; son dossier reste, connecté comme il l'était. ValueError : pourquoi pas."""
    with _poses() as poses:
        if ident not in poses["comptes"]:
            raise ValueError("ce compte est réglé par le fichier de l'installation : la page ne le retire pas" if ident in comptes.tous() else "compte inconnu")
        if any(compte == ident for _, compte, _ in systeme.processes()[0]):
            raise ValueError("un agent travaille avec ce compte : ferme sa conversation d'abord")
        dossier = poses["comptes"].pop(ident).get("dossier")
        poses["retouches"].pop(dossier, None)
        poses["retires"].append(ident)
    _change(ident)


def regler_serveur(data):
    """Allume ou éteint le serveur des sessions de l'app d'un compte, pour ce projet (taches/rc.py). Rend le code et le corps de la réponse :
    409 et leur nombre, sans rien changer, quand l'éteindre fermerait des sessions que la page n'a pas montrées."""
    compte, vues = str(data.get("compte") or ""), data.get("sessions")
    if type(data.get("voulu")) is not bool:
        return 400, {"erreur": "demande invalide"}
    try:
        rc.regler(compte, data["voulu"], vues if type(vues) is int else 0)
    except rc.Ouvertes as exc:
        return 409, {"erreur": str(exc), "sessions": exc.nombre}
    except ValueError as exc:
        return 400, {"erreur": str(exc)}
    finally:
        gardees.expire_payload()  # la carte du compte
    return 200, {"serveur": rc.etat(compte)}


def usage():
    """Les jours de chaque compte (jetons/releve.py), celui où l'on est sur la machine, et l'heure du relevé."""
    resume = releve.lire()
    return {"releve": resume.get("releve"), "jour": time.strftime("%Y-%m-%d"), "jours": resume.get("jours") or {}}


def seuils():
    """Les seuils de dépense d'une tâche, et ce qu'ont coûté les tâches récentes, pour les choisir."""
    return {"ajustes": ajustes.dire("seuils"), "recentes": releve.recentes(releve.lire())}


def ajustables():
    return {"ajustes": ajustes.dire()}


def ajuster(data):
    """Règle ce que la page ajuste (socle/ajustes.py), et rend ces réglages tels qu'ils sont maintenant. ValueError : pourquoi pas."""
    ajustes.regler(data.get("valeurs"))
    lab.brancher()
    jumelage.brancher()
    navigateur.brancher()
    tester.brancher()
    gardees.expire_payload()
    return ajustables()


def les_projets():
    return {"projets": projets.lister(), "geste": projets.GESTE.dernier(), "ici": reglages.PREFIXE}


def changer_projet(data):
    """Ajoute ou retire un projet, dans une unité à part : None, ou pourquoi ce n'est pas parti."""
    if reglages.ESSAI or not reglages.INSTALLE:
        return "cette page est à l'essai : un projet s'ajoute depuis celle qui est installée"
    if projets.GESTE.en_cours():
        return "un projet est déjà en train de s'ajouter ou de se retirer"
    if data.get("retirer"):
        cible = str(data["retirer"])
        if cible not in [x["id"] for x in projets.lister() if x["retirable"]]:
            return "la page ne retire que les projets qu'elle a ajoutés"
        args = ["retirer", "--", cible]
    else:
        cible = str(data.get("github") or "").strip().removeprefix("https://github.com/").removesuffix(".git").strip("/")
        if not projets.DEPOT_RE.fullmatch(cible):
            return "un dépôt GitHub s'écrit « compte/depot »"
        args = ["ajouter", f"--nom={' '.join(str(data.get('nom') or '').split())[:40]}", "--", cible]
    projets.GESTE.noter("en_cours", cible)
    err = lancer.in_unit(f"{reglages.PREFIXE}-projet-{time.time_ns() // 1_000_000}", "projet", *args, tranche="system.slice")
    if err:
        projets.GESTE.noter("echec", cible, f"le geste n'est pas parti : {err}")
    return err


def outil():
    """La version de l'outil, toutes celles qui sont publiées et leurs nouveautés, ce qui tourne, et où en est la dernière mise à jour : la
    sienne (`geste`), ou la PR du projet qui fixe la version (`par_pr`). Tant qu'elle dure, la page revient toutes les trois secondes :
    GitHub n'est plus redemandé."""
    versions = None if miseajour.GESTE.en_cours() or maj_par_pr.GESTE.en_cours() else nouveaute.versions()
    return {**nouveaute.ici(), "versions": versions, "services": nouveaute.services(), "par_le_projet": bool(reglages.OUTIL_INSTALLE) and not reglages.OUTIL_AUTOMATIQUE,
            "automatique": reglages.OUTIL_AUTOMATIQUE, "installee": reglages.INSTALLE and not reglages.ESSAI,
            "geste": miseajour.GESTE.dernier(), "par_pr": maj_par_pr.constater(versions)}  # fmt: skip


def mettre_a_jour(data):
    """Lance la mise à jour vers la version que la page a montrée, dans une unité à part ; ou, si le dépôt du projet dit où elle est fixée,
    y prépare une PR. None, ou pourquoi ce n'est pas parti."""
    essai = maj_par_pr.a_l_essai()
    if essai:
        return essai
    if fixee.reglee():
        return maj_par_pr.preparer(data)
    if reglages.OUTIL_INSTALLE and not reglages.OUTIL_AUTOMATIQUE:
        return "la version est fixée par le dépôt du projet : c'est là qu'elle se change"
    if miseajour.GESTE.en_cours():
        return "une mise à jour est déjà en cours"
    vu, version = nouveaute.constater(frais=True), str(data.get("version") or "")
    if vu["etat"] != "nouvelle" or version != vu["plus_recente"]:
        nouveaute.oublier()
        return "ce n'est plus la dernière version : regarde de nouveau"
    miseajour.GESTE.noter("en_cours", version)
    err = lancer.in_unit(f"{miseajour.UNITE}-{time.time_ns() // 1_000_000}", "mettre-a-jour", version, tranche="system.slice")
    if err:
        miseajour.GESTE.noter("echec", version, f"elle n'est pas partie : {err}")
    return err
