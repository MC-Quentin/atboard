"""Ce que rend un profil, comparé à ce que la page témoin a vraiment fait (lab/temoin/temoin.js) : les réponses sont connues, les écarts se disent.

Trois colonnes à ne pas confondre : ce qui était demandé ; ce que la page a chronométré, qu'on lit dans la même trace (intervalles nommés, un début et une fin
mesurés) ; ce que le profil en dit, qui est une estimation quand il vient d'échantillons."""

import gzip
import json

from atboard.lab import arbre, importer

INTERVALLE = "temoin:"  # le nom des `performance.measure` de la page
PRINCIPAL, WORKER = "racine", "tache_du_worker"  # la fonction qui reconnaît chaque fil, quel que soit son nom
# (ce qu'on cherche, fil, fonction, appelée par, demandé en ms, l'intervalle nommé qui la chronomètre)
FONCTIONS = (
    ("racine, tout compris", PRINCIPAL, "racine", "", 450, "racine"),
    ("milieu, appelée par racine", PRINCIPAL, "milieu", "racine", 400, ""),
    ("feuille, appelée par milieu", PRINCIPAL, "feuille", "milieu", 300, ""),
    ("feuille, appelée par voisine", PRINCIPAL, "feuille", "voisine", 100, "voisine"),
    ("tache_du_worker, sur son fil", WORKER, "tache_du_worker", "", 500, "worker"),
    ("calcul_du_worker", WORKER, "calcul_du_worker", "tache_du_worker", 400, ""),
    ("boucle : petite, 2 000 000 appels", PRINCIPAL, "boucle", "", None, "boucle"),
    ("dont petite elle-même", PRINCIPAL, "petite", "boucle", None, ""),
    ("WebAssembly, tourner", PRINCIPAL, "tourner", "", None, "wasm"),
)


def _evenements(chemin):
    with gzip.open(chemin, "rb") as f:
        brut = f.read(importer.OCTETS_LUS + 1)
    if len(brut) > importer.OCTETS_LUS:
        raise RuntimeError(f"plus de {importer.OCTETS_LUS >> 20} Mo une fois dépliée : enregistre le témoin seul, trois secondes")
    dit = json.loads(brut)
    return [e for e in (dit.get("traceEvents") or [] if isinstance(dit, dict) else dit) if isinstance(e, dict)]


def _somme(a, fonction, par):
    """Les ms passées dans cette fonction et ce qu'elle appelle, appelée par `par` ; None : le profil ne la voit pas."""
    totaux, nom = arbre.totaux(a.parents, a.propre), lambda k: a.noms[k].nom if k > 0 else ""
    vus = [totaux[k] for k in range(1, len(a.parents)) if nom(k) == fonction and (not par or nom(a.parents[k]) == par)]
    return sum(vus) / 1000 if vus else None


def _intervalles(evenements):
    """{nom: (début, fin)} en µs des intervalles que la page a nommés ; Chrome les écrit en deux moitiés."""
    vus = {}
    for e in evenements:
        nom = str(e.get("name") or "")
        if nom.startswith(INTERVALLE) and type(e.get("ts")) in (int, float):
            debut, fin = vus.get(nom) or (None, None)
            if e.get("ph") == "X":
                debut, fin = e["ts"], e["ts"] + e.get("dur", 0)
            elif e.get("ph") == "b":
                debut = e["ts"]
            elif e.get("ph") == "e":
                fin = e["ts"]
            vus[nom] = debut, fin
    return {nom.removeprefix(INTERVALLE): x for nom, x in vus.items() if None not in x}


def _reseau(evenements):
    """(début, fin) en µs de la requête du témoin, tels que Chrome les a vus."""
    vus = {}
    for e in evenements:
        if e.get("name") in ("ResourceSendRequest", "ResourceFinish"):
            data = (e.get("args") or {}).get("data") or {}
            vus.setdefault(data.get("requestId"), {})[e["name"]] = e["ts"], str(data.get("url") or "")
    for x in vus.values():
        if len(x) == 2 and "attente" in x["ResourceSendRequest"][1]:
            return x["ResourceSendRequest"][0], x["ResourceFinish"][0]
    return None


def comparer(chemin):
    """{"lignes": [{quoi, demande, chrono, profil, sorte}], "constats": […], "pas"} de cette trace ; RuntimeError : le témoin n'y est pas."""
    evenements = _evenements(chemin)
    pistes = importer.de_la_trace(evenements).pistes
    fils = {cle: next((p for p in pistes if _somme(p.passages[0][0], cle, "") is not None), None) for cle in (PRINCIPAL, WORKER)}
    if not fils[PRINCIPAL]:
        raise RuntimeError("le témoin n'est pas dans cette trace : ouvre sa page, enregistre, « Lancer », puis arrête")
    nommes = _intervalles(evenements)
    duree = lambda x: (x[1] - x[0]) / 1000 if x else None  # noqa: E731
    lignes = [{"quoi": quoi, "demande": voulu, "chrono": duree(nommes.get(nom)), "profil": _somme(fils[fil].passages[0][0], fonction, par) if fils[fil] else None, "sorte": "estimé"}
              for quoi, fil, fonction, par, voulu, nom in FONCTIONS]  # fmt: skip
    lignes.append({"quoi": "requête retenue 300 ms", "demande": 300, "chrono": duree(nommes.get("reseau")), "profil": duree(_reseau(evenements)), "sorte": "mesuré"})
    return {"lignes": lignes, "constats": _constats(evenements, nommes), "pas": {p.titre: p.pas for p in fils.values() if p}}


def _constats(evenements, nommes):
    un, deux = nommes.get("racine"), nommes.get("worker")
    dits = [f"les deux fils se recouvrent {max(0, min(un[1], deux[1]) - max(un[0], deux[0])) / 1000:.0f} ms" if un and deux else "recouvrement des deux fils : intervalles absents"]
    if carte := nommes.get("carte"):
        taches = [e for e in evenements if e.get("name") == "GPUTask" and e.get("ph") == "X" and carte[0] <= e["ts"] + e.get("dur", 0) and e["ts"] <= carte[1]]
        dits.append(f"processus graphique pendant le dessin de {(carte[1] - carte[0]) / 1000:.0f} ms : {len(taches)} tâches, {sum(e.get('dur', 0) for e in taches) / 1000:.0f} ms")
    else:
        dits.append("dessin par la carte graphique : absent de cette trace")
    dits.append("nombre d'appels de petite : aucun échantillon ne peut le dire (2 000 000 en vrai)")
    return dits


def en_clair(dit):
    ms = lambda x: "absent" if x is None else f"{x:.1f}"  # noqa: E731
    lignes = [f"{'':<36}{'demandé':>9}{'chrono':>9}{'profil':>9}{'écart':>9}"]
    for x in dit["lignes"]:
        vrai = x["chrono"] if x["chrono"] is not None else x["demande"]
        ecart = f"{100 * (x['profil'] - vrai) / vrai:+.1f} %" if vrai and x["profil"] is not None else ""
        lignes.append(f"{x['quoi']:<36}{'' if x['demande'] is None else x['demande']:>9}{ms(x['chrono']) if x['chrono'] is not None else '':>9}{ms(x['profil']):>9}{ecart:>9}  {x['sorte']}")
    return [*lignes, "", *dit["constats"], *(f"{titre} : un échantillon tous les {pas} µs (médiane)" for titre, pas in dit["pas"].items())]
