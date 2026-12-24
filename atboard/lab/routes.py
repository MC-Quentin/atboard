"""Les adresses du Lab. Rien n'en existe tant que `[lab] actif` est faux : le service de la page n'importe ce fichier qu'allumé.

  À l'adresse de l'app (`origine="app"` : la session, l'origine de l'app, le passage par nginx) ; au propriétaire seul :
    GET  /__vue/lab/sonde.js        la sonde ; vide pour un autre compte
    GET  /__vue/lab/mission?page=   la mesure qui attend un appareil, ou null
    POST /__vue/lab/prendre         {"id"} : cet appareil la commence ; rend son jeton
    POST /__vue/lab/etape           {"jeton", "passage"} : où il en est ; 409 si elle a été arrêtée
    POST /__vue/lab/releve          {"jeton", …} : le relevé, une fois
    POST /__vue/lab/renoncer        {"id" ou "jeton", "raison"}
  À l'adresse de la page (`origine="page"` : la session ; en écriture, l'origine et le propriétaire) ; au propriétaire seul, lecture comprise :
    GET  /__versions/lab/etat       les cibles, les scénarios, ce qui est en cours, les derniers relevés
    GET  /__versions/lab/suivi      ce qui est en cours, et rien d'autre
    GET  /__versions/lab/releve/<relevé>            un relevé, ce qu'il dit, son écart avec sa référence, et ceux d'avant lui
    GET  /__versions/lab/comparer/<avant>/<après>
    POST /__versions/lab/mesurer    {"cible", "scenario"} : des noms déclarés, jamais une commande
    POST /__versions/lab/arreter    {}
    POST /__versions/lab/reference  {"releve", "retirer"}
    POST /__versions/lab/effacer    {"releve"}
"""

import json
import os
import urllib.parse

from atboard.lab import cibles, comparer, metriques, missions, programme, recevoir, releves
from atboard.lab.metriques import PAGE
from atboard.socle import modules, reglages

APP, ICI = "/__vue/lab/", "/__versions/lab/"
SONDE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sonde.js")
RESERVE = (403, {"erreur": "réservé au compte du propriétaire"})
INCONNU = (404, {"erreur": "inconnu"})
MONTRES, SERIE = 60, 20  # les relevés de la liste ; ceux d'une courbe
_lancer = None  # versions/lancer.py : le Lab ne dépend pas du service qui le sert


def brancher(lancer):
    """`lancer(unité, *arguments)` : lance la commande de l'outil dans une unité à elle, et rend l'erreur ou None."""
    global _lancer
    _lancer = lancer
    for methode, app, ici in (("GET", app_lire, lire), ("POST", app_ecrire, ecrire)):
        modules.route(methode, APP, app, origine="app")
        modules.route(methode, ICI, ici)


# ── Depuis l'app ───────────────────────────────────────────────────────────────────────────────


def app_lire(handler, adresse):
    quoi = adresse[len(APP):]
    if quoi == "sonde.js":
        texte = ""
        if handler.proprietaire:
            with open(SONDE, encoding="utf-8") as f:
                texte = f.read()
        return handler.send(200, texte, "text/javascript; charset=utf-8")
    if quoi == "mission":
        page = (urllib.parse.parse_qs(handler.path.partition("?")[2]).get("page") or ["/"])[0]
        return handler.send(200, {"mission": missions.proposer(page[:400]) if handler.proprietaire else None})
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
    data = _corps(handler, recevoir.OCTETS_ENVOI)
    if data is None:
        return None
    mot = lambda cle: str(data.get(cle) or "")[:80]  # noqa: E731
    try:
        if quoi == "prendre":
            return handler.send(200, {"jeton": missions.prendre(mot("id"), handler.vue)})
        if quoi == "etape":
            missions.avancer(mot("jeton"), handler.vue, data.get("passage"))
            return handler.send(200, {"continuer": True})
        if quoi == "releve":
            return handler.send(200, {"releve": missions.rendre(mot("jeton"), handler.vue, data)["id"]})
        if quoi == "renoncer":
            missions.renoncer(handler.vue, mot("raison"), mot("id"), mot("jeton"))
            return handler.send(200, {"etat": "fini"})
    except missions.Refus as exc:
        return handler.send(409, {"erreur": str(exc)})
    return handler.send(*INCONNU)


# ── Depuis la page ─────────────────────────────────────────────────────────────────────────────


def suivi():
    return {"machine": programme.constater(), "mission": missions.publique(missions.constater())}


def resume(releve):
    """Un relevé dans la liste : ce qu'il est, et combien de ses mesures sont à surveiller."""
    dit = comparer.synthese(releve)
    return {**{k: releve[k] for k in ("id", "t", "cible", "genre", "scenario", "etiquette", "version", "protocole")}, "appareil": releve["conditions"].get("appareil"),
            "nom": releve["conditions"].get("nom"), "va": len(dit["va"]), "surveiller": len(dit["surveiller"])}  # fmt: skip


def etat():
    connues, connus = cibles.toutes(), cibles.scenarios()
    return {
        "cibles": [{"nom": c.nom, "titre": c.titre, "genre": c.genre, "scenarios": list(cibles.scenarios(c.genre)), "ouvrir": missions.adresse(c) if c.genre == PAGE else ""} for c in connues.values()],
        "scenarios": {s.nom: {"titre": s.titre, "consigne": s.consigne, "protocole": cibles.protocole(s)} for s in connus.values()},
        "releves": [resume(r) for r in releves.liste(combien=MONTRES)], "references": releves.references(), **suivi(),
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
    if quoi in ("etat", "suivi"):
        return handler.send(200, etat() if quoi == "etat" else suivi())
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


def demarrer(nom, voulu):
    """Une page : la demande attend son appareil. Un programme : la mesure part dans son unité, et la page suit."""
    cible, scenario = cibles.choisir(nom, voulu)
    protocole = cibles.protocole(scenario)
    if cible.genre == PAGE:
        return {"mission": missions.publique(missions.demander(cible, scenario, protocole)), "ouvrir": missions.adresse(cible)}
    programme.annoncer(cible, scenario, protocole)
    if erreur := _lancer(f"{reglages.PREFIXE}-lab", "lab", "mesurer", cible.nom, "--scenario", scenario.nom):
        programme.rater(erreur)
        raise RuntimeError(erreur)
    return {"machine": programme.constater()}


def ecrire(handler, adresse):
    data = _corps(handler)
    if data is None:
        return None
    quoi, mot = adresse[len(ICI):], lambda cle: str(data.get(cle) or "")[:80]
    try:
        if quoi == "mesurer":
            return handler.send(202, demarrer(mot("cible"), mot("scenario")))
        if quoi == "arreter":
            faits = [missions.arreter(), programme.arreter()]
            return handler.send(200, suivi()) if any(faits) else handler.send(409, {"erreur": "aucune mesure en cours"})
        if quoi == "reference":
            releves.poser_reference(releves.trouver(mot("releve")), retirer=data.get("retirer") is True)
            return handler.send(200, {"references": releves.references()})
        if quoi == "effacer":
            releve = releves.trouver(mot("releve"))
            if releves.references().get(releves.cle(releve)) == releve["id"]:
                releves.poser_reference(releve, retirer=True)
            releves.effacer(releve["id"])
            return handler.send(200, {"etat": "efface"})
    except programme.Occupee as exc:
        return handler.send(409, {"erreur": str(exc)})
    except RuntimeError as exc:
        return handler.send(400, {"erreur": str(exc)[:300]})
    return handler.send(*INCONNU)
