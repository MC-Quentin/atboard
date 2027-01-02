"""Où part le temps d'une trace, pour un agent : les fonctions les plus lourdes, qui les appelle, ce qu'elles appellent, fil par fil, sur tout
l'enregistrement ou un intervalle. Les mêmes échantillons que dans l'afficheur, comptés de la même façon : chacun vaut jusqu'au suivant.

Ce sont des estimations : une fonction plus courte que le pas entre deux échantillons peut ne pas s'y voir, et leur nombre n'est pas un nombre d'appels."""

import array
import itertools

from atboard.lab import importer
from atboard.lab.importer import AU_REPOS

ELLE_MEME, PERSONNE = "(elle-même)", "(personne : elle commence la pile)"
PAREILLES = 12  # noms proposés quand plusieurs répondent


def _nommer(n):
    return n.nom + (f" {n.fichier}" + (f":{n.ligne}" if n.ligne else "") if n.fichier else "")


class Vue:
    """Un fil, de `de` à `a` (µs de Chrome) : le temps de chaque nœud, et sa pile."""

    def __init__(self, fil, de, a):
        self.fil, self.noms = fil, {x: importer.nom_v8(c, ()) for x, c in fil.cadres.items()}
        self.temps, self.carres, pas = {}, {}, array.array("d")  # par nœud : sa durée ; la somme des carrés de ses échantillons, dont vient l'incertitude
        bout = max(fil.fin or 0, fil.heures[-1])
        for x, d, f in zip(fil.vus, fil.heures, itertools.chain(itertools.islice(fil.heures, 1, None), (bout,)), strict=True):
            if (ici := min(f, a) - max(d, de)) > 0:
                self.temps[x] = self.temps.get(x, 0) + ici
                self.carres[x] = self.carres.get(x, 0) + ici * ici
                pas.append(f - d)
        self.pas = sorted(pas)[len(pas) // 2] if pas else 0
        self.total = sum(self.temps.values())
        self.repos = sum(v for x, v in self.temps.items() if self.noms.get(x) == AU_REPOS)

    def noeuds(self, x):
        """Ce nœud et ceux qui l'appellent, le plus profond d'abord ; la racine n'en est pas une."""
        faite, vus = [], set()
        while x in self.noms and x not in vus:
            vus.add(x)
            if self.noms[x].nom != "(root)":
                faite.append(x)
            x = self.fil.parents.get(x)
        return faite

    def pile(self, x):
        """Les fonctions de ce nœud, la plus profonde d'abord."""
        return [_nommer(self.noms[n]) for n in self.noeuds(x)]

    def piles(self):
        for x, v in self.temps.items():
            if (p := self.pile(x)) and self.noms[x] != AU_REPOS:
                yield p, v

    def entete(self):
        return {"fil": self.fil.titre, "duree": _ms(self.total), "occupe": _ms(self.total - self.repos), "pas": _ms(self.pas)}


def _ms(us):
    return round(us / 1000, 3)


def _choisir(lu, voulu):
    vus = [f for f in lu["fils"] if not voulu or voulu.lower() in f.titre.lower()]
    if exact := [f for f in vus if f.titre.lower() == voulu.lower()]:
        vus = exact
    if not vus:
        raise RuntimeError(f"aucun fil de ce nom : {voulu[:40]}. Ceux de cette trace : {', '.join(f.titre for f in lu['fils'])}")
    return vus


def vues(lu, fil="", de=None, a=None):
    """Les fils voulus, entre ces deux instants, en secondes depuis le début de l'enregistrement."""
    debut, fin = lu["debut"] + 1e6 * (de or 0), lu["fin"] if a is None else lu["debut"] + 1e6 * a
    if not debut < fin or debut >= lu["fin"]:
        raise RuntimeError(f"cet intervalle est vide : l'enregistrement va de 0 à {(lu['fin'] - lu['debut']) / 1e6:.2f} s")
    return [Vue(f, debut, fin) for f in _choisir(lu, fil)]


def lourdes(vue, tri="propre", combien=20, cherche=""):
    """[{fonction, propre, total, part, part_total}], en ms. Une fonction qui s'appelle elle-même ne compte pas deux fois son total."""
    propre, total = {}, {}
    for p, v in vue.piles():
        propre[p[0]] = propre.get(p[0], 0) + v
        for f in set(p):
            total[f] = total.get(f, 0) + v
    lignes = [{"fonction": f, "propre": _ms(propre.get(f, 0)), "total": _ms(t), "part": round(propre.get(f, 0) / vue.total, 4), "part_total": round(t / vue.total, 4)} for f, t in total.items() if cherche.lower() in f.lower()]
    return sorted(lignes, key=lambda x: (-x[tri], -x["total"], x["fonction"]))[:combien]


def trouver(toutes, dite):
    """Le nom entier de la fonction que ce mot désigne dans ces fils. RuntimeError : aucune, ou plusieurs, et lesquelles."""
    poids = {}
    for vue in toutes:
        for p, v in vue.piles():
            for f in set(p):
                poids[f] = poids.get(f, 0) + v
    for egale in (lambda f: f == dite, lambda f: f.partition(" ")[0] == dite, lambda f: dite.lower() in f.lower()):
        if vues_ := sorted(filter(egale, poids), key=lambda f: -poids[f]):
            break
    else:
        raise RuntimeError(f"aucune fonction de ce nom ici : {dite[:60]!r}")
    if len(vues_) > 1:
        raise RuntimeError(f"{len(vues_)} fonctions répondent à {dite[:60]!r}, redonne l'une d'elles entre guillemets : " + " ; ".join(vues_[:PAREILLES]))
    return vues_[0]


def autour(vue, fonction):
    """{propre, total, appelants, appeles} de cette fonction, en ms. Les appelants se partagent son total, ce qu'elle appelle aussi, elle comprise. Dans une
    récursion, l'appelant est celui du premier appel, et ce qu'elle appelle celui du dernier."""
    propre, total, appelants, appeles = 0, 0, {}, {}
    for p, v in vue.piles():
        if fonction not in p:
            continue
        bas, haut = p.index(fonction), len(p) - 1 - p[::-1].index(fonction)
        total += v
        propre += v if bas == 0 else 0
        dessous, dessus = p[bas - 1] if bas else ELLE_MEME, p[haut + 1] if haut + 1 < len(p) else PERSONNE
        appeles[dessous], appelants[dessus] = appeles.get(dessous, 0) + v, appelants.get(dessus, 0) + v
    if not total:
        return None
    classer = lambda d: [{"fonction": f, "temps": _ms(v), "part": round(v / total, 4)} for f, v in sorted(d.items(), key=lambda x: (-x[1], x[0]))]  # noqa: E731
    return {"propre": _ms(propre), "total": _ms(total), "appelants": classer(appelants), "appeles": classer(appeles)}


def nommes(lu, de=None, a=None, cherche="", combien=20):
    """Les intervalles que la page a nommés (`atboardLab`, `performance.measure`), les plus longs, en secondes depuis le début : de quoi choisir `--de` et `--a`."""
    zero = lu["debut"]
    bas, haut = zero + 1e6 * (de or 0), lu["fin"] if a is None else zero + 1e6 * a
    gardes = sorted((x for x in lu["nommes"] if x[2] >= bas and x[1] <= haut and cherche.lower() in x[0].lower()), key=lambda x: x[1] - x[2])[:combien]
    return [{"nom": nom, "de": round((d - zero) / 1e6, 4), "a": round((f - zero) / 1e6, 4), "duree": _ms(f - d), "fil": fil} for nom, d, f, fil in sorted(gardes, key=lambda x: x[1])]
