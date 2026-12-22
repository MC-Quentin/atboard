"""Ce que la page règle : les comptes des connecteurs, les projets, et ce qu'elle dit de l'outil lui-même.

Un compte ajouté ici est un nom, un sigle et un DOSSIER que le service choisit (jamais la page) : son propriétaire le connecte
ensuite, par le programme officiel (connexions.py). Tout tient dans un fichier de l'installation qui a la page
(`reglages.COMPTES_POSES`) ; aucun identifiant n'y entre. Les réglages écrits à la main ne sont jamais modifiés : un nom ou un
sigle changé ici passe devant le leur (socle/connecteurs.py)."""

import os
import re
import threading
import time

from atboard.jetons import releve
from atboard.outil import nouveaute, projets
from atboard.socle import commun, comptes, connecteurs, reglages, systeme
from atboard.versions import connexions, gardees, lancer, quotas

COMPTES_MAX = 24
_verrou = threading.Lock()


def _poses():
    lu = commun.lire_json(reglages.COMPTES_POSES)
    return {"comptes": dict(lu.get("comptes") or {}), "retouches": dict(lu.get("retouches") or {})}


def _garder(poses):
    commun.ecrire_json(reglages.COMPTES_POSES, poses)
    reglages.rafraichir()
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


def _identifiant(sigle, poses):
    """Ce qui le nomme dans les réglages et les fiches des tâches : tiré du sigle, et gardé quand le sigle change."""
    pris = {*reglages.COMPTES, *poses["comptes"], connecteurs.CODEX, connecteurs.GITHUB}
    base = re.sub(r"[^a-z0-9]", "", sigle.lower().encode("ascii", "ignore").decode())
    base = base if re.match(r"[a-z]", base) else f"c{base}"
    return next(i for n in range(1, 1000) if (i := base if n == 1 else f"{base}{n}") not in pris)


def regler_compte(data):
    """Ajoute un compte (sans `id`) ou renomme celui-là. Rend son identifiant ; ValueError : pourquoi pas."""
    if not reglages.COMPTES_POSES:
        raise ValueError("cette installation ne garde pas de comptes ajoutés depuis la page")
    with _verrou:
        reglages.rafraichir()
        poses, ident = _poses(), str(data.get("id") or "")
        if ident and ident not in comptes.tous():
            raise ValueError("compte inconnu")
        nom, sigle = _nom_et_sigle(data, ident or None)
        if ident:
            poses["retouches"][comptes.dossier(ident)] = {"nom": nom, "sigle": sigle}
        else:
            voulu = data.get("connecteur")
            if voulu not in connecteurs.CONNECTEURS:
                raise ValueError("connecteur inconnu")
            if len(reglages.COMPTES) >= COMPTES_MAX:
                raise ValueError(f"{COMPTES_MAX} comptes au plus")
            ident = _identifiant(sigle, poses)
            siens = [c.dossier for c in reglages.COMPTES.values() if c.connecteur == voulu]
            if voulu == connecteurs.CHATGPT and not reglages.CODEX_ACTIF:  # le dossier de `[codex]`, que les réglages laissent de côté
                siens.append(f"{reglages.DOMICILE}/{connecteurs.CONNECTEURS[voulu].natif}")
            dossier = connecteurs.dossier_neuf(voulu, ident, reglages.DOMICILE, siens)
            os.makedirs(dossier, mode=0o700, exist_ok=True)  # Codex refuse un dossier qui n'existe pas
            poses["retouches"].pop(dossier, None)
            poses["comptes"][ident] = {"connecteur": voulu, "dossier": dossier, "nom": nom, "sigle": sigle}
        _garder(poses)
        connexions.oublier(ident)
    return ident


def retirer_compte(ident):
    """Il quitte la page ; son dossier reste, connecté comme il l'était. ValueError : pourquoi pas."""
    with _verrou:
        reglages.rafraichir()
        poses = _poses()
        if ident not in poses["comptes"]:
            raise ValueError("ce compte est réglé par le fichier de l'installation : la page ne le retire pas" if ident in comptes.tous() else "compte inconnu")
        if any(compte == ident for _, compte, _ in systeme.processes()[0]):
            raise ValueError("un agent travaille avec ce compte : ferme sa conversation d'abord")
        dossier = poses["comptes"].pop(ident).get("dossier")
        poses["retouches"].pop(dossier, None)
        _garder(poses)
        connexions.oublier(ident)


def usage():
    """Les jours de chaque compte (jetons/releve.py), celui où l'on est sur la machine, et l'heure du relevé."""
    resume = releve.lire()
    return {"releve": resume.get("releve"), "jour": time.strftime("%Y-%m-%d"), "jours": resume.get("jours") or {}}


def les_projets():
    return {"projets": projets.lister(), "geste": projets.en_cours(), "ici": reglages.PREFIXE}


def changer_projet(data):
    """Ajoute ou retire un projet, dans une unité à part : None, ou pourquoi ce n'est pas parti."""
    if reglages.ESSAI or not reglages.INSTALLE:
        return "cette page est à l'essai : un projet s'ajoute depuis celle qui est installée"
    vu = projets.en_cours()
    if vu and vu["etat"] == "en_cours":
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
    projets.noter("en_cours", cible)
    err = lancer.in_unit(f"{reglages.PREFIXE}-projet-{time.time_ns() // 1_000_000}", "projet", *args, tranche="system.slice")
    if err:
        projets.noter("echec", cible, f"le geste n'est pas parti : {err}")
    return err


def outil():
    """La version de l'outil, et ce qui tourne."""
    return {**nouveaute.constater(), "services": nouveaute.services(), "par_le_projet": bool(reglages.OUTIL_INSTALLE)}
