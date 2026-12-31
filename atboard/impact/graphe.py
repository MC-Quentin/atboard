"""Qui utilise quoi, à un commit : ses fichiers, leurs liens dans les deux sens, le composant de chacun.

Un composant est un paquet (le dossier d'un manifeste) ; là où il n'y en a pas, un dossier, au premier étage où le code se partage (paquets.py,
`decouper`) ; le module du projet peut les nommer (projet.py).

L'index d'un commit se garde. Pour le suivant, un fichier inchangé ne se relit pas (son numéro d'objet dit qu'il est le même), et un import ne se
cherche de nouveau que si un fichier arrivé ou parti peut changer sa réponse. Tout vient de git, par lots, et des bornes tiennent un dépôt démesuré : passé l'une d'elles, l'index le dit (`coupe`) au lieu de se taire."""

import sys
import threading

from atboard.impact import imports, lieux, paquets, projet, resoudre
from atboard.impact.lieux import au_dessus, dossier_de
from atboard.memoire import arbre
from atboard.socle import cache

FICHIERS_MAX = 30000  # fichiers de code lus
GARDES = 3  # index gardés, et moins s'ils font à eux tous plus de `FICHIERS_MAX` fichiers : le service a 300 Mo pour tout ce qu'il fait
OCTETS_FICHIER = 512 << 10  # au-delà, c'est du code construit, ou des données
OCTETS_TOUT = 256 << 20
CITES_TOUT = 500_000
LOT = 4 << 20
MONTRES = 300  # liens d'un fichier rendus à la page
_lus = cache.Recents(FICHIERS_MAX + 5000)  # (objet, façon de lire) → ce qu'on y a lu, pour tous les commits


class Index:
    def __init__(self, commit, avant=None):
        ordinaires, presents = arbre.fichiers(commit)
        self.commit, self.coupe = commit, False
        self.fichiers = {sys.intern(f.chemin): sys.intern(f.blob) for f in ordinaires}  # les mêmes d'un index à l'autre, gardés une fois
        del ordinaires
        self.lus, manifestes, tsconfigs = self._lire()
        self._siens = [paquets.Paquet(dossier_de(c), genre, nom, c, frozenset(veut), entrees) for c, (genre, nom, veut, entrees) in manifestes.items()]
        self._tsconfigs = tsconfigs
        self.carte = self._carte(self.fichiers)
        if avant:
            self.carte.reprendre(avant.carte)
        dit = projet.demander(commit, self.fichiers, presents)
        self._noms, self.raisons, self._calcules, self._source, self.controles = dit.noms, dit.raisons, dit.calcules, dit.source, dit.controles
        self._composants, self._ensemble, self._etages = {}, None, None
        self.liens = {chemin: liens for chemin, lu in self.lus.items() if lu.cites and chemin not in self._calcules and (liens := self.carte.liens(chemin, lu))}
        self._du_projet(dit)
        self.carte.repris = {}
        for (de, vers), genre in [*self._declares().items(), *dict.fromkeys(self.raisons, lieux.PROJET).items()]:
            self.liens[de] = (*(x for x in self.liens.get(de, ()) if x[1] != vers), (genre, vers))
        self._surs, self._supposes = {}, {}  # {ce qui est utilisé: [par qui]}
        for de, liens in self.liens.items():
            for genre, vers in liens:
                (self._surs if genre in lieux.SURS else self._supposes).setdefault(vers, []).append(de)

    def _du_projet(self, dit):
        """Son graphe, à la place de ce que l'outil lirait ; d'un fichier changé depuis, seulement si l'outil ne sait pas le lire."""
        self.liens.update((chemin, liens) for chemin, liens in dit.calcules.items() if liens)
        self.liens.update((chemin, liens) for chemin, liens in dit.doutes.items() if liens and chemin not in dit.calcules and not self.lisible(chemin))
        for chemin in dit.calcules:
            self.lus[chemin] = (self.lus.get(chemin) or imports.Lu(imports.langue(chemin)[0], True))._replace(lue=True, calcule=False)

    def _raison(self, de, vers, genre):
        return self.raisons.get((de, vers), "") or (self._source if genre == lieux.GRAPHE or genre == lieux.PROJET and de in self._calcules else "")

    def _carte(self, fichiers):
        carte = resoudre.Carte(fichiers, self._siens, {})
        carte.tsconfigs = resoudre.raccourcis(self._tsconfigs, carte.nommes)
        return carte

    # ── Lire ───────────────────────────────────────────────────────────────────────────────────

    def _lire(self):
        """({chemin: Lu}, {manifeste: ce qu'il dit}, {tsconfig: ce qu'il dit}), sans relire un contenu déjà connu."""
        code, manifestes, tsconfigs, voulus = {}, {}, {}, []
        for chemin, blob in self.fichiers.items():
            if paquets.ecarte(chemin):
                continue
            nom = chemin.rpartition("/")[2]
            if paquets.est_un_manifeste(chemin):
                if nom in paquets.LECTEURS:
                    voulus.append((chemin, (blob, nom), paquets.lire, manifestes))
                else:
                    manifestes[chemin] = paquets.PIP if nom == "setup.py" else "", "", (), {}
            elif paquets.est_un_tsconfig(chemin):
                voulus.append((chemin, (blob, "tsconfig"), lambda _, octets: paquets.lire_tsconfig(octets), tsconfigs))
            dite, lisible = imports.langue(chemin)
            if lisible and ".min." not in nom:
                voulus.append((chemin, (blob, imports.extension(chemin)), imports.lire, code))
            elif dite:
                code[chemin] = imports.Lu(dite, False)
        if len(voulus) > FICHIERS_MAX:
            voulus, self.coupe = voulus[:FICHIERS_MAX], True
        connus = {cle: _lus[cle] for _, cle, _, _ in voulus if cle in _lus}
        for lot in self._lots([x for x in voulus if x[1] not in connus]):
            contenus = arbre.lire(list(dict.fromkeys(cle[0] for _, cle, _, _ in lot)))
            for chemin, cle, lire, _ in lot:
                if cle not in connus and cle[0] in contenus:
                    connus[cle] = lire(chemin, contenus[cle[0]])
        cites = 0
        for chemin, cle, _, ou in voulus:
            lu = connus.get(cle)
            if cle in connus:
                _lus[cle] = lu  # redevient récent
            if ou is code:
                lu = lu or imports.Lu(imports.langue(chemin)[0], False)  # trop long, ou illisible
                cites += len(lu.cites)
                if cites > CITES_TOUT:
                    lu, self.coupe = lu._replace(lue=False, cites=()), True
            if lu:
                ou[chemin] = lu
        return code, manifestes, tsconfigs

    def _lots(self, neufs):
        """Ce qui se lit d'un coup : jamais tout le dépôt en mémoire à la fois."""
        poids, lot, pris, reste = arbre.tailles(list(dict.fromkeys(cle[0] for _, cle, _, _ in neufs))), [], 0, OCTETS_TOUT
        for x in neufs:
            octets = poids.get(x[1][0], OCTETS_FICHIER + 1)
            if octets > OCTETS_FICHIER:
                continue
            if octets > reste:
                self.coupe = True
                continue
            if lot and pris + octets > LOT:
                yield lot
                lot, pris = [], 0
            lot.append(x)
            pris, reste = pris + octets, reste - octets
        if lot:
            yield lot

    def _declares(self):
        """Les paquets qui disent dépendre d'un autre du dépôt sans qu'un import lu le montre : le lien va du manifeste au dossier entier."""
        voulus = {}
        for p in self._siens:
            for autre in self.carte.voulus(p) if p.dossier else ():
                if autre.dossier and autre.dossier != p.dossier:
                    voulus[p.dossier, autre.dossier] = p.manifeste
        if voulus:
            de_qui = {d: self.carte.paquet_de(d) for d in {dossier_de(c) for c in self.fichiers}}
            for de, liens in self.liens.items():
                for _, vers in liens:
                    voulus.pop((de_qui[dossier_de(de)], vers[:-1] if vers.endswith("/") else de_qui[dossier_de(vers)]), None)
        return {(manifeste, f"{autre}/"): lieux.MANIFESTE for (_, autre), manifeste in voulus.items()}

    # ── Ce qu'on lui demande ───────────────────────────────────────────────────────────────────

    def composant(self, chemin):
        """Le nom de celui qui contient ce fichier, ou ce « dossier/ ». Vide : la racine du dépôt."""
        dossier = chemin[:-1] if chemin.endswith("/") else dossier_de(chemin)
        if chemin in self._noms:
            return self._noms[chemin]
        if dossier not in self._composants:
            if self._etages is None:
                self._etages = paquets.decouper(self.lus, self.carte.paquets)
            nomme = next((self._noms[f"{d}/"] for d in au_dessus(dossier) if f"{d}/" in self._noms), None) if self._noms else None
            etage = self.carte.paquet_de(dossier) or next((d for d in au_dessus(dossier) if d in self._etages), None)
            self._composants[dossier] = nomme or etage or dossier.partition("/")[0]
        return self._composants[dossier]

    def paquet(self, composant):
        """Le nom que donne son manifeste à ce composant ; vide : il n'en a pas."""
        return next((p.nom for p in self.carte.paquets.get(composant, ()) if p.nom), "") if composant else ""

    def ou(self, composant):
        """Son dossier, pour l'ouvrir ; vide : la racine, ou un nom que le projet donne à des fichiers épars."""
        return composant if composant in self.carte.paquets or composant not in self._noms.values() else next((c[:-1] for c, nom in self._noms.items() if nom == composant and c.endswith("/")), "")

    def lisible(self, chemin):
        """Ses imports ont-ils été lus ? D'un fichier retiré, son nom dit seulement s'ils pouvaient l'être."""
        lu = self.lus.get(chemin) or imports.Lu(*imports.langue(chemin))
        return bool(lu.lue and lu.langue) or chemin in self._calcules

    def usagers(self, noeud, surs):
        """Qui utilise ce fichier, ou un dossier qui le contient, par un lien lu (`surs`) ou supposé."""
        table, ou = (self._surs if surs else self._supposes), noeud[:-1] if noeud.endswith("/") else dossier_de(noeud)
        if not noeud.endswith("/"):
            yield from table.get(noeud, ())
        for dossier in au_dessus(ou):
            yield from table.get(f"{dossier}/", ())

    def genre(self, de, vers):
        """(le genre du lien de l'un à l'autre, ou au dossier qui le contient, ce qu'en dit le projet)."""
        for genre, x in self.liens.get(de, ()):
            if x == vers or x.endswith("/") and vers.startswith(x):
                return genre, self._raison(de, x, genre)
        return "", ""

    def encore(self, retires):
        """{fichier retiré: [ceux qui l'importent encore]} : des imports qui ne mènent plus nulle part, et y menaient avec lui."""
        out = {}
        if retires:
            carte = self._carte({**self.fichiers, **dict.fromkeys(retires, "")})
            carte.reprendre(self.carte)
            for de, lu in self.lus.items():
                for genre, vers in carte.liens(de, lu) if lu.cites else ():
                    if vers in retires and genre in lieux.SURS:
                        out.setdefault(vers, []).append(de)
        return out

    def fiche(self, chemin):
        """Un fichier : ce qu'il utilise, qui l'utilise. None : il n'est pas dans ce commit."""
        if chemin not in self.fichiers:
            return None
        lu = self.lus.get(chemin) or imports.Lu(imports.langue(chemin)[0], False)
        utilise = [{"chemin": vers, "genre": genre, "raison": self._raison(chemin, vers, genre)} for genre, vers in self.liens.get(chemin, ())]
        par = []
        for de in dict.fromkeys(x for surs in (True, False) for x in self.usagers(chemin, surs) if x != chemin):
            genre, raison = self.genre(de, chemin)
            par.append({"chemin": de, "genre": genre, "raison": raison})
        return {
            "chemin": chemin, "commit": self.commit, "composant": self.composant(chemin), "langue": lu.langue, "lue": lu.lue, "calcule": lu.calcule, "test": paquets.est_un_test(chemin),
            "utilise": utilise[:MONTRES], "utilise_total": len(utilise), "utilise_par": par[:MONTRES], "utilise_par_total": len(par),
        }  # fmt: skip


    def composants(self):
        """({composant: [ses fichiers, {langage: combien}]}, {(composant, composant): [liens lus, liens supposés]}). Se calcule une fois."""
        if self._ensemble is None:
            siens, entre = {}, {}
            for chemin in self.fichiers:
                x = siens.setdefault(self.composant(chemin), [0, {}])
                x[0] += 1
                if chemin in self.lus and (langue := self.lus[chemin].langue):
                    x[1][langue] = x[1].get(langue, 0) + 1
            for de, liens in self.liens.items():
                ici = self.composant(de)
                for genre, vers in liens:
                    if (la := self.composant(vers)) != ici:
                        entre.setdefault((ici, la), [0, 0])[genre not in lieux.SURS] += 1
            self._ensemble = siens, entre
        return self._ensemble


_gardes, _verrou = {}, threading.Lock()  # {commit: Index}, le plus récemment demandé à la fin


def de(commit):
    """L'index de ce commit, bâti sur le dernier. Un seul se bâtit à la fois."""
    with _verrou:
        vu = _gardes.pop(commit, None)
        if not vu:
            _alleger(GARDES - 1)
            vu = Index(commit, avant=next(reversed(_gardes.values()), None))
        _gardes[commit] = vu
        _alleger(GARDES)
        return vu


def pret(commit):
    return commit in _gardes


def _alleger(combien):
    while len(_gardes) > combien or len(_gardes) > 1 and sum(len(i.fichiers) for i in _gardes.values()) > FICHIERS_MAX:
        del _gardes[next(iter(_gardes))]
