"""Les adresses du Lab. Rien n'en existe tant que `[lab] actif` est faux : le service de la page n'importe ce fichier qu'allumé.

  À l'adresse de l'app (`origine="app"` : la session, l'origine de l'app, le passage par nginx) ; au propriétaire seul :
    GET  /__vue/lab/sonde.js        la sonde ; vide pour un autre compte
    GET  /__vue/lab/mission?page=&suite=1   la mesure qui attend un appareil sur la version qu'il regarde, ou null ; jusqu'à quand il est prêt à
                                    mesurer ; où aller si une demande attend une autre version
    POST /__vue/lab/prendre         {"id"} : cet appareil la commence ; rend son jeton
    POST /__vue/lab/etape           {"jeton", "passage"} : où il en est ; 409 si elle a été arrêtée
    GET  /__vue/lab/mesure.js, direct.js, profileur.js, fil.js, appareil.js    ce qu'elle charge quand une mesure commence, et pas avant
    GET  /__vue/lab/ouvrier.js      de quoi nommer ce que fait un worker de l'app : il le charge lui-même
    POST /__vue/lab/profil          {"jeton", …} : comme `releve`, pour un profil (lab/recevoir_profil.py)
    POST /__vue/lab/releve          {"jeton", …} : le relevé, une fois ; rend le jeton de l'étape suivante d'une suite, ou null
    POST /__vue/lab/renoncer        {"id" ou "jeton", "raison"} : de même
    POST /__vue/lab/fini            {} : cet appareil n'est plus prêt à mesurer. Il ne peut pas le devenir d'ici
  À l'adresse de la page (`origine="page"` : la session ; en écriture, l'origine et le propriétaire) ; au propriétaire seul, lecture comprise :
    GET  /__versions/lab/etat       les cibles, les scénarios, ce qui est en cours, les derniers relevés
    GET  /__versions/lab/suivi      ce qui est en cours, et rien d'autre
    GET  /__versions/lab/demandes   la file des pages, et si cet appareil est prêt à mesurer
    GET  /__versions/lab/releve/<relevé>            un relevé, ce qu'il dit, son écart avec sa référence, et ceux d'avant lui
    GET  /__versions/lab/comparer/<avant>/<après>
    POST /__versions/lab/mesurer    {"cible", "scenario"} : des noms déclarés, jamais une commande
    POST /__versions/lab/arreter    {"id"} : cette demande ; sans lui, la mesure en cours
    POST /__versions/lab/pret       {"arreter"} : cet appareil est prêt à mesurer, pour la durée des réglages ; ou il ne l'est plus
    POST /__versions/lab/ouvrir     {"id"} : ce navigateur regarde la version de cette demande (sans `id`, de la première) ; 202 tant qu'elle se prépare
    POST /__versions/lab/reference  {"releve", "retirer"}
    POST /__versions/lab/effacer    {"releve"}
    POST /__versions/lab/vider      {"tout"} : ce qui a plus de trente jours, ou tout ; jamais une référence
  Les profils ont les leurs : lab/routes_profil.py ; les sessions en direct aussi : lab/routes_session.py.
"""

import json
import os
import urllib.parse

from atboard.lab import accord, cibles, comparer, menage, metriques, missions, profils, programme, recevoir, recevoir_profil, releves, routes_profil, routes_session, sessions, visee
from atboard.lab.metriques import PAGE
from atboard.socle import modules, reglages

APP, ICI = "/__vue/lab/", "/__versions/lab/"
ICI_MEME = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = ("sonde.js", "mesure.js", "fil.js", "profileur.js", "ouvrier.js", "direct.js", "appareil.js")
RESERVE = (403, {"erreur": "réservé au compte du propriétaire"})
INCONNU = (404, {"erreur": "inconnu"})
MONTRES, SERIE = 60, 20  # les relevés de la liste ; ceux d'une courbe
_lancer = _choisir = _preparer = None  # versions/ : le Lab ne dépend pas du service qui le sert


def brancher(lancer, choisir=None, preparer=None):
    """`lancer(unité, *arguments)` : lance la commande de l'outil dans une unité à elle, et rend l'erreur ou None. `choisir(sha)` : (cookie, erreur)
    pour que ce navigateur regarde l'aperçu de ce commit ; `preparer(sha)` : (sha, erreur). Les deux sont ceux de « Voir » (versions/apercus.py)."""
    global _lancer, _choisir, _preparer
    _lancer, _choisir, _preparer = lancer, choisir, preparer
    for methode, app, ici in (("GET", app_lire, lire), ("POST", app_ecrire, ecrire)):
        modules.route(methode, APP, app, origine="app")
        modules.route(methode, ICI, ici)
    modules.route("POST", routes_profil.ENVOI, routes_profil.recevoir)


# ── Depuis l'app ───────────────────────────────────────────────────────────────────────────────


def app_lire(handler, adresse):
    quoi = adresse[len(APP):]
    if quoi in SCRIPTS:
        texte = ""
        if handler.proprietaire:
            with open(f"{ICI_MEME}/{quoi}", encoding="utf-8") as f:
                texte = f.read()
        return handler.send(200, texte, "text/javascript; charset=utf-8")
    if quoi == "mission":
        dit = urllib.parse.parse_qs(handler.path.partition("?")[2])
        page, neuve = (dit.get("page") or ["/"])[0][:400], "suite" in dit
        if not handler.proprietaire:
            return handler.send(200, {"mission": None})
        mission = missions.proposer(page, handler.vue, neuve, "profil" in dit, "session" in dit, handler.headers.get("Cookie"))
        if not neuve:  # la sonde d'une version d'avant, dans une page restée ouverte
            return handler.send(200, {"mission": mission})
        ailleurs = missions.page_du_lab(suite=True) if not mission and missions.ailleurs(handler.vue) else None
        return handler.send(200, {"mission": mission, "pret": accord.vaut(handler.headers.get("Cookie")), "ailleurs": ailleurs})
    return handler.send(*INCONNU)


def _corps(handler, limite=4096):
    """L'objet JSON reçu, ou None : la réponse est déjà partie."""
    corps = handler.read_body(limite)
    if corps is None:
        return None
    try:
        data = json.loads(corps or b"{}", parse_constant=lambda _: None)  # NaN et l'infini ne sont pas du JSON
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        handler.send(400, {"erreur": "json"})
        return None
    return data


def app_ecrire(handler, adresse):
    if not handler.proprietaire:
        return handler.send(*RESERVE)
    quoi = adresse[len(APP):]
    data = _corps(handler, {"profil": recevoir_profil.OCTETS_ENVOI, "direct": routes_session.OCTETS_ENVOI}.get(quoi, recevoir.OCTETS_ENVOI))
    if data is None:
        return None
    mot = lambda cle: str(data.get(cle) or "")[:80]  # noqa: E731
    try:
        if quoi == "prendre":
            return handler.send(200, {"jeton": missions.prendre(mot("id"), handler.vue)})
        if quoi == "etape":
            missions.avancer(mot("jeton"), handler.vue, data.get("passage"))
            return handler.send(200, {"continuer": True})
        if quoi == "direct":
            return routes_session.recevoir(handler, mot("jeton"), data)
        if quoi in ("releve", "profil"):
            releve, suivant = missions.rendre(mot("jeton"), handler.vue, data, profil=quoi == "profil")
            return handler.send(200, {"releve": releve and releve["id"], "suivant": suivant})
        if quoi == "renoncer":
            suivant = missions.renoncer(handler.vue, mot("raison"), mot("id"), mot("jeton"))
            if mot("raison") in ("refus", "arret"):  # il a dit non : la demande suivante ne part pas toute seule
                _plus_pret(handler)
            return handler.send(200, {"etat": "fini", "suivant": suivant})
        if quoi == "fini":
            _plus_pret(handler)
            return handler.send(200, {"etat": "fini"})
    except missions.Refus as exc:
        return handler.send(409, {"erreur": str(exc)})
    return handler.send(*INCONNU)


def _plus_pret(handler):
    if accord.vaut(handler.headers.get("Cookie")):
        accord.reprendre()


# ── Depuis la page ─────────────────────────────────────────────────────────────────────────────


def demandes(handler):
    """La file, et ce que cet appareil a accordé. `autre` : un autre appareil est prêt."""
    file = [{**missions.publique(d), "rang": k, "apercu": visee.apercu(d["vise"]["commit"])["etat"] if d["vise"] and d["vise"]["vue"] == visee.APERCU else None} for k, d in enumerate(missions.actives(), 1)]
    pret, tenu = accord.vaut(handler.headers.get("Cookie")), accord.constater()
    return {"demandes": file, "pret": pret, "autre": bool(tenu and not pret), "minutes": accord.minutes()}


def suivi():
    return {"machine": programme.constater(), "mission": missions.publique(missions.courante())}


def resume(releve):
    """Un relevé dans la liste : ce qu'il est, et combien de ses mesures sont à surveiller."""
    dit = comparer.synthese(releve)
    return {**{k: releve[k] for k in ("id", "t", "cible", "genre", "scenario", "etiquette", "version", "protocole")}, "appareil": releve["conditions"].get("appareil"),
            "nom": releve["conditions"].get("nom"), "va": len(dit["va"]), "surveiller": len(dit["surveiller"])}  # fmt: skip


def etat(agent=""):
    connues, connus = cibles.toutes(), cibles.scenarios()
    return {
        "cibles": [{"nom": c.nom, "titre": c.titre, "genre": c.genre, "scenarios": list(cibles.scenarios(c.genre)), "ouvrir": missions.adresse(c) if c.genre == PAGE else ""} for c in connues.values()],
        "scenarios": {s.nom: {"titre": s.titre, "consigne": s.consigne, "protocole": cibles.protocole(s)} for s in connus.values()},
        "releves": [resume(r) for r in releves.liste(combien=MONTRES)], "references": releves.references(), "profils": profils.liste(), "sessions": sessions.liste(), "place": menage.place(),
        "prevoir": {c.nom: sessions.prevoir(agent, c.nom) for c in connues.values() if c.genre == PAGE}, **suivi(),
    }  # fmt: skip


def _dire(nom, ligne, *valeurs):
    """Ces valeurs telles qu'elles se lisent : la page les montre, elle ne les arrondit pas à sa façon."""
    decimales = metriques.du_releve(nom, ligne).decimales
    return [metriques.dire(x, ligne["unite"], decimales) for x in valeurs]


def ecart(avant, apres):
    dit = comparer.comparer(avant, apres)
    for ligne in dit["lignes"]:
        ligne["dits"] = _dire(ligne["mesure"], ligne, ligne["avant"], ligne["apres"])
    return dit


def detail(releve):
    contre = releves.reference_de(releve)
    serie = [r for r in releves.liste(releve["cible"]) if releves.cle(r) == releves.cle(releve) and not comparer.obstacles(r, releve)][:SERIE]
    return {
        "releve": releve, "synthese": comparer.synthese(releve), "comparaison": ecart(contre, releve) if contre else None,
        "dits": {nom: _dire(nom, m, m["valeur"], m["min"], m["max"]) for nom, m in releve["mesures"].items()},
        "titres_absents": {nom: m.titre if (m := metriques.de(nom)) else nom for nom in releve["absents"]},
        "reference": releves.references().get(releves.cle(releve)) == releve["id"],
        "serie": [{"id": r["id"], "t": r["t"], "etiquette": r["etiquette"], "commit": r["version"]["commit"], "valeurs": {nom: [m["valeur"], *_dire(nom, m, m["valeur"])] for nom, m in r["mesures"].items()}} for r in reversed(serie)],
    }  # fmt: skip


def lire(handler, adresse):
    if not handler.proprietaire:
        return handler.send(*RESERVE)
    quoi = adresse[len(ICI):]
    if quoi == "demandes":
        return handler.send(200, demandes(handler))
    if quoi.startswith("session/"):
        return routes_session.lire(handler, quoi)
    if quoi.startswith("profil"):
        return routes_profil.lire(handler, quoi)
    if quoi in ("etat", "suivi"):
        return handler.send(200, {**(etat(handler.headers.get("User-Agent")) if quoi == "etat" else suivi()), **demandes(handler)})
    genre, *noms = quoi.split("/")
    try:
        if genre == "releve" and len(noms) == 1:
            return handler.send(200, detail(releves.trouver(noms[0])))
        if genre == "comparer" and len(noms) == 2:
            avant, apres = map(releves.trouver, noms)
            return handler.send(200, {"comparaison": ecart(avant, apres)})
    except RuntimeError as exc:
        return handler.send(404, {"erreur": str(exc)})
    return handler.send(*INCONNU)


def demarrer(nom, voulu, profil=False):
    """Une page : la demande attend son appareil. Un programme : la mesure part dans son unité, et la page suit."""
    cible, scenario = cibles.choisir(nom, voulu)
    protocole = cibles.protocole(scenario)
    if cible.genre == PAGE:
        return {"mission": missions.publique(missions.demander(cible, [{"scenario": scenario.nom, "protocole": protocole}], profil=profil)), "ouvrir": missions.adresse(cible)}
    programme.annoncer(cible, scenario, protocole, profil)
    if erreur := _lancer(f"{reglages.PREFIXE}-lab", "lab", *(("profil", "faire") if profil else ("mesurer",)), cible.nom, "--scenario", scenario.nom):
        programme.rater(erreur)
        raise RuntimeError(erreur)
    return {"machine": programme.constater()}


def ouvrir(handler, ident):
    """Mène ce navigateur à la version d'une demande, comme « Voir » : le même choix, les mêmes limites. Rien d'autre qu'une demande de la file
    ne s'ouvre d'ici."""
    d, cible = missions.a_ouvrir(ident)
    accorde = missions.consentir(d["id"]) if d.get("session") else None  # « Ouvrir », ici, c'est dire oui à cette session
    cookies = lambda *l: {"Set-Cookie": tuple(c for c in (*l, accorde) if c)}  # noqa: E731
    if not d["vise"]:
        return handler.send(200, {"id": d["id"], "ouvrir": missions.adresse(cible)}, extra=cookies())
    if d["vise"]["vue"] == visee.MAIN:
        return handler.send(200, {"id": d["id"], "ouvrir": f"{reglages.APP_SERVIE}/__vue/main"}, extra=cookies())
    commit = d["vise"]["commit"]
    vu = visee.apercu(commit)
    if vu["etat"] == "pret":
        cookie, erreur = _choisir(commit)
        if erreur:
            raise RuntimeError(erreur)
        return handler.send(200, {"id": d["id"], "ouvrir": missions.adresse(cible)}, extra=cookies(cookie))
    if vu["etat"] != "preparation":
        _, erreur = _preparer(commit)
        if erreur:
            raise RuntimeError(f"l'aperçu ne se prépare pas : {erreur}")
    return handler.send(202, {"id": d["id"], "etat": "preparation", "etape": vu.get("etape") or ""})


def ecrire(handler, adresse):
    data = _corps(handler)
    if data is None:
        return None
    quoi, mot = adresse[len(ICI):], lambda cle: str(data.get(cle) or "")[:80]
    try:
        if quoi == "mesurer":
            return handler.send(202, demarrer(mot("cible"), mot("scenario")))
        if quoi == "profiler":
            return handler.send(202, demarrer(mot("cible"), mot("scenario"), profil=True))
        if quoi == "utiliser":
            return routes_session.utiliser(handler, mot("cible"))
        if quoi == "session-effacer":
            return routes_session.effacer(handler, mot("session"))
        if quoi == "vider":
            combien = menage.vider(data.get("tout") is True, [x for d in missions.actives() for x in d.get("sessions") or ()])
            return handler.send(200, {"effaces": combien, "place": menage.place()})
        if quoi == "profil-effacer":
            profils.effacer(profils.trouver(mot("profil"))["id"])
            return handler.send(200, {"etat": "efface"})
        if quoi == "arreter":
            faits = [missions.arreter(mot("id"))] if mot("id") else [missions.arreter(), programme.arreter()]
            return handler.send(200, suivi()) if any(faits) else handler.send(409, {"erreur": "aucune mesure en cours"})
        if quoi == "pret":
            if data.get("arreter") is True:
                accord.reprendre()
                return handler.send(200, {"pret": None})
            cookie = accord.donner()
            return handler.send(200, {"pret": accord.constater()["jusqu"]}, extra={"Set-Cookie": cookie})
        if quoi == "ouvrir":
            return ouvrir(handler, mot("id"))
        if quoi == "reference":
            releves.poser_reference(releves.trouver(mot("releve")), retirer=data.get("retirer") is True)
            return handler.send(200, {"references": releves.references()})
        if quoi == "effacer":
            releve = releves.trouver(mot("releve"))
            if releves.references().get(releves.cle(releve)) == releve["id"]:
                releves.poser_reference(releve, retirer=True)
            releves.effacer(releve["id"])
            return handler.send(200, {"etat": "efface"})
    except (programme.Occupee, missions.Refus) as exc:
        return handler.send(409, {"erreur": str(exc)})
    except RuntimeError as exc:
        return handler.send(400, {"erreur": str(exc)[:300]})
    return handler.send(*INCONNU)
