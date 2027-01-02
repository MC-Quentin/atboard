"""La même commande par une machine jumelée et accordée (atboard/navigateur/) : de vrais gestes, une vraie image, et le profil entier de Chrome. Le bilan a la
forme de celui de l'onglet ; ce qu'une trace ne dit pas ici y est absent, avec la raison."""

from atboard.jumelage import travaux
from atboard.lab import commande_trace, fonctions, importer, lire_trace, traces
from atboard.navigateur import commande as navigateur
from atboard.navigateur import ouvrir, profil
from atboard.tester import recevoir

LONGUE, ENSEMBLE = 50_000, 1000  # µs : un fil occupé d'affilée assez pour que l'écran attende ; le repos qui sépare deux occupations
PRINCIPAL = "principal"
SANS_IMAGES = "la trace les a, mais Atboard ne les compte pas encore : ouvre-la dans l'afficheur"


def prete():
    """Celle qui peut servir maintenant, ou « »."""
    try:
        return ouvrir.machine()
    except travaux.Echec:
        return ""


def _attentes(vue, zero):
    """Les moments où ce fil n'a pas rendu la main, les pires d'abord, et les fonctions qui y ont pris le plus."""
    fil, lots = vue.fil, []
    bouts = [*fil.heures[1:], max(fil.fin or 0, fil.heures[-1])]
    for x, d, f in zip(fil.vus, fil.heures, bouts, strict=True):
        nom = vue.noms.get(x)
        if nom is None or nom == importer.AU_REPOS:
            continue
        if not lots or d - lots[-1]["f"] > ENSEMBLE:
            lots.append({"d": d, "f": f, "par": {}})
        lots[-1]["f"] = f
        lots[-1]["par"][nom] = lots[-1]["par"].get(nom, 0) + f - d
    pires = sorted((x for x in lots if x["f"] - x["d"] >= LONGUE), key=lambda x: x["d"] - x["f"])[:recevoir.ATTENTES]
    return [{"a": (x["d"] - zero) / 1000, "duree": (x["f"] - x["d"]) / 1000, "geste": None,
             "causes": [{"nom": n.nom, "fichier": n.fichier, "duree": v / 1000} for n, v in sorted(x["par"].items(), key=lambda y: -y[1])[:recevoir.CAUSES]]} for x in pires]  # fmt: skip


def _mesure(trace, suite, avertis):
    """Ce que la trace dit, sous la forme de l'onglet."""
    lu = lire_trace.lire(traces.chemin(trace["id"]))
    vues = fonctions.vues(lu)
    lourdes = [(v.fil.titre, fonctions.lourdes(v, combien=40)) for v in vues if v.total]
    if nommes := fonctions.nommes(lu):
        duree = (lu["fin"] - lu["debut"]) / 1000
        lourdes.append(("Étapes nommées", [{"fonction": x["nom"], "propre": x["duree"], "part": min(1, x["duree"] / duree)} for x in sorted(nommes, key=lambda x: -x["duree"])]))
    manque = next((x for x in avertis if x.startswith("un geste a manqué")), "")
    gestes = [{"n": 0, "etat": "manque", "raison": manque, "cadence": None}] if manque else []
    return {"duree": (lu["fin"] - lu["debut"]) / 1000, "cachee": False, "mains": 0, "mesures": {}, "absents": dict.fromkeys(("cadence", "image_p95", "requetes", "memoire_js"), SANS_IMAGES), "gestes": gestes,
            "attentes": _attentes(next((v for v in vues if PRINCIPAL in v.fil.titre.lower()), vues[0]), lu["debut"]), "reseau": None, "memoire": {"avant": None, "apres": None},
            "erreurs": {"nombre": 0, "dites": []}, "profil": None, "sans_profil": "", "fonctions": lourdes}  # fmt: skip


def _vu(vu):
    """Ce que dit la page, par le même tamis que l'onglet ; l'image, elle, est une vraie capture."""
    dites = [{"dit": str(x)} for cle in ("erreurs", "refusees", "boites") for x in vu.get(cle) or ()]
    return recevoir.regard({**vu, "erreurs": {"nombre": len(dites), "dites": dites}, "image": {"fait": bool(vu.get("fichier")), "interface": True, "largeur": vu.get("largeur"), "hauteur": vu.get("hauteur")}})


def jouer(ident, tache, suite, page="", sur_main=False, attendre=480, dire=lambda _: None):
    """Le bilan de ces gestes sur cette machine. Echec : ce qui l'empêche."""
    vise, ouverte = ouvrir.voulue(sur_main), travaux.lire(ident).get("ouverture")
    version = ouvrir.visee.en_clair(vise) if vise else ""
    vu, fait, avertis = {}, None, []
    if page or not ouverte or ouverte["tache"] != tache or ouverte.get("version") != version:
        vu = ouvrir.ouvrir(tache, vise, ouvrir.attendre(vise, attendre, dire=dire), page or "/", ident)
    if suite:
        fait = profil.prendre(ident, tache, suite, tache, navigateur.scenario(suite))
        avertis = fait["avertissements"]
        vu = travaux.demander(ident, tache, "agir", {"suite": [{"sorte": "attendre", "quoi": 0}], "voir": True})
    elif not vu:
        vu = travaux.demander(ident, tache, "voir", {})
    mesure = _mesure(fait["trace"], suite, avertis) if fait else None
    if mesure and vu:  # les erreurs d'une fenêtre sont celles de ses gestes
        mesure["erreurs"] = _vu(vu)["erreurs"]
    return {"source": "navigateur d'une machine jumelée, profil complet", "version": version or "de l'app, telle qu'elle tourne", "conditions": {"nom": fait["trace"].get("machine") or "" if fait else "", "largeur": vu.get("largeur"), "hauteur": vu.get("hauteur")},
            "avertissements": avertis, "chargement": None, "mesure": mesure, "vu": _vu(vu), "image": vu.get("fichier") or "", "erreur": "", "coupe": None, "trace": commande_trace.montrer(fait["trace"]) if fait else []}  # fmt: skip
