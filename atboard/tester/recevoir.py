"""Ce que rend l'onglet, refait clé par clé : des nombres dans leurs bornes, des mots pris dans une liste, des textes nettoyés et coupés. Ce qui n'est pas attendu
est écarté. La page testée n'est pas de confiance : ce qu'elle dit d'elle-même reste une donnée, citée comme telle (tester/resume.py)."""

import unicodedata

from atboard.lab import metriques, noms, profils, recevoir, recevoir_profil

GESTES, ATTENTES, CAUSES, LENTES, ERREURS, TOUCHER, SURFACES = 20, 12, 3, 8, 20, 60, 20
TEXTE, MOT = 4000, 200
JOUR = 86_400_000  # ms
ETATS = ("fait", "manque")
VUES = ("vue", "unie", "vide", "protegee", "illisible")
CHARGEMENT = ("ttfb", "fcp", "lcp", "cls", "fil_bloque", "memoire_js", "elements", "requetes", "octets")
JEU = ("cadence", "image_p95", "images_longues", "images_app", "fil_bloque", "taches_longues", "cls", "memoire_js", "elements", "requetes", "octets")
REPONSE = metriques.Metrique("reponse", "Réponse à un geste, au pire", "ms", plancher=16, maximum=60_000)  # du geste simulé à l'image d'après : pas l'INP
MANQUES = ("images", "fonds", "feuilles", "polices", "cadres", "ombres")
SANS_PROFIL = "rien ne s'est noté : l'app ne nomme rien, et ce navigateur ne donne pas ses fonctions"


def _texte(dit, long=MOT):
    """Ce texte de la page, sans ce qui commanderait un terminal."""
    return "".join(c if c == "\n" or unicodedata.category(c)[0] != "C" else " " for c in str(dit if isinstance(dit, str) else "")[:long]).strip()


def _liste(dit, combien):
    return [x for x in dit if isinstance(x, dict)][:combien] if isinstance(dit, list) else []


def _dict(dit):
    return dit if isinstance(dit, dict) else {}


def _n(dit, haut=JOUR):
    vu = metriques.nombre(dit, haut)
    return None if vu is None else round(vu, 2)


def _entier(dit, haut=10**9):
    vu = metriques.nombre(dit, haut)
    return None if vu is None else int(vu)


def _mesures(dit, voulues):
    """({nom: valeur}, {nom: pourquoi elle manque})."""
    dit, faites, absentes = _dict(dit), {}, {}
    for m in [*map(metriques.de, voulues), *([REPONSE] if "reponse" in dit else [])]:
        vu = metriques.nombre(dit.get(m.nom), m.maximum)
        if vu is None:
            absentes[m.nom] = m.absente or recevoir.ABSENCES["rien"]
        else:
            faites[m.nom] = round(vu, 4)
    return faites, absentes


def _erreurs(dit):
    dit = _dict(dit)
    dites = [{"a": _n(x.get("a")), "dit": noms.nettoyer(_texte(x.get("dit"), 400), 400)} for x in _liste(dit.get("dites"), ERREURS)]
    return {"nombre": max(_entier(dit.get("nombre"), 1000) or 0, len(dites)), "dites": dites}


def _reseau(dit):
    if not isinstance(dit, dict):
        return None
    lentes = [{"chemin": recevoir.chemin(x.get("chemin")), "ailleurs": x.get("ailleurs") is True, "duree": _n(x.get("duree")), "octets": _entier(x.get("octets")), "statut": _entier(x.get("statut"), 599)} for x in _liste(dit.get("lentes"), LENTES)]
    return {**{cle: _entier(dit.get(cle)) or 0 for cle in ("requetes", "octets", "muettes", "echecs")}, "types": {cle: _entier(v) or 0 for cle, v in _dict(dit.get("types")).items() if f"octets_{cle}" in metriques.OCTETS}, "lentes": lentes}


def _attentes(dit, gestes):
    faites = []
    for x in _liste(dit, ATTENTES):
        geste = _entier(x.get("geste"), GESTES)
        causes = []
        for c in _liste(x.get("causes"), CAUSES):
            n = noms.fonction(c.get("nom"), c.get("fichier"))
            causes.append({"nom": n.nom, "fichier": n.fichier, "duree": _n(c.get("duree"))})
        faites.append({"a": _n(x.get("a")), "duree": _n(x.get("duree")) or 0, "geste": geste if geste is not None and geste < gestes else None, "causes": causes})
    return faites


def _profil(dit, conditions):
    """(le profil de ce qui a tourné, ou None ; pourquoi)."""
    try:
        vu = recevoir_profil.refaire({"conditions": conditions, "passages": [dit]}, {"passages": 1})
    except (ValueError, TypeError):
        return None, SANS_PROFIL
    quand = vu.pop("cout"), vu.pop("conditions")
    return profils.construire("app", "tester", {"duree": 0, "passages": 1}, quand=0, conditions=quand[1], cout=quand[0], **vu), ""


def _mesure(dit, voulues, conditions):
    """Ce qu'un chargement, ou une suite de gestes, a donné."""
    mesures, absents = _mesures(dit.get("mesures"), voulues)
    gestes = [{"n": k, "etat": x["etat"] if x.get("etat") in ETATS else ETATS[1], "raison": _texte(x.get("raison")), **{cle: _n(x.get(cle)) for cle in ("duree", "reponse", "cadence", "image_p95", "pire", "bloque")},
               **{cle: _entier(x.get(cle)) for cle in ("images", "longues")}} for k, x in enumerate(_liste(dit.get("gestes"), GESTES))]  # fmt: skip
    memoire, profil = _dict(dit.get("memoire")), (None, "")
    if voulues is JEU:
        profil = _profil(dit.get("profil"), conditions)
    return {"duree": _n(dit.get("duree")) or 0, "cachee": dit.get("cachee") is True, "mains": _entier(dit.get("mains"), 10_000) or 0, "mesures": mesures, "absents": absents, "gestes": gestes, "attentes": _attentes(dit.get("attentes"), len(gestes)),
            "reseau": _reseau(dit.get("reseau")), "memoire": {cle: _n(memoire.get(cle)) for cle in ("avant", "apres")}, "erreurs": _erreurs(dit.get("erreurs")), "profil": profil[0], "sans_profil": profil[1]}  # fmt: skip


def _image(dit):
    if not isinstance(dit, dict):
        return None
    return {"fait": dit.get("fait") is True, "raison": _texte(dit.get("raison")), "largeur": _entier(dit.get("largeur"), 20_000), "hauteur": _entier(dit.get("hauteur"), 20_000), "interface": dit.get("interface") is True,
            "unie": dit.get("unie") is True, "manques": {cle: _entier(_dict(dit.get("manques")).get(cle), 100_000) or 0 for cle in MANQUES},
            "surfaces": [{"largeur": _entier(x.get("largeur"), 20_000), "hauteur": _entier(x.get("hauteur"), 20_000), "etat": x["etat"] if x.get("etat") in VUES else "illisible"} for x in _liste(dit.get("surfaces"), SURFACES)]}  # fmt: skip


def regard(dit):
    """Ce que dit la page : son texte, ce qui se touche, ses erreurs."""
    carte = _dict(dit.get("carte"))
    a_toucher = [{"sorte": _texte(x.get("sorte"), 30), "nom": _texte(x.get("nom"), 80).replace("\n", " "), "x": _entier(x.get("x"), 20_000), "y": _entier(x.get("y"), 20_000), "selecteur": _texte(x.get("selecteur")).replace("\n", " ")} for x in _liste(dit.get("a_toucher"), TOUCHER)]
    return {"titre": _texte(dit.get("titre")).replace("\n", " "), "page": _texte(dit.get("adresse"), 400).replace("\n", " "), "texte": _texte(dit.get("texte"), TEXTE), "coupe": dit.get("coupe") is True, "a_toucher": a_toucher,
            **{cle: _entier(dit.get(cle), 10_000_000) for cle in ("largeur", "hauteur", "defile", "haut")}, "visible": dit.get("visible") is True, "erreurs": _erreurs(dit.get("erreurs")), "image": _image(dit.get("image")),
            "carte": {"webgl": _texte(carte.get("webgl"), 20), "moteur": _texte(carte.get("moteur")), "gpu": _texte(carte.get("gpu"))} if carte else None}  # fmt: skip


def refaire(envoi):
    """Ce qu'on garde de ce rendu. Il en reste toujours quelque chose : un envoi illisible devient une erreur dite à l'agent."""
    try:
        conditions = recevoir.conditions(envoi.get("conditions"))
    except ValueError:
        conditions = None
    lire = lambda cle, faire: faire(envoi[cle]) if isinstance(envoi.get(cle), dict) else None  # noqa: E731
    return {"erreur": _texte(envoi.get("erreur"), 300), "coupe": _entier(envoi.get("coupe"), GESTES), "calme": envoi.get("calme") is not False, "conditions": conditions, "mesure": lire("mesure", lambda x: _mesure(x, JEU, envoi.get("conditions"))),
            "chargement": lire("chargement", lambda x: _mesure(x, CHARGEMENT, None)), "vu": lire("vu", regard)}  # fmt: skip
