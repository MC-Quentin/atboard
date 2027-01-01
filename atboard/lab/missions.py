"""Les mesures d'une page : demandées ici, faites par le navigateur du propriétaire, rendues une fois. Elles font la queue.

Une demande joue une ou plusieurs étapes (un scénario chacune) sur une version. Elle attend qu'un appareil la prenne : la sonde
(lab/sonde.js) la lui propose, et rien ne part sans l'accord du propriétaire. Celle qui vise une version (lab/visee.py) ne se propose qu'au
navigateur qui la regarde. Un jeton naît à chaque étape, vaut le temps de cette étape et pour un seul relevé ; il n'en reste ici que
l'empreinte. Une seule mesure à la fois. Celle d'une tâche arrêtée, ou d'un commit remplacé, sort de la file.

Une session en direct (lab/sessions.py) est une demande comme une autre, sans durée prévue : elle arrive par morceaux, et finit quand celui qui se
sert de l'app le dit."""

import contextlib
import hashlib
import hmac
import secrets
import time

from atboard.lab import accord, cibles, profils, recevoir, recevoir_profil, releves, sessions, visee
from atboard.socle import commun, reglages

VIE, VIE_TACHE = 1800, 86400  # une demande que personne ne prend s'oublie ; celle d'une tâche part avant, avec elle ou avec son commit
MARGE = 120  # au-delà de la durée prévue, passages refaits compris
SILENCE, FERMETURE = 300, 20  # s sans nouvelles d'une session avant de la tenir pour finie ; ce qu'on laisse à l'app pour en rendre la fin
PREVUE = 300  # s : ce qu'on dit d'une session qui attend, faute de savoir
GARDEES = 60  # les finies : leurs passages se reprennent (lab/suite.py)
ATTEND, EN_COURS, FINIE, ECHEC, ARRETEE, EXPIREE = "attend", "en_cours", "finie", "echec", "arretee", "expiree"
ACTIFS = (ATTEND, EN_COURS)
RAISONS = {"refus": (ARRETEE, "refusée sur l'appareil"), "arret": (ARRETEE, "arrêtée sur l'appareil"), "arriere_plan": (ECHEC, "l'app est passée en arrière-plan à chaque essai"),
           "geste": (ECHEC, "l'écran a été touché à chaque essai : « au repos » demande de ne toucher à rien"), "partie": (ARRETEE, "l'app a été fermée, rechargée ou quittée pendant la mesure"), "scenario": (ECHEC, "le scénario que joue l'app a échoué"),
           "sans_joueur": (ECHEC, "cette version de l'app ne joue pas ce scénario"), "profileur": (ECHEC, "la sonde n'a pas pu charger de quoi profiler"), "erreur": (ECHEC, "la sonde a rencontré une erreur")}  # fmt: skip


class Refus(RuntimeError):
    """Ce que l'appareil demande n'est pas permis, ou plus."""


# ── La file ────────────────────────────────────────────────────────────────────────────────────


def _fichier(finies=False):
    """Celles qui vivent se réécrivent à chaque nouvelle de l'appareil, toutes les quelques secondes ; les finies, à part, quand l'une finit."""
    return releves.dossier() + ("/demandes-finies.json" if finies else "/demandes.json")


def _lues(finies=False):
    return commun.lire_json(_fichier(finies)).get("demandes") or []


def _actuelle(d, frais=False):
    """Cette demande telle qu'elle est maintenant."""
    if d["etat"] == ATTEND:
        if time.time() > d["expire"]:
            return {**d, "etat": EXPIREE, "erreur": "personne n'a ouvert l'app à temps"}
        if d["vise"] and (raison := visee.perimee(d["vise"], d["demande"], frais)):
            return {**d, "etat": ECHEC if raison.startswith("son aperçu") else ARRETEE, "erreur": raison}
    if d["etat"] == EN_COURS and time.time() > d["expire"] and d.get("sessions"):
        return {**d, "etat": FINIE}  # l'app s'est fermée : ce qu'elle avait envoyé est gardé
    if d["etat"] == EN_COURS and time.time() > d["expire"]:
        return {**d, "etat": ECHEC, "erreur": "l'appareil n'a pas rendu son relevé : app fermée, ou réseau perdu"}
    return d


def toutes():
    """Les demandes, dans l'ordre où elles ont été faites : celles qui attendent, celle qui se mesure, les dernières finies."""
    vues = {d["id"]: d for d in (*_lues(), *_lues(finies=True))}  # coupé entre les deux écritures, l'une est dans les deux fichiers
    return [_actuelle(d) for d in sorted(vues.values(), key=lambda d: d["demande"])]


@contextlib.contextmanager
def _tenir():
    """La file, à changer d'un seul tenant."""
    with commun.verrou(releves.dossier(), ".demandes"):
        file = toutes()
        yield file
        finies = sorted((d for d in file if d["etat"] not in ACTIFS), key=lambda d: d["maj"])[-GARDEES:]
        for dites, a_part in ((finies, True), ([d for d in file if d["etat"] in ACTIFS], False)):
            if dites != _lues(a_part):
                commun.ecrire_json(_fichier(a_part), {"demandes": dites})


def _changer(d, **change):
    d.update(change, maj=time.time())
    return d


def actives(file=None):
    """Celle qui se mesure, puis celles qui attendent, dans l'ordre."""
    return sorted((d for d in (toutes() if file is None else file) if d["etat"] in ACTIFS), key=lambda d: d["etat"] != EN_COURS)


def trouver(ident, file=None):
    return next((d for d in (toutes() if file is None else file) if hmac.compare_digest(d["id"].encode(), str(ident).encode())), None)


def rang(ident):
    """La place de cette demande : 1, c'est son tour. 0 : elle n'attend plus."""
    return next((k for k, d in enumerate(actives(), 1) if d["id"] == ident), 0)


def courante(file=None):
    """Celle qui se mesure, sinon la première qui attend, sinon la dernière finie ; {} s'il n'y en a jamais eu."""
    file = toutes() if file is None else file
    return next(iter(actives(file)), None) or max(file, key=lambda d: d["maj"], default={})


def publique(d):
    """La même, sans l'empreinte du jeton ni les dossiers des tâches. `scenario` et `protocole` : ceux de l'étape où elle en est."""
    if not d:
        return {}
    vise = d["vise"] and {"vue": d["vise"]["vue"], "commit": d["vise"]["commit"], "taches": [t["nom"] for t in d["vise"]["taches"]]}
    session = d.get("session") and {k: x for k, x in d["session"].items() if k != "accord"}
    return {**{k: x for k, x in d.items() if k not in ("jeton", "vue")}, **d["etapes"][d["etape"]], "session": session, "session_rendue": (d.get("sessions") or [None])[-1], "vise": vise, "releve": (d["releves"] or [None])[-1], "profil": bool(d.get("profil")), "profil_rendu": (d.get("profils") or [None])[-1]}


def adresse(cible):
    """Où ouvrir l'app pour une mesure qui ne vise aucune version."""
    return reglages.APP_SERVIE + (cible.chemin or "/")


def page_du_lab(suite=False):
    """La page d'Atboard, ouverte sur la file ; `suite` : elle mène d'elle-même cet appareil, s'il est prêt, à la version suivante."""
    return f"{reglages.ORIGIN}{reglages.ADRESSE_PAGE.removeprefix(reglages.ORIGINE_PAGE) or '/'}#lab{'=suite' if suite else ''}"


def _cle(d):
    return d["cible"], d["etapes"], d["suite"], d["note"], bool(d.get("profil")), (d.get("session") or {}).get("consignes"), d["vise"] and (d["vise"]["vue"], d["vise"]["commit"])


def demander(cible, etapes, vise=None, note="", suite=False, avec="", profil=False, consignes=None):
    """La demande, neuve ou celle qui attend déjà la même chose. `etapes` : [{"scenario", "protocole"}] ; `vise` : lab/visee.py ; `avec` : l'appareil
    qui a mesuré l'autre version, quand les deux se compareront ; `profil` : dire où part le temps (lab/profils.py), au lieu de mesurer ; `consignes` : une
    session en direct, et ce qu'on y demande (une liste, vide pour un usage libre)."""
    neuve = {"id": secrets.token_hex(8), "cible": cible.nom, "etapes": etapes, "suite": suite, "note": releves.etiquette(note), "vise": vise, "avec": avec, "etat": ATTEND, "etape": 0, "passage": 0,
             "demande": time.time(), "expire": time.time() + (VIE_TACHE if vise else VIE), "jeton": None, "vue": "", "version": None, "releves": [], "manques": [], "erreur": None, "profil": profil, "profils": []}  # fmt: skip
    if consignes is not None:
        neuve |= {"session": {"consignes": consignes, "accord": None, "etape": 0, "moments": 0, "duree": 0, "cachee": False, "finir": False}, "sessions": []}
    neuve["secondes"] = PREVUE if consignes is not None else sum(cibles.secondes(cibles.choisir(cible.nom, e["scenario"])[1], e["protocole"]) for e in etapes)
    with _tenir() as file:
        for d in actives(file):
            if _cle(d) == _cle(neuve):
                if vise:  # main demandée par deux tâches : une seule mesure, qui attend tant que l'une des deux est là
                    connues = {t["chemin"] for t in vise["taches"]}
                    d["vise"]["taches"] = [t for t in d["vise"]["taches"] if t["chemin"] not in connues] + vise["taches"]
                return dict(_changer(d, avec=avec or d["avec"], **({"expire": neuve["expire"]} if d["etat"] == ATTEND else {})))
        file.append(_changer(neuve))
        return dict(neuve)


# ── Avec l'appareil ────────────────────────────────────────────────────────────────────────────


def _etape(cible, e, profil=False):
    """Une étape, telle que la sonde la joue ; None si son scénario n'est plus déclaré."""
    if e["scenario"] == sessions.SCENARIO:
        return {**e, "titre": sessions.TITRE, "consigne": "", "sans_gestes": False, "recharge": False}
    try:
        s = cibles.choisir(cible, e["scenario"])[1]
    except RuntimeError:
        return None
    return {"scenario": s.nom, "titre": f"Où part le temps, {s.titre.lower()}" if profil else s.titre, "consigne": s.consigne, "sans_gestes": s.sans_gestes, "recharge": s.recharge, "protocole": e["protocole"]}


def _jouable(d):
    """(cible, étapes) d'une demande, ou None si les réglages ne les déclarent plus."""
    cible, etapes = cibles.toutes().get(d["cible"]), [_etape(d["cible"], e, d.get("profil")) for e in d["etapes"]]
    return (cible, etapes) if cible and all(etapes) else None


def proposer(page, vue, neuve=False, profile=False, directe=False, cookies=None):
    """Ce que la sonde peut commencer sur cette page, ou None. `neuve` : elle sait enchaîner des étapes ; `profile` : elle sait profiler ;
    `directe` : tenir une session. Celle d'une page restée ouverte depuis une version d'avant ne reçoit que ce qu'elle sait jouer."""
    file = actives()
    if any(d["etat"] == EN_COURS for d in file):
        return None
    for d in file:
        if d.get("profil") and not profile or d.get("session") and not directe or not (jouable := _jouable(d)):
            continue
        cible, etapes = jouable
        if d.get("session"):
            if accord.vaut(cookies) and not accord.vaut_pour(cookies, d["session"]["accord"]):
                continue  # un appareil prêt enchaîne seul : une session, qui veut quelqu'un, y bloquerait la file
            etapes[0]["session"] = {"consignes": d["session"]["consignes"], "accord": accord.vaut_pour(cookies, d["session"]["accord"])}
        if d["vise"]:
            if neuve and visee.ici(d["vise"], vue):
                return {"id": d["id"], "cible": cible.titre, **etapes[0], "etapes": etapes, "suite": d["suite"], "chemin": cible.chemin or "/", "pour": visee.en_clair(d["vise"]), "secondes": d["secondes"], "profil": bool(d.get("profil"))}
        elif not cible.chemin or cible.chemin.rstrip("/") == page.rstrip("/"):
            return {"id": d["id"], "cible": cible.titre, **etapes[0], "profil": bool(d.get("profil"))}
    return None


def ailleurs(vue):
    """Une demande attend-elle une autre version que celle que ce navigateur regarde ?"""
    file = actives()
    return not any(d["etat"] == EN_COURS for d in file) and any(d["vise"] and not visee.ici(d["vise"], vue) and _jouable(d) for d in file)


def a_ouvrir(ident=""):
    """(demande, cible) que l'appareil peut aller mesurer : celle-ci, sinon la première qui attend une version. Refus s'il n'y en a pas."""
    file = actives()
    if any(d["etat"] == EN_COURS for d in file):
        raise Refus("une mesure est en cours")
    for d in file:
        if (d["id"] == ident if ident else d["vise"]) and (jouable := _jouable(d)):
            return d, jouable[0]
    raise Refus("cette mesure n'attend plus" if ident else "aucune mesure n'attend")


def _empreinte(jeton):
    return hashlib.sha256(jeton.encode()).hexdigest()


def _ouvrir_etape(d, k, vue):
    """Le jeton de cette étape, donné une fois à l'appareil qui la joue."""
    p, jeton = d["etapes"][k]["protocole"], secrets.token_urlsafe(24)
    prevue = p["chauffe"] + (p["passages"] + recevoir.REFAITS_MAX) * (p["duree"] + 2)
    _changer(d, etat=EN_COURS, etape=k, passage=0, jeton=_empreinte(jeton), vue=vue, version=visee.version(vue), expire=time.time() + prevue + MARGE, debut=time.time())
    return jeton


def prendre(ident, vue):
    with _tenir() as file:
        d = trouver(ident, file)
        if not d or _actuelle(d, frais=True)["etat"] != ATTEND:
            raise Refus("cette mesure n'attend plus")
        if any(x["etat"] == EN_COURS for x in file):
            raise Refus("une autre mesure est en cours")
        if d["vise"] and not visee.ici(d["vise"], vue):
            raise Refus("cette page ne montre pas la version à mesurer")
        jeton = _ouvrir_etape(d, 0, vue)
        if d["vise"] and d["vise"]["vue"] == visee.APERCU:
            visee.garder(d["vise"]["commit"], 2 * d["secondes"] + MARGE)
        return jeton


def _sienne(file, jeton, vue):
    """La mesure en cours, si ce jeton est le sien et que ce navigateur regarde toujours la même version."""
    d = next((x for x in file if x["etat"] == EN_COURS), None)
    if not d or not d["jeton"] or not hmac.compare_digest(d["jeton"], _empreinte(str(jeton))) or d["vue"] != vue:
        raise Refus("cette mesure est finie, ou n'est pas à cet appareil")
    return d


def avancer(jeton, vue, passage):
    """L'appareil en est à ce passage. Refus si la mesure a été arrêtée depuis : il s'arrête aussi."""
    with _tenir() as file:
        d = _sienne(file, jeton, vue)
        if type(passage) is int and 0 <= passage <= d["etapes"][d["etape"]]["protocole"]["passages"]:
            _changer(d, passage=passage)


def _continuer(d, vue, manque=""):
    """L'étape est finie, ou a manqué : le jeton de la suivante, ou None quand la demande est au bout."""
    if manque:
        d["manques"].append({"scenario": d["etapes"][d["etape"]]["scenario"], "raison": manque})
    if d["etape"] + 1 < len(d["etapes"]):
        return _ouvrir_etape(d, d["etape"] + 1, vue)
    _changer(d, jeton=None, **({"etat": FINIE} if d["releves"] or d.get("profils") else {"etat": ECHEC, "erreur": " ; ".join(dict.fromkeys(m["raison"] for m in d["manques"]))}))
    return None


def rendre(jeton, vue, envoi, profil=False):
    """(relevé ou profil, jeton de l'étape suivante) : il est refait clé par clé et rangé. Le jeton est usé quoi qu'il en sorte. Refus si la demande
    s'arrête là sans relevé."""
    with _tenir() as file:
        d = _sienne(file, jeton, vue)
        if d.get("session") or bool(d.get("profil")) != profil:
            raise Refus("ce n'est pas ce que cette mesure demande")
        e, releve, manque = d["etapes"][d["etape"]], None, ""
        try:
            cible, scenario = cibles.choisir(d["cible"], e["scenario"])
            refait = recevoir_profil.refaire(envoi, e["protocole"]) if profil else recevoir.refaire(envoi, scenario, e["protocole"])
        except (ValueError, RuntimeError) as exc:
            manque = f"relevé refusé : {exc}"
        if not manque and visee.version(vue)["commit"] != d["version"]["commit"]:  # main a avancé pendant qu'on la mesurait
            manque = "la version servie a changé pendant la mesure" if d["vise"] else ""
            refait["avertissements"].append("la version servie a changé pendant la mesure")
        if not manque and profil:
            releve = profils.ranger(profils.construire(cible.nom, scenario.nom, e["protocole"], genre=cible.genre, empreinte=cible.empreinte, quand=d["debut"], version=d["version"], note=d["note"], **refait))
            d["profils"].append(releve["id"])
        elif not manque:
            releve = releves.ranger(releves.construire(cible, scenario, e["protocole"], quand=d["debut"], version=d["version"], note=d["note"], **refait))
            d["releves"].append(releve["id"])
        suivant = _continuer(d, vue, manque)
        rate = d["etat"] == ECHEC
    if rate:
        raise Refus(manque)
    return releve, suivant


def consentir(ident):
    """Le cookie de l'appareil d'où le propriétaire ouvre cette session, depuis la page : elle y commencera sans rien redemander. Aucun autre ne l'a."""
    with _tenir() as file:
        d = trouver(ident, file)
        if not d or d["etat"] != ATTEND or not d.get("session"):
            return None
        cookie, d["session"]["accord"] = accord.pour_une(VIE)
        return cookie


def suivre(jeton, vue, envoi):
    """Un morceau de session : refait clé par clé, et rangé. Rend {"finir"} : elle a été arrêtée depuis la page, l'app en rend la fin ; et, à la fin,
    {"voir"} : où la lire. ValueError : ce morceau ne vaut rien, la session continue."""
    with _tenir() as file:
        empreinte = _empreinte(str(jeton))
        # Finie, elle reçoit encore ce qui était en route : une page qui se cache envoie tout d'un coup, dans n'importe quel ordre.
        d = next((x for x in file if x.get("session") and x["jeton"] and hmac.compare_digest(x["jeton"], empreinte) and x["vue"] == vue and time.time() <= x["expire"]), None)
        if not d or d["etat"] not in (EN_COURS, FINIE):
            raise Refus("cette session est finie, ou n'est pas à cet appareil")
        cible = cibles.toutes().get(d["cible"])
        if not cible:
            raise Refus("cette cible n'est plus déclarée")
        s, version = d["session"], visee.version(vue)
        rangee = sessions.ajouter((d["sessions"] or [None])[-1], envoi, cible=cible, consignes=s["consignes"], version=d["version"], change=version["commit"] != d["version"]["commit"], note=d["note"], quand=d["debut"])
        s.update(etape=rangee["etape"], moments=rangee["combien"], duree=rangee["duree"], cachee=envoi.get("cachee") is True)
        if rangee["combien"] or d["sessions"]:
            d["sessions"] = [rangee["id"]]
        fin = {"finir": True, "voir": f"{page_du_lab()}=session-{rangee['id']}" if d["sessions"] else None}
        if d["etat"] == FINIE:
            return fin
        if d["vise"] and d["vise"]["vue"] == visee.APERCU:
            visee.garder(d["vise"]["commit"], SILENCE)
        if rangee["fin"] or rangee["pleine"]:
            _changer(d, expire=time.time() + FERMETURE, **({"etat": FINIE} if d["sessions"] else {"etat": ECHEC, "erreur": "rien n'a été enregistré"}))
            return fin
        _changer(d, expire=min(d["expire"], time.time() + FERMETURE) if s["finir"] else time.time() + SILENCE)
        return {"finir": s["finir"]}


def renoncer(vue, raison, ident="", jeton=""):
    """L'appareil ne fera pas cette mesure : refusée avant de commencer (`ident`), ou coupée en route (`jeton`). Dans une suite, une étape qui
    n'a pas pu se mesurer n'arrête pas les autres : rend alors le jeton de la suivante."""
    etat_final, erreur = RAISONS.get(raison, RAISONS["erreur"])
    with _tenir() as file:
        if jeton:
            d = _sienne(file, jeton, vue)
            if d["suite"] and etat_final == ECHEC:
                return _continuer(d, vue, erreur)
        elif not (d := trouver(ident, file)) or d["etat"] != ATTEND:
            raise Refus("cette mesure n'attend plus")
        _changer(d, etat=etat_final, erreur=erreur, jeton=None)
        return None


def arreter(ident="", tache=""):
    """Coupe cette demande, celles d'une tâche, ou celle qui est en cours ; faux s'il n'y en a pas. L'appareil l'apprend au passage suivant, et
    son relevé ne vaut plus."""
    with _tenir() as file:
        vives = actives(file)
        siennes = lambda d: [t for t in (d["vise"] or {}).get("taches", ()) if t["nom"] == tache]  # noqa: E731
        visees = [d for d in vives if d["id"] == ident] if ident else [d for d in vives if siennes(d)] if tache else vives[:1]
        for d in visees:
            if tache and len(d["vise"]["taches"]) > 1:  # une autre tâche attend la même mesure de main
                d["vise"]["taches"] = [t for t in d["vise"]["taches"] if t["nom"] != tache]
            elif d["etat"] == EN_COURS and d.get("sessions"):  # rien de ce qui est enregistré ne se perd : l'app l'apprend au morceau suivant, et rend la fin
                d["session"]["finir"] = True
                _changer(d, **({"etat": FINIE} if d["session"]["cachee"] else {"expire": time.time() + FERMETURE}))
            else:
                _changer(d, etat=ARRETEE, erreur="arrêtée", jeton=None)
        return bool(visees)
