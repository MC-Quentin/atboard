"""Où mène un nom de Rust : du chemin qu'écrit un fichier à un autre fichier du même dépôt, par les règles de Cargo.

Une caisse a une racine (`src/lib.rs`, `src/main.rs`, chacun des `tests/*.rs`…). Le module `a::b` y est `a/b.rs` ou `a/b/mod.rs`. Un nom se suit
donc de dossier en dossier, aussi loin qu'un fichier le porte : « crate::a::b::faire » mène à `a/b.rs`, et ce qu'aucun fichier ne porte est dans
celui d'avant. C'est lu. Une autre caisse se reconnaît à ce que dit le manifeste : son dossier (`path`), ou celui que dit l'espace de travail,
c'est lu ; son seul nom, que porte aussi une caisse d'ici, c'est supposé, car elle peut venir d'ailleurs."""

from atboard.impact import paquets
from atboard.impact.lieux import IMPORT, NOM, PAQUET, au_dessus, dossier_de, joindre

PROGRAMMES = ("src/bin", "tests", "examples", "benches")  # chaque fichier, ou le `main.rs` de chaque dossier, y est une caisse


class Caisses:
    def __init__(self, chemins, siens):
        self.chemins = chemins
        self._par_dossier = {p.dossier: p for p in siens if p.genre == paquets.RUST}
        self._par_nom = {}
        for p in self._par_dossier.values():
            self._par_nom.setdefault(p.nom, p)
        self._espaces = {p.dossier: p.entrees["espace"] for p in siens if "espace" in p.entrees}
        self._offertes, self._racines, self._suivis, self._rust = {}, {}, {}, None

    # ── Les caisses ────────────────────────────────────────────────────────────────────────────

    def _caisse(self, dossier):
        """Celle qui contient ce dossier, ou None."""
        return next((self._par_dossier[d] for d in au_dessus(dossier) if d in self._par_dossier), None)

    def _lib(self, p):
        """Le fichier par où l'on y entre depuis une autre, ou None."""
        dite = joindre(p.dossier or ".", p.entrees["lib"][1] or "src/lib.rs")
        return dite if dite in self.chemins else None

    def _dites(self, p):
        """{nom dans son manifeste: (Paquet, genre du lien)} : celles du dépôt dont elle dit dépendre."""
        out, espace = {}, next(((d, self._espaces[d]) for d in au_dessus(p.dossier) if d in self._espaces), None)
        for nom, (caisse, chemin, herite) in p.entrees["caisses"].items():
            base = p.dossier
            if herite and espace and nom in espace[1]:
                base, (caisse, chemin, _) = espace[0], espace[1][nom]
            la = self._par_dossier.get(joindre(base or ".", chemin)) if chemin else None
            if la or (la := self._par_nom.get(caisse) if caisse and not chemin else None):
                out[nom] = la, IMPORT if chemin else NOM, caisse != nom
        return out

    def voulues(self, p):
        return [la for la, _, _ in self._dites(p).values()]

    def _offre(self, p):
        """{nom dans le code: (Paquet, genre du lien)}. « ma-caisse » s'y écrit `ma_caisse`, ou du nom que se donne sa bibliothèque."""
        if p.dossier not in self._offertes:
            nom = lambda la: (la.entrees["lib"][0] or la.nom).replace("-", "_")  # noqa: E731
            self._offertes[p.dossier] = {nom(p): (p, IMPORT), **{(dit if renomme else nom(la)).replace("-", "_"): (la, genre) for dit, (la, genre, renomme) in self._dites(p).items()}}
        return self._offertes[p.dossier]

    def _racine(self, chemin):
        """(le dossier où commencent les modules de sa caisse, le fichier racine) ; « » : plusieurs s'y partagent, ou aucun."""
        dossier = dossier_de(chemin)
        if dossier not in self._racines:
            self._racines[dossier] = self._chercher(dossier)
        base, racine, siennes = self._racines[dossier]
        return (dossier, chemin) if chemin in siennes else (base, racine)

    def _chercher(self, dossier):
        """(ce dossier, sa racine, les fichiers d'ici qui en sont une eux-mêmes)."""
        p = self._caisse(dossier)
        base = p.dossier if p else ""
        ou = lambda *noms: "/".join(filter(None, [base, *noms]))  # noqa: E731
        programmes, dites = {ou(x) for x in PROGRAMMES}, {}
        for dit in (*p.entrees["bins"], p.entrees["lib"][1]) if p else ():
            if (x := joindre(base or ".", dit) if dit else None) in self.chemins:
                dites.setdefault(dossier_de(x), []).append(x)
        ordinaires = lambda d: [x for nom in ("lib.rs", "main.rs") if (x := f"{d}/{nom}".lstrip("/")) in self.chemins] if not p or d == ou("src") or dossier_de(d) in programmes else []  # noqa: E731
        siennes = {*dites.get(dossier, ()), *ordinaires(dossier), ou("build.rs")}
        if dossier in programmes:
            siennes.update(x for x in self._voisins(dossier) if not x.endswith("/mod.rs"))
        for d in au_dessus(dossier):
            if racines := [*dites.get(d, ())[-1:], *ordinaires(d)]:
                return d, racines[0], siennes
            if d in programmes:
                return d, "", siennes
            if d == base:
                break
        return (ou("src") if f"{dossier}/".startswith(f"{ou('src')}/") else dossier), "", siennes

    def _voisins(self, dossier):
        if self._rust is None:
            self._rust = {}
            for x in self.chemins:
                if x.endswith(".rs"):
                    self._rust.setdefault(dossier_de(x), []).append(x)
        return self._rust.get(dossier, ())

    # ── Les modules ────────────────────────────────────────────────────────────────────────────

    def _module(self, dossier):
        """Le fichier du module dont ce dossier porte la suite."""
        return next((x for x in (f"{dossier}.rs", f"{dossier}/mod.rs") if x in self.chemins), None) if dossier else None

    def _suivre(self, dossier, noms, sinon):
        """Le fichier que nomme ce chemin depuis ce dossier, aussi loin qu'un fichier le porte."""
        cle = dossier, tuple(noms)
        if cle not in self._suivis:
            self._suivis[cle] = next((x for n in range(len(noms), 0, -1) if (x := self._module("/".join([dossier, *noms[:n]]).lstrip("/")))), None)
        return self._suivis[cle] or sinon

    def liens(self, chemin, cites):
        """[(genre, vers)] de ce que ce fichier nomme, dans l'ordre."""
        ici, (base, racine) = dossier_de(chemin), self._racine(chemin)
        siens = ici if chemin == racine or chemin.rpartition("/")[2] == "mod.rs" else chemin.removesuffix(".rs")
        p, out = self._caisse(ici), []
        offre = self._offre(p) if p else {}
        for cite in cites:
            geste, espace, dit = cite.partition(" ")
            if espace:
                vers = self._suivre(siens, dit.split("::"), None) if geste == "mod" else joindre(ici or ".", dit)
                out += [(IMPORT, vers)] if vers in self.chemins else []
                continue
            noms = cite.split("::")
            if noms[0] == "crate":
                vers = self._suivre(base, noms[1:], racine)
            elif noms[0] in ("self", "super"):
                vers = self._relatif(chemin, siens, noms, base, racine)
            elif noms[0] and self._module(f"{siens}/{noms[0]}".lstrip("/")):
                vers = self._suivre(siens, noms, chemin)
            else:
                out += self._ailleurs(offre, base, noms if noms[0] else ["", *noms[1:]])
                continue
            out += [(IMPORT, vers)] if vers else []
        return out

    def _relatif(self, chemin, dossier, noms, base, racine):
        sinon, reste = chemin, noms[1:] if noms[0] == "self" else noms
        while reste and reste[0] == "super":
            if dossier == base:  # au-dessus de la racine, il n'y a rien
                return None
            dossier, reste = dossier_de(dossier), reste[1:]
            sinon = racine if dossier == base else self._module(dossier)
        return self._suivre(dossier, reste, sinon)

    def _ailleurs(self, offre, base, noms):
        """Une autre caisse ; sinon, un module à la racine de celle-ci : les `use` de l'édition 2015 partent de là, et rien d'autre ne le dit."""
        seule = not noms[0]
        noms = noms[1:] if seule else noms
        if vu := offre.get(noms[0]) if noms else None:
            la, genre = vu
            if lib := self._lib(la):
                return [(genre, self._suivre(dossier_de(lib), noms[1:], lib))]
            return [(PAQUET, f"{la.dossier}/")] if la.dossier else []
        vers = None if seule or not noms else self._suivre(base, noms, None)
        return [(NOM, vers)] if vers else []
