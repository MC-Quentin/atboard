"""L'arbre d'un profil : qui appelle qui, et combien chacun prend LUI-MÊME. Tout le reste (temps total, parts, classement) s'en déduit.

Un nœud ne porte que son temps propre, en microsecondes entières (en octets pour la mémoire) : la somme de tous les propres est donc
exactement celle de l'arbre, sans arrondi. Le nœud 0 est la racine ; son propre est ce que rien ne nomme. Un parent vient toujours avant ses
enfants : une seule passe à rebours donne les totaux."""

from atboard.lab.noms import PETITS, Nom

PROFONDEUR = 120  # au-delà, ce qui suit se compte dans « (petits postes) », sous le dernier nœud permis
EN_COURS = 256  # intervalles d'un même fil ouverts à la fois : au-delà, un de plus se compte sans se chronométrer
_PETITS = Nom(PETITS)


class Arbre:
    def __init__(self):
        self.parents, self.noms, self.propre, self.appels, self._rang, self._index = [-1], [None], [0], [0], [0], {}

    def enfant(self, parent, nom):
        """Le nœud de ce nom sous ce parent ; le même à chaque fois."""
        if self._rang[parent] >= PROFONDEUR:
            nom = _PETITS
            if self.noms[parent] == nom:
                return parent
        cle = (parent, nom)
        ici = self._index.get(cle)
        if ici is None:
            ici = self._index[cle] = len(self.parents)
            self.parents.append(parent)
            self.noms.append(nom)
            self.propre.append(0)
            self.appels.append(0)
            self._rang.append(self._rang[parent] + 1)
        return ici

    def chemin(self, noms):
        ici = 0
        for nom in noms:
            ici = self.enfant(ici, nom)
        return ici

    def somme(self):
        return sum(self.propre)

    def fermer(self, duree):
        """Ce que rien ne nomme, dans cette durée, revient à la racine. Rend ce qui en dépasse : des durées déclarées qui se recouvrent."""
        nomme = self.somme() - self.propre[0]
        self.propre[0] = max(0, duree - nomme)
        return max(0, nomme - duree)


def totaux(parents, propre):
    """Le total de chaque nœud : le sien, et celui de tout ce qu'il appelle."""
    dits = list(propre)
    for k in range(len(parents) - 1, 0, -1):
        dits[parents[k]] += dits[k]
    return dits


def des_intervalles(lot, arbre=None, debut=None, fin=None):
    """(arbre, chevauchements) de ces intervalles d'UN fil : [(nom, début, fin)], en microsecondes, dans n'importe quel ordre.

    Chaque instant revient à l'intervalle commencé le dernier parmi ceux qui durent encore : emboîtés, ils font l'arbre des appels. Deux
    intervalles qui se chevauchent sans s'emboîter ne se comptent pas deux fois ; le second sort de sous le premier quand celui-ci finit, et le
    relevé dit combien de fois c'est arrivé. `debut`, `fin` : ce qui en sort est coupé."""
    arbre = arbre or Arbre()
    bas, haut = (-float("inf") if debut is None else debut), (float("inf") if fin is None else fin)
    vus = sorted(((max(d, bas), min(f, haut), k) for k, (_, d, f) in enumerate(lot) if f >= d and f >= bas and d <= haut), key=lambda x: (x[0], -x[1], x[2]))
    pile, ici, chevauches = [], 0, 0  # pile : [nom, fin, nœud], du plus ancien au plus récent

    def avancer(jusqua):
        nonlocal ici, chevauches
        while pile:
            k = min(range(len(pile)), key=lambda i: (pile[i][1], -i))  # le premier à finir ; à égalité, le plus récent
            fin_k = pile[k][1]
            if fin_k > jusqua:
                break
            arbre.propre[pile[-1][2]] += fin_k - ici
            ici = fin_k
            del pile[k]
            if k < len(pile):  # il finit avant ceux qu'il portait
                chevauches += 1
                for i in range(k, len(pile)):
                    pile[i][2] = arbre.enfant(pile[i - 1][2] if i else 0, pile[i][0])
        if pile:
            arbre.propre[pile[-1][2]] += jusqua - ici
        ici = jusqua

    for d, f, k in vus:
        avancer(d)
        noeud = arbre.enfant(pile[-1][2] if pile else 0, lot[k][0])
        arbre.appels[noeud] += 1
        if len(pile) >= EN_COURS:
            chevauches += 1
            continue
        pile.append([lot[k][0], f, noeud])
    if pile:
        avancer(max(x[1] for x in pile))
    return arbre, chevauches


def reunir(passages):
    """Les arbres de plusieurs passages en un seul : {parents, noms, propre: [une colonne par passage], appels}. Un nœud absent d'un passage y vaut zéro."""
    tous = Arbre()
    colonnes, appels = [], []
    for un in passages:
        vers = [0]
        for k in range(1, len(un.parents)):
            vers.append(tous.enfant(vers[un.parents[k]], un.noms[k]))
        colonne = {}
        for k, ici in enumerate(vers):
            colonne[ici] = colonne.get(ici, 0) + un.propre[k]
            appels.extend([0] * (len(tous.parents) - len(appels)))
            appels[ici] += un.appels[k]
        colonnes.append(colonne)
    n = len(tous.parents)
    return {"parents": tous.parents, "noms": tous.noms, "propre": [[c.get(k, 0) for k in range(n)] for c in colonnes], "appels": appels + [0] * (n - len(appels))}


def borner(dit, limite):
    """(le même arbre en `limite` nœuds environ, combien ont été réunis). Les plus gros restent ; les autres deviennent « (petits postes) » sous
    leur parent. Aucune microseconde ne se perd."""
    parents, n = dit["parents"], len(dit["parents"])
    if n <= limite:
        return dit, 0
    poids = totaux(parents, [sum(x) for x in zip(*dit["propre"], strict=True)])
    # Un parent pèse au moins autant que ses enfants et vient avant eux : l'ordre (poids, rang) ne garde jamais un enfant sans son parent.
    gardes = set(sorted(range(n), key=lambda k: (-poids[k], k))[:max(1, limite)]) | {0}
    neuf = Arbre()
    neuf._rang = [-PROFONDEUR]  # déjà borné en profondeur : « (petits postes) » a le droit d'être un cran plus bas
    vers, colonnes, appels = [0] * n, [{} for _ in dit["propre"]], {}
    for k in range(n):
        if k:
            parent = vers[parents[k]]
            vers[k] = neuf.enfant(parent, dit["noms"][k]) if k in gardes else parent if neuf.noms[parent] == _PETITS else neuf.enfant(parent, _PETITS)
        for colonne, propre in zip(colonnes, dit["propre"], strict=True):
            colonne[vers[k]] = colonne.get(vers[k], 0) + propre[k]
        appels[vers[k]] = appels.get(vers[k], 0) + dit["appels"][k]
    m = len(neuf.parents)
    return {"parents": neuf.parents, "noms": neuf.noms, "propre": [[c.get(k, 0) for k in range(m)] for c in colonnes], "appels": [appels.get(k, 0) for k in range(m)]}, n - len(gardes)
