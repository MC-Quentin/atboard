"""La mesure d'une page : demandée ici, faite par le navigateur du propriétaire, rendue une fois.

Une demande attend qu'un appareil la prenne : la sonde (lab/sonde.js) la lui propose, et rien ne part sans son accord. Le jeton naît à ce
moment-là, vaut le temps de la mesure et pour un seul relevé ; il n'en reste ici que l'empreinte. Une seule demande à la fois."""

import hashlib
import hmac
import re
import secrets
import time

from atboard.apercu import etat, ouverts
from atboard.lab import cibles, recevoir, releves
from atboard.lab.programme import Occupee
from atboard.socle import commun, reglages

VIE = 1800  # une demande que personne ne prend s'oublie
MARGE = 120  # au-delà de la durée prévue, passages refaits compris
ATTEND, EN_COURS, FINIE, ECHEC, ARRETEE, EXPIREE = "attend", "en_cours", "finie", "echec", "arretee", "expiree"
RAISONS = {"refus": (ARRETEE, "refusée sur l'appareil"), "arret": (ARRETEE, "arrêtée sur l'appareil"), "arriere_plan": (ECHEC, "l'app est passée en arrière-plan à chaque essai"),
           "geste": (ECHEC, "l'écran a été touché à chaque essai : « au repos » demande de ne toucher à rien"), "partie": (ARRETEE, "l'app a été fermée, rechargée ou quittée pendant la mesure"), "scenario": (ECHEC, "le scénario que joue l'app a échoué"), "erreur": (ECHEC, "la sonde a rencontré une erreur")}  # fmt: skip


class Refus(RuntimeError):
    """Ce que l'appareil demande n'est pas permis, ou plus."""


def _fichier():
    return releves.dossier() + "/mission.json"


def _tenir():
    return commun.verrou(releves.dossier(), ".mission")


def constater():
    """La dernière demande, telle qu'elle est maintenant ; vide s'il n'y en a pas eu."""
    dit = commun.lire_json(_fichier())
    if dit.get("etat") == ATTEND and time.time() > dit["expire"]:
        dit.update(etat=EXPIREE, erreur="personne n'a ouvert l'app à temps")
    if dit.get("etat") == EN_COURS and time.time() > dit["expire"]:
        dit.update(etat=ECHEC, erreur="l'appareil n'a pas rendu son relevé : app fermée, ou réseau perdu")
    return dit


def _ecrire(dit, **change):
    dit = {**dit, **change, "maj": time.time()}
    commun.ecrire_json(_fichier(), dit)
    return dit


def publique(dit):
    """La même, sans l'empreinte du jeton."""
    return {k: v for k, v in dit.items() if k != "jeton"}


def adresse(cible):
    """Où ouvrir l'app pour cette mesure."""
    return reglages.APP_SERVIE + (cible.chemin or "/")


def demander(cible, scenario, protocole, note=""):
    """La demande, neuve ou celle qui attend déjà la même chose. Occupee si une autre est en route."""
    with _tenir():
        dit = constater()
        if dit.get("etat") in (ATTEND, EN_COURS):
            if dit["etat"] == ATTEND and (dit["cible"], dit["scenario"], dit["protocole"], dit["note"]) == (cible.nom, scenario.nom, protocole, releves.etiquette(note)):
                return _ecrire(dit, expire=time.time() + VIE)
            raise Occupee(f"une mesure de page {'attend son appareil' if dit['etat'] == ATTEND else 'est en cours'} ({dit['cible']}, {dit['scenario']})")
        return _ecrire({}, id=secrets.token_hex(8), cible=cible.nom, scenario=scenario.nom, protocole=protocole, note=releves.etiquette(note), etat=ATTEND, passage=0,
                       demande=time.time(), expire=time.time() + VIE, jeton=None, vue="", version=None, releve=None, erreur=None)  # fmt: skip


def proposer(page):
    """Ce que la sonde peut commencer sur cette page, ou None."""
    dit = constater()
    if dit.get("etat") != ATTEND:
        return None
    try:
        cible, scenario = cibles.choisir(dit["cible"], dit["scenario"])
    except RuntimeError:  # retirée des réglages depuis
        return None
    if cible.chemin and cible.chemin.rstrip("/") != page.rstrip("/"):
        return None
    return {"id": dit["id"], "cible": cible.titre, "scenario": scenario.nom, "titre": scenario.titre, "consigne": scenario.consigne, "sans_gestes": scenario.sans_gestes,
            "recharge": scenario.recharge, "protocole": dit["protocole"]}  # fmt: skip


def _version(vue):
    """{commit, modifie, vue} de ce que ce navigateur regarde, d'après nginx (`X-Atboard-Vue`) : l'app ne dit pas elle-même qui elle est."""
    if vue == "main":
        return {**releves.commit_de(reglages.MAIN), "vue": "main"}
    voulue = vue.removeprefix("apercu.")
    servis = [*ouverts.constater()["apercus"], etat.constater()]
    sha = next((x.get("sha") for x in servis if x.get("adresse") == voulue), None)
    return {"commit": sha if re.fullmatch(r"[0-9a-f]{40}", sha or "") else None, "modifie": False, "vue": "apercu"}


def _empreinte(jeton):
    return hashlib.sha256(jeton.encode()).hexdigest()


def prendre(ident, vue):
    """Le jeton de cette mesure, donné une fois, à l'appareil qui la commence."""
    version = _version(vue)
    with _tenir():
        dit = constater()
        if dit.get("etat") != ATTEND or not hmac.compare_digest(str(dit["id"]), str(ident)):
            raise Refus("cette mesure n'attend plus")
        p, jeton = dit["protocole"], secrets.token_urlsafe(24)
        prevue = p["chauffe"] + (p["passages"] + recevoir.REFAITS_MAX) * (p["duree"] + 2)
        _ecrire(dit, etat=EN_COURS, jeton=_empreinte(jeton), vue=vue, version=version, expire=time.time() + prevue + MARGE, debut=time.time())
        return jeton


def _verifier(dit, jeton, vue):
    if dit.get("etat") != EN_COURS or not dit.get("jeton") or not hmac.compare_digest(dit["jeton"], _empreinte(str(jeton))) or dit["vue"] != vue:
        raise Refus("cette mesure est finie, ou n'est pas à cet appareil")


def avancer(jeton, vue, passage):
    """L'appareil en est à ce passage. Refus si la mesure a été arrêtée depuis : il s'arrête aussi."""
    with _tenir():
        dit = constater()
        _verifier(dit, jeton, vue)
        if type(passage) is int and 0 <= passage <= dit["protocole"]["passages"]:
            _ecrire(dit, passage=passage)


def rendre(jeton, vue, envoi):
    """Le relevé, refait clé par clé et rangé. Le jeton est usé quoi qu'il en sorte."""
    with _tenir():
        dit = constater()
        _verifier(dit, jeton, vue)
        dit = _ecrire(dit, jeton=None)
        try:
            cible, scenario = cibles.choisir(dit["cible"], dit["scenario"])
            refait = recevoir.refaire(envoi, scenario, dit["protocole"])
        except (ValueError, RuntimeError) as exc:
            _ecrire(dit, etat=ECHEC, erreur=f"relevé refusé : {exc}")
            raise Refus("relevé refusé") from None
        releve = releves.ranger(releves.construire(cible, scenario, dit["protocole"], quand=dit["debut"], version=dit["version"], note=dit["note"], **refait))
        _ecrire(dit, etat=FINIE, releve=releve["id"])
        return releve


def renoncer(vue, raison, ident="", jeton=""):
    """L'appareil ne fera pas cette mesure : refusée avant de commencer (`ident`), ou coupée en route (`jeton`)."""
    etat_final, erreur = RAISONS.get(raison, RAISONS["erreur"])
    with _tenir():
        dit = constater()
        if jeton:
            _verifier(dit, jeton, vue)
        elif dit.get("etat") != ATTEND or not hmac.compare_digest(str(dit["id"]), str(ident)):
            raise Refus("cette mesure n'attend plus")
        _ecrire(dit, etat=etat_final, erreur=erreur, jeton=None)


def arreter():
    """Coupe la demande ou la mesure en cours ; faux s'il n'y en a pas. L'appareil l'apprend au passage suivant, et son relevé ne vaut plus."""
    with _tenir():
        dit = constater()
        if dit.get("etat") not in (ATTEND, EN_COURS):
            return False
        _ecrire(dit, etat=ARRETEE, erreur="arrêtée", jeton=None)
        return True
