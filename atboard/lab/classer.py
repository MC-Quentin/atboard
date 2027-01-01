"""Un profil en clair : ses plus gros postes, et ce qui a grossi ou maigri d'un profil à l'autre.

La page refait le même classement sur l'arbre qu'elle reçoit (page/js/labarbre.js) ; tests/profils.json tient les deux à la même réponse. Les
règles d'une comparaison sont celles de lab/comparer.py : ce qui ne se compare pas le dit, et un écart sous le bruit n'en est pas un."""

import math

from atboard.lab import comparer, metriques, profils
from atboard.lab.arbre import totaux
from atboard.lab.noms import GROUPES, NON_ATTRIBUE, OCCUPE, REPOS, groupe

HORS = (OCCUPE, REPOS)  # ce qui se sait du fil sans qu'un nom le dise : ce ne sont pas des postes
TRIS = ("propre", "total", "appels", "image")
DIX = 10
PLANCHER_TEMPS, RELATIF_TEMPS = 0.002, 0.1  # en part du temps écoulé ; en part de la valeur d'avant
PLANCHER_OCTETS, RELATIF_OCTETS = 1 << 20, 0.05


def _propres(piste):
    return [sum(x) for x in zip(*piste["propre"], strict=True)]


def base(piste):
    """Ce que vaut « 100 % » : pour un fil, le temps écoulé de tous les passages ; pour une mémoire ou des fils réunis, tout ce qui est compté."""
    if piste["cumule"]:
        return sum(_propres(piste)) or 1
    return max(sum(piste["durees"]), sum(_propres(piste))) or 1


def _cles(profil, piste, par):
    """La clé de classement de chaque nœud : son numéro de nom, ou son groupe. Deux lignes d'une même fonction ne font qu'un poste."""
    dits = {}
    for x in set(piste["noms"]) - {-1}:
        n = profils.nom_de(profil, x)
        dits[x] = (n.nom, n.fichier) if par == "nom" else (n.nom, "") if n.nom in HORS else (groupe(n, par), "")
    return [None] + [dits[x] for x in piste["noms"][1:]]


def _sommer(parents, cles, valeurs, total):
    """{clé: somme des valeurs}. Pour un total, un nœud dont un ancêtre a la même clé est déjà compté dans celui-ci : une fonction qui
    s'appelle elle-même ne prend pas deux fois son temps."""
    sommes, dessus = {}, [frozenset()] * len(parents)
    for k in range(1, len(parents)):
        cle, avant = cles[k], dessus[parents[k]]
        deja = cle in avant
        dessus[k] = avant if deja or not total else avant | {cle}
        sommes[cle] = sommes.get(cle, 0) + (0 if total and deja else valeurs[k])
    return sommes


def postes(profil, piste, par="nom", tri="propre", cherche=""):
    """Les postes de cette piste, le plus gros en tête : [{nom, famille, fichier, ligne, propre, total, appels, image, part, part_total}]. Les
    temps sont ceux d'un passage moyen. `non_attribue` et le repos n'y sont pas : voir `reste`."""
    parents, propre, cles = piste["parents"], _propres(piste), _cles(profil, piste, par)
    seuls, entiers = _sommer(parents, cles, propre, False), _sommer(parents, cles, totaux(parents, propre), True)
    appels = _sommer(parents, cles, piste["appels"], False) if piste["appels"] else {}
    details = {}
    for x, cle in zip(piste["noms"][1:], cles[1:], strict=True):
        details.setdefault(cle, x)
    n, tout, images = len(piste["durees"]), base(piste), sum(piste["images"] or ())
    dits = []
    for cle, x in details.items():
        if cle[0] in HORS:
            continue
        nom = profils.nom_de(profil, x)
        dits.append({"nom": cle[0], "famille": nom.famille if par == "nom" else "", "fichier": nom.fichier if par == "nom" else "", "ligne": nom.ligne if par == "nom" else 0,
                     "propre": seuls[cle] / n, "total": entiers[cle] / n, "appels": appels[cle] / n if appels else None, "image": seuls[cle] / images if images else None,
                     "part": seuls[cle] / tout, "part_total": entiers[cle] / tout})  # fmt: skip
    if mot := cherche.strip().lower():
        dits = [x for x in dits if mot in f"{x['nom']} {x['famille']} {x['fichier']}".lower()]
    return sorted(dits, key=lambda x: (-(x[tri] or 0), -x["total"], x["nom"], x["fichier"]))


def reste(profil, piste):
    """[{nom, propre, part}] de ce qui n'est à aucun poste : le fil pris sans qu'on sache par quoi, celui où il n'avait rien à faire, et le reste,
    dont on ne sait rien."""
    propre, n, tout = _propres(piste), len(piste["durees"]), base(piste)
    dits = dict.fromkeys(HORS, 0)
    for v, x in zip(propre[1:], piste["noms"][1:], strict=True):
        if (nom := profils.nom_de(profil, x).nom) in dits:
            dits[nom] += v
    return [{"nom": nom, "propre": v / n, "part": v / tout} for nom, v in (*dits.items(), (NON_ATTRIBUE, propre[0])) if v]


def dire(valeur, unite):
    """Une valeur telle qu'elle se lit : « 12,4 ms », « 3,2 Mo ». Une microseconde a un sens dans un coût par image."""
    if valeur is None:
        return "absent"
    if unite == profils.OCTETS:
        return metriques.dire(valeur / 1000, "Ko", 0)
    if unite == profils.ECHANTILLONS:
        return metriques.dire(valeur, "éch.", 0)
    if valeur < 1000:
        return metriques.dire(valeur, "µs", 0 if valeur >= 10 else 1)
    if valeur >= 1_000_000:
        return metriques.dire(valeur / 1_000_000, "s", 1 if valeur >= 10_000_000 else 2)
    return metriques.dire(valeur / 1000, "ms", 0 if valeur >= 100_000 else 1)


def part(x):
    return metriques.dire(100 * x, "%", 1)


# ── D'un profil à l'autre ──────────────────────────────────────────────────────────────────────


def obstacles(avant, apres):
    """Pourquoi ces deux profils ne se comparent pas ; [] s'ils se comparent. Un import n'a pas de durée voulue : il se compare par seconde."""
    if (avant["origine"] == "mesure") != (apres["origine"] == "mesure"):
        return ["l'un est mesuré ici, l'autre enregistré ailleurs"]
    dits = comparer.obstacles(avant, apres)
    if avant["origine"] != "mesure" and avant["origine"] != apres["origine"]:
        dits.append("deux outils d'enregistrement différents")
    if not dits and not {_cle(p) for p in avant["pistes"]} & {_cle(p) for p in apres["pistes"]}:
        dits.append("aucune piste en commun")
    return dits


def _cle(piste):
    return piste["id"], piste["source"], piste["unite"]


def _taux(piste, valeurs):
    """Ces valeurs de chaque passage, ramenées au temps écoulé : deux passages n'ont jamais tout à fait la même durée. La mémoire reste en octets."""
    return [v / d if piste["unite"] != profils.OCTETS and d else v for v, d in zip(valeurs, piste["durees"], strict=True)]


def _par_passage(profil, piste, par):
    """{clé: ([taux propre par passage], [taux total par passage])}."""
    parents, cles, dits = piste["parents"], _cles(profil, piste, par), {}
    n = len(piste["durees"])
    for k, colonne in enumerate(piste["propre"]):
        for quoi, sommes in enumerate((_sommer(parents, cles, colonne, False), _sommer(parents, cles, totaux(parents, colonne), True))):
            for cle, v in sommes.items():
                dits.setdefault(cle, ([0] * n, [0] * n))[quoi][k] = v
    return {cle: tuple(_taux(piste, v) for v in deux) for cle, deux in dits.items()}


def _verdict(a, b, piste):
    """(écart, verdict, raison) entre ces deux listes de taux, une valeur par passage."""
    avant, apres = metriques.mediane(a), metriques.mediane(b)
    ecart, bruit = apres - avant, max(max(a) - min(a), max(b) - min(b))
    temps = piste["unite"] != profils.OCTETS
    plancher = max(PLANCHER_TEMPS if temps else PLANCHER_OCTETS, (RELATIF_TEMPS if temps else RELATIF_OCTETS) * avant)
    if piste["pas"] and temps:  # n échantillons ne sont connus qu'à √n près
        duree = sum(piste["durees"]) / len(piste["durees"])
        plancher = max(plancher, 2 * math.sqrt(max(avant, apres) * duree / piste["pas"]) * piste["pas"] / duree)
    if len(a) < 2 or len(b) < 2:
        return ecart, comparer.SANS_AVIS, "un seul passage : son bruit n'est pas connu"
    if abs(ecart) <= bruit:
        return ecart, comparer.PAREIL, "l'écart ne dépasse pas le bruit des passages"
    if abs(ecart) < plancher:
        return ecart, comparer.PAREIL, "l'écart est trop petit pour compter"
    return ecart, comparer.MIEUX if ecart < 0 else comparer.MOINS_BIEN, ""


def _lignes(avant, pa, apres, pb, par):
    a, b, vide = _par_passage(avant, pa, par), _par_passage(apres, pb, par), None
    dits = []
    for cle in {**a, **b}:
        if cle[0] == REPOS:
            continue
        va, vb = (d.get(cle, vide) or ([0] * len(p["durees"]),) * 2 for d, p in ((a, pa), (b, pb)))
        ecart, verdict, raison = _verdict(va[0], vb[0], pb)
        ecart_total, verdict_total, _ = _verdict(va[1], vb[1], pb)
        dits.append({"nom": cle[0], "fichier": cle[1], "avant": metriques.mediane(va[0]), "apres": metriques.mediane(vb[0]), "ecart": ecart, "verdict": verdict, "raison": raison,
                     "avant_total": metriques.mediane(va[1]), "apres_total": metriques.mediane(vb[1]), "ecart_total": ecart_total, "verdict_total": verdict_total,
                     "neuf": cle not in a, "disparu": cle not in b})  # fmt: skip
    return sorted(dits, key=lambda x: (-abs(x["ecart"]), -abs(x["ecart_total"]), x["nom"], x["fichier"]))


def _chemins(profil, piste):
    """({(rang du parent, clé): rang}, le rang de chaque nœud, {rang: taux total}). Deux nœuds frères du même poste ont le même rang."""
    parents, cles, passages = piste["parents"], _cles(profil, piste, "nom"), [_taux_du_total(piste, k) for k in range(len(piste["durees"]))]
    rangs, ici, sommes = {}, [0] * len(parents), {}
    for k, vus in enumerate(zip(*passages, strict=True)):
        if k:
            ici[k] = rangs.setdefault((ici[parents[k]], cles[k]), k)
        sommes[ici[k]] = sommes.get(ici[k], 0) + metriques.mediane(vus)
    return rangs, ici, sommes


def _taux_du_total(piste, k):
    diviseur = piste["durees"][k] if piste["unite"] != profils.OCTETS and piste["durees"][k] else 1
    return [v / diviseur for v in totaux(piste["parents"], piste["propre"][k])]


def _ecarts_des_noeuds(avant, pa, apres, pb):
    """[[écart du total, ce qu'il était avant]] de chaque nœud d'après, retrouvé dans l'arbre d'avant par le chemin de ses noms."""
    rangs_a, _, sommes_a = _chemins(avant, pa)
    _, ici, sommes = _chemins(apres, pb)
    cles, vers, dits = _cles(apres, pb, "nom"), [0] * len(ici), []
    for k in range(len(ici)):
        if k:
            vers[k] = rangs_a.get((vers[pb["parents"][k]], cles[k]))  # None : ce chemin n'existait pas, ni donc ceux d'en dessous
        avant_k = sommes_a[vers[k]] if vers[k] is not None else 0
        dits.append([round(sommes[ici[k]] - avant_k, 7), round(avant_k, 7)])
    return dits


def comparaison(avant, apres, par="nom", noeuds=False):
    """{comparable, obstacles, reserves, pistes: [{id, titre, unite, lignes, noeuds}]}. Les valeurs sont des parts du temps écoulé, ou des octets."""
    dit = {"avant": avant["id"], "apres": apres["id"], "par": par, "comparable": True, "obstacles": obstacles(avant, apres), "reserves": [], "pistes": []}
    if dit["obstacles"]:
        return {**dit, "comparable": False}
    dit["reserves"] = comparer.reserves(avant, apres)
    if avant["version"]["vue"] != apres["version"]["vue"]:
        dit["reserves"].append("l'une des versions sort du serveur de développement, l'autre d'un aperçu : elles ne sont peut-être pas construites pareil")
    if apres["origine"] != "mesure":
        dit["reserves"].append("deux enregistrements de durées différentes : comparés en part du temps écoulé, sans verdict")
    connues = {_cle(p): p for p in avant["pistes"]}
    for pb in apres["pistes"]:
        if pa := connues.get(_cle(pb)):
            dit["pistes"].append({"id": pb["id"], "titre": pb["titre"], "unite": pb["unite"], "declare": pb["declare"], "lignes": _lignes(avant, pa, apres, pb, par),
                                  **({"noeuds": _ecarts_des_noeuds(avant, pa, apres, pb)} if noeuds else {})})  # fmt: skip
    seules = [p["titre"] for un, autre in ((avant, apres), (apres, avant)) for p in un["pistes"] if _cle(p) not in {_cle(x) for x in autre["pistes"]}]
    if seules:
        dit["reserves"].append(f"d'un seul des deux côtés, donc laissé de côté : {', '.join(dict.fromkeys(seules))}")
    return dit


def moins_bien(dit):
    return any(x["verdict"] == comparer.MOINS_BIEN for p in dit["pistes"] for x in p["lignes"])


def verifier(par, tri):
    if par not in GROUPES or tri not in TRIS:
        raise RuntimeError(f"on classe par {', '.join(GROUPES)}, et on trie par {', '.join(TRIS)}")
