"""Deux profils, fonction par fonction et fil par fil : ce qui prend plus ou moins de temps dans le second, rapporté à la durée de chacun.

Une fonction se reconnaît à son nom et à son fichier, sans sa ligne ni ce qu'une construction ajoute au nom du fichier : du code ajouté au-dessus d'elle
n'en fait pas une autre. Ce que pèse un échantillon de plus ou de moins se compte, et un écart qui n'en sort pas n'est pas annoncé. Ce bruit-là n'est
que celui du profileur : ce qui change d'un passage à l'autre, lui, ne se voit qu'en recommençant, et la réponse le dit."""

import math

from atboard.lab import fiches, fonctions, noms
from atboard.lab.fonctions import Vue

SIGMAS = 3  # un écart doit dépasser trois fois l'incertitude des deux mesures
PART, RELATIF = 0.002, 0.1  # et 0,2 % de la durée, et un dixième de sa valeur : en dessous, il ne dirait rien d'utile
INEGALES = 1.5  # durées : au-delà, les deux profils n'ont sans doute pas vu la même chose
TRIS = ("propre", "total")
SEUL_PASSAGE = "un seul passage de chaque côté : ce qui varie d'un passage à l'autre n'est pas compté. Refais la mesure avant de conclure sur un écart de quelques pour cent"


# ── Les conditions ─────────────────────────────────────────────────────────────────────────────


def _autre(titre, avant, apres, muet):
    if avant and apres:
        return f"{titre} : {avant} avant, {apres} après" if avant != apres else ""
    return muet and f"{titre} : pas connu{'' if avant or apres else 's'} {'des deux côtés' if not (avant or apres) else 'avant' if apres else 'après'}"


def conditions(avant, apres):
    """Ce qui diffère entre ces deux fiches, ou ne se sait pas, et qui peut expliquer un écart à lui seul."""
    majeure = lambda f: f["navigateur"].split(".")[0]  # noqa: E731
    dits = [_autre("machine", avant["machine"], apres["machine"], True), _autre("navigateur", majeure(avant), majeure(apres), True), _autre("carte graphique", avant["carte"], apres["carte"], False),
            _autre("scénario", avant["scenario"] or "aucun noté", apres["scenario"] or "aucun noté", False)]  # fmt: skip
    if avant["duree"] and apres["duree"] and max(avant["duree"], apres["duree"]) > INEGALES * min(avant["duree"], apres["duree"]):
        dits.append(f"durées très inégales : {fiches.duree(avant['duree'])} avant, {fiches.duree(apres['duree'])} après")
    if None not in (avant["reduite"], apres["reduite"]) and avant["reduite"] != apres["reduite"]:
        dits.append("une construction réduite contre une qui ne l'est pas : ni les noms ni les temps ne se correspondent")
    elif avant["reduite"] and apres["reduite"]:
        dits.append("constructions réduites : un nom raccourci peut désigner une autre fonction d'une version à l'autre")
    if avant["ralenti"] != apres["ralenti"]:
        dits.append(f"freins différents : {avant['ralenti'] or 'aucun'} avant, {apres['ralenti'] or 'aucun'} après")
    dits += [f"le profil d'{quand} est incomplet : sa fin manque" for quand, f in (("avant", avant), ("après", apres)) if f["coupee"]]
    if avant["commit"] and apres["commit"] and avant["commit"][:8] == apres["commit"][:8] and not (avant["modifie"] or apres["modifie"]):
        dits.append("le même commit des deux côtés : un écart ne vient pas du code")
    return [x for x in dits if x]


# ── Les fils ───────────────────────────────────────────────────────────────────────────────────


def _cle(n):
    """Celles qui n'ont pas de nom ne se distinguent que par leur ligne, qui bouge : toutes celles d'un fichier comptent ensemble."""
    nom = noms.SANS_NOM if n.nom.startswith(noms.SANS_NOM[:-1]) else n.nom
    return nom + (f" {n.fichier}" if n.fichier else "")


class Cote:
    """Un fil d'un côté : pour chaque fonction, sa part de la durée de l'enregistrement, en propre et en tout, et l'incertitude de chacune."""

    def __init__(self, lu, fil):
        vue, self.titre = Vue(fil, lu["debut"], lu["fin"]), fil.titre
        duree = lu["fin"] - lu["debut"]
        temps, carres = {"propre": {}, "total": {}}, {"propre": {}, "total": {}}
        for x, v in vue.temps.items():
            pile = [_cle(vue.noms[n]) for n in vue.noeuds(x)]
            if not pile or vue.noms[x] == fonctions.AU_REPOS:
                continue
            for sorte, lesquelles in (("propre", pile[:1]), ("total", set(pile))):
                for f in lesquelles:
                    temps[sorte][f] = temps[sorte].get(f, 0) + v
                    carres[sorte][f] = carres[sorte].get(f, 0) + vue.carres[x]
        self.parts = {s: {f: v / duree for f, v in lot.items()} for s, lot in temps.items()}
        self.bruits = {s: {f: math.sqrt(v) / duree for f, v in lot.items()} for s, lot in carres.items()}
        # Une fonction absente d'un côté a pu y tourner entre deux échantillons : un échantillon d'incertitude.
        self.pas, self.occupe, self.bruit = vue.pas / duree, (vue.total - vue.repos) / duree, math.sqrt(sum(carres["propre"].values())) / duree

    def mesure(self, sorte, f):
        return self.parts[sorte].get(f, 0), self.bruits[sorte].get(f, self.pas)

    def commun(self, autre):
        """La part de temps que ces deux fils passent dans les mêmes fonctions."""
        ici, la = self.parts["total"], autre.parts["total"]
        return sum(min(v, la[f]) for f, v in ici.items() if f in la)


def _genre(titre):
    nom, _, n = titre.rpartition(" ")
    return nom if nom and n.isdigit() else titre


def apparier(avant, apres):
    """[(fil d'avant, fil d'après)], et ceux qui restent seuls. Deux fils vont ensemble s'ils sont du même genre ; entre plusieurs workers, ceux qui passent le
    plus de temps dans les mêmes fonctions d'abord."""
    possibles = sorted(((a.commun(b), -i, -j) for i, a in enumerate(avant) for j, b in enumerate(apres) if _genre(a.titre) == _genre(b.titre)), reverse=True)
    pris, ensemble = (set(), set()), []
    for _, i, j in possibles:
        if -i not in pris[0] and -j not in pris[1]:
            pris[0].add(-i)
            pris[1].add(-j)
            ensemble.append((avant[-i], apres[-j]))
    return sorted(ensemble, key=lambda x: -max(x[0].occupe, x[1].occupe)), [a for i, a in enumerate(avant) if i not in pris[0]], [b for j, b in enumerate(apres) if j not in pris[1]]


# ── Les écarts ─────────────────────────────────────────────────────────────────────────────────


def _ecart(avant, apres):
    """{avant, apres, ecart, bruit, annonce} de deux (part, incertitude) ; `bruit` : ce qu'un écart doit dépasser."""
    (a, da), (b, db) = avant, apres
    bruit = SIGMAS * math.hypot(da, db)
    return {"avant": round(a, 5), "apres": round(b, 5), "ecart": round(b - a, 5), "bruit": round(bruit, 5), "annonce": abs(b - a) > max(bruit, PART, RELATIF * max(a, b))}


def du_fil(avant, apres, tri="propre", combien=20, cherche=""):
    """Les fonctions de ces deux fils dont l'écart sort du bruit, la plus changée d'abord ; `tues` : combien n'en sortent pas."""
    lignes, tues = [], 0
    for f in sorted(set(avant.parts["total"]) | set(apres.parts["total"])):
        if cherche.lower() not in f.lower():
            continue
        dit = {"fonction": f, **{s: _ecart(avant.mesure(s, f), apres.mesure(s, f)) for s in TRIS}}
        if dit["propre"]["annonce"] or dit["total"]["annonce"]:
            lignes.append({**dit, "seule": "" if f in avant.parts["total"] and f in apres.parts["total"] else "apres" if f in apres.parts["total"] else "avant"})
        else:
            tues += 1
    autre = TRIS[tri == "propre"]
    lignes.sort(key=lambda x: (not x[tri]["annonce"], -abs(x[tri]["ecart"]), -abs(x[autre]["ecart"]), x["fonction"]))
    return {"fil": avant.titre, "fil_apres": apres.titre, "occupe": _ecart((avant.occupe, avant.bruit), (apres.occupe, apres.bruit)), "fonctions": lignes[:combien], "de_plus": max(0, len(lignes) - combien), "tues": tues}


def comparer(avant, lu_avant, apres, lu_apres, fil="", tri="propre", combien=20, cherche=""):
    """Tout ce qu'il y a à en dire. `avant`, `apres` : les fiches ; `lu_…` : les traces lues (lab/lire_trace.py)."""
    fils_avant, fils_apres = ([Cote(lu, f) for f in lu["fils"] if fil.lower() in f.titre.lower()] for lu in (lu_avant, lu_apres))
    if not fils_avant or not fils_apres:
        raise RuntimeError(f"aucun fil de ce nom des deux côtés : {fil[:40]}. Avant : {', '.join(f.titre for f in lu_avant['fils'])} ; après : {', '.join(f.titre for f in lu_apres['fils'])}")
    ensemble, partis, venus = apparier(fils_avant, fils_apres)
    seul = lambda c: {"fil": c.titre, "occupe": round(c.occupe, 5)}  # noqa: E731
    return {"conditions": conditions(avant, apres), "reserve": SEUL_PASSAGE, "unite": "part de la durée de l'enregistrement", "seuils": {"sigmas": SIGMAS, "part": PART, "relatif": RELATIF},
            "fils": [du_fil(a, b, tri, combien, cherche) for a, b in ensemble], "seuls_avant": [seul(c) for c in partis], "seuls_apres": [seul(c) for c in venus]}  # fmt: skip


def annonces(dit):
    """Y a-t-il un écart à annoncer ?"""
    return any(x["occupe"] > PART for x in dit["seuls_avant"] + dit["seuls_apres"]) or any(f["fonctions"] or f["occupe"]["annonce"] for f in dit["fils"])


# ── En clair ───────────────────────────────────────────────────────────────────────────────────


def _pc(x):
    return f"{100 * x:.1f}".replace(".", ",")


def _colonne(x):
    """« 3,2 → 5,1 +1,9 », ou « 3,2 → 3,3 = » quand l'écart est dans le bruit."""
    signe = f"{'+' if x['ecart'] > 0 else '−'}{_pc(abs(x['ecart']))}" if x["annonce"] else "="
    return f"{_pc(x['avant']):>6} → {_pc(x['apres']):<5}{signe:>6}"


def en_clair(dit, avant, apres):
    lignes = [f"avant : {avant['nom']} ({avant['id']}), {' · '.join(fiches.en_clair(avant))}", f"après : {apres['nom']} ({apres['id']}), {' · '.join(fiches.en_clair(apres))}"]
    lignes += [f"Attention, {x}." for x in dit["conditions"]]
    lignes += [f"Chaque nombre : % de la durée de l'enregistrement. « = » : l'écart ne sort pas du bruit d'échantillonnage ({SIGMAS} écarts types), de {_pc(PART)} % de la durée, ou de {RELATIF:.0%} de sa valeur."]
    for f in dit["fils"]:
        o = f["occupe"]
        lignes += ["", f"{f['fil']}{'' if f['fil'] == f['fil_apres'] else ' (après : ' + f['fil_apres'] + ')'} : occupé {_colonne(o).strip()}"]
        if f["fonctions"]:
            lignes.append(f"  {'propre':^22}  {'total':^22}")
        mot = {"": "", "avant": "  (plus là)", "apres": "  (nouvelle)"}
        lignes += [f"  {_colonne(x['propre'])}  {_colonne(x['total'])}  {x['fonction']}{mot[x['seule']]}" for x in f["fonctions"]]
        lignes.append(f"  {'et ' + str(f['de_plus']) + ' de plus (--nombre) ; ' if f['de_plus'] else ''}{f['tues']} sans écart à annoncer")
    for cle, mot in (("seuls_avant", "avant"), ("seuls_apres", "après")):
        lignes += [f"{x['fil']} : n'existe qu'{mot}, occupé {_pc(x['occupe'])} %" for x in dit[cle]]
    return [*lignes, "", f"À garder en tête : {dit['reserve']}."]
