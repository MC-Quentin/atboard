"""Un morceau de session en direct, tel que l'envoie l'app, refait clé par clé comme un relevé (lab/recevoir.py) : des nombres dans leurs bornes, des
sortes prises dans une liste, des noms nettoyés (lab/noms.py). L'app n'est pas de confiance : elle ne peut mentir que sur ses propres chiffres.

`None` veut dire « cet appareil ne l'a pas donné ». Ce n'est jamais un zéro."""

import re

from atboard.lab import metriques, noms, recevoir, recevoir_profil

GENRES = ("debut", "arrivee", "retour", "toucher", "glisser", "pincer", "defiler", "saisir", "clavier", "geste", "ecran", "etape", "calme")
FAITES = ("faite", "passee")
RAISONS = ("arret", "etapes", "borne", "page", "ailleurs")
SOURCES = ("noms", "piles", "scripts")
MORCEAU_RE = re.compile(r"^[a-z0-9-]{6,40}$")
MOMENTS_MAX = 200  # par morceau
DUREE_MAX = 2 * 3_600_000  # ms : bien au-delà de ce que dure une session, pauses comprises
LENT = 60_000  # ms : une image, une réponse
TRANCHE, TRAME = 1000, 5  # ms : le pas de la trame (lab/direct.js) ; ce que dit chacun


def _mot(x):
    return x if isinstance(x, str) and re.fullmatch(r"[a-z][a-z-]{0,30}", x) else ""


def _identifiant(x):
    """Celui que le code donne à un élément, s'il ne désigne rien ni personne. Un morceau d'une seule lettre serait la touche d'un clavier dessiné : il
    dirait ce qui se tape."""
    return x if isinstance(x, str) and re.fullmatch(r"[A-Za-z][A-Za-z_-]{1,40}", x) and all(len(m) != 1 for m in re.split(r"[-_]", x)) else ""


def _entier(x, haut):
    vu = metriques.nombre(x, haut)
    return None if vu is None else round(vu)


def _reel(x, haut):
    vu = metriques.nombre(x, haut)
    return None if vu is None else round(vu, 2)


def _fluidite(x):
    if not isinstance(x, dict) or not (nombre := _entier(x.get("nombre"), 1_000_000)) or not (duree := metriques.nombre(x.get("duree"), DUREE_MAX)):
        return None
    dit = {cle: _reel(x.get(cle), haut) for cle, haut in (("p95", LENT), ("pire", LENT), ("retard", DUREE_MAX))}
    longues = _entier(x.get("longues"), nombre)
    return None if longues is None or None in dit.values() else {"cadence": round(nombre * 1000 / duree, 1), **dit, "longues": longues}


def _causes(x):
    """Ce qui a pris le plus dans l'image la plus longue : {source, nomme, postes: [[nom, famille, fichier, ms]]} ; None : rien ne le dit."""
    if not isinstance(x, dict) or x.get("source") not in SOURCES or not isinstance(x.get("postes"), list):
        return None
    faits = []
    for p in x["postes"][:5]:
        if isinstance(p, list) and len(p) == 4 and (v := metriques.nombre(p[3], LENT * 1000)):
            n = noms.fonction(p[0], p[2], 0, p[1])
            faits.append([n.nom, n.famille, n.fichier, round(v / 1000, 1)])
    return {"source": x["source"], "nomme": round((metriques.nombre(x.get("nomme"), LENT * 1000) or 0) / 1000, 1), "postes": faits} if faits else None


def _trame(x, duree):
    """Seconde par seconde : [[images, la plus longue, leur retard, fil occupé, fil libre]], en ms ; None : une sonde d'avant ne l'envoie pas."""
    if not isinstance(x, list) or not x or len(x) % TRAME or len(x) > TRAME * (duree // TRANCHE + 2):
        return None
    dits = [_entier(v, LENT) for v in x]
    return None if None in dits else [dits[k:k + TRAME] for k in range(0, len(dits), TRAME)]


def _paire(x):
    """[fil occupé, fil libre] pendant l'image la plus longue, en ms, ou None."""
    dits = [_entier(v, LENT) for v in x] if isinstance(x, list) and len(x) == 2 else [None]
    return None if None in dits else dits


def _profil(x):
    """Ce que `profils.construire` attend de l'arbre d'un moment, ou None."""
    if not isinstance(x, dict):
        return None
    try:
        return recevoir_profil.refaire({"passages": [x], "conditions": {"appareil": "0" * 16}}, {"passages": 1})
    except ValueError:
        return None  # rien n'y est nommé, ou il est illisible : les chiffres du moment valent quand même


def _moment(x, consignes):
    """(le moment, son arbre ou None), ou ValueError."""
    if not isinstance(x, dict) or x.get("genre") not in GENRES:
        raise ValueError("moment illisible")
    debut, fin = _entier(x.get("debut"), DUREE_MAX), _entier(x.get("fin"), DUREE_MAX)
    if debut is None or fin is None or fin < debut:
        raise ValueError("moment sans heure")
    etape = x.get("etape")
    memoire = lambda cle: None if (v := metriques.nombre(x.get(cle), 1 << 40)) is None else round(v / 1e6, 2)  # noqa: E731
    ajoutees, _ = recevoir.ajoutees_de(x.get("ajoutees"), 1)
    vers = x.get("vers") if isinstance(x.get("vers"), str) else ""
    return {
        "debut": debut, "fin": fin, "genre": x["genre"], "sorte": _mot(x.get("sorte")), "id": _identifiant(x.get("id")), "nom": noms.nettoyer(x.get("nom"), 60), "dit": noms.nettoyer(x.get("dit"), 60),
        "vers": recevoir.chemin(vers) if vers.startswith("/") else noms.nettoyer(vers, 60), "page": recevoir.chemin(x.get("page")), "lieu": noms.nettoyer(x.get("lieu"), 60),
        "etape": etape if type(etape) is int and 0 <= etape < consignes else None, "fois": max(1, _entier(x.get("fois"), 10_000) or 1), "suite": x.get("suite") is True,
        "fluidite": _fluidite(x.get("fluidite")), "causes": _causes(x.get("causes")), "pire_fil": _paire(x.get("pire_fil")), "trame": _trame(x.get("trame"), fin - debut), "demandees": _entier(x.get("demandees"), 1_000_000), "erreurs": _entier(x.get("erreurs"), 1_000_000) or 0,
        "reponse": _entier(x.get("reponse"), LENT), "signale": x.get("signale") is True, "bloque": _entier(x.get("bloque"), DUREE_MAX), "memoire": memoire("memoire"), "memoire_app": memoire("memoire_app"),
        "requetes": _entier(x.get("requetes"), 1_000_000), "octets": _entier(x.get("octets"), 1e12), "app": {nom: {"valeur": m["valeur"], "unite": m["unite"], "titre": m["titre"]} for nom, m in ajoutees.items()},
    }, _profil(x.get("profil"))  # fmt: skip


def refaire(envoi, consignes):
    """{morceau, conditions, moments: [(moment, arbre)], etapes, etape, raison, perdus, cout} de cet envoi, ou ValueError. `consignes` : combien il y en a."""
    if not isinstance(envoi, dict) or not isinstance(envoi.get("moments"), list) or len(envoi["moments"]) > MOMENTS_MAX:
        raise ValueError("illisible")
    if not isinstance(envoi.get("morceau"), str) or not MORCEAU_RE.match(envoi["morceau"]):
        raise ValueError("un morceau sans numéro")
    etapes = []
    for x in (envoi.get("etapes") if isinstance(envoi.get("etapes"), list) else [])[:consignes]:
        k, etat, quand = x if isinstance(x, list) and len(x) == 3 else (None, None, None)
        if k != len(etapes) or etat not in FAITES or (t := _entier(quand, DUREE_MAX)) is None:
            break
        etapes.append([etat, t])
    return {"morceau": envoi["morceau"], "conditions": recevoir.conditions(envoi.get("conditions")), "moments": [_moment(x, consignes) for x in envoi["moments"]], "etapes": etapes,
            "raison": envoi.get("raison") if envoi.get("raison") in RAISONS else None, "perdus": _entier(envoi.get("perdus"), 1_000_000) or 0, "cout": _reel(envoi.get("cout"), 100)}  # fmt: skip
