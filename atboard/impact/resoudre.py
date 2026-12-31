"""Où mène un import : du texte écrit dans un fichier à un autre fichier du même dépôt.

Un chemin se cherche dans la liste des fichiers du commit, jamais sur le disque : ce qui n'y est pas (une bibliothèque installée, `../..` hors du
dépôt) ne donne aucun lien. Chaque lien porte son genre, qui dit s'il est lu ou supposé :

    import      lu : l'import est écrit, et mène à ce fichier
    projet      dit par le module du projet (docs/modules.md)
    entree      supposé : l'import nomme un paquet dont l'entrée n'est pas dans le dépôt (elle se construit) ; ce fichier est sans doute sa source
    paquet      supposé : l'import nomme ce paquet, et rien ne dit lequel de ses fichiers
    nom         supposé : rien ne dit où chercher ce nom, et un seul endroit du dépôt le porte
    manifeste   supposé : ce paquet dit dépendre de l'autre, et aucun import lu ne le montre

`vers` finit par « / » quand c'est un dossier entier."""

import itertools
import posixpath
import sys

from atboard.impact import paquets
from atboard.impact.imports import PYTHON

IMPORT, PROJET, ENTREE, PAQUET, NOM, MANIFESTE = "import", "projet", "entree", "paquet", "nom", "manifeste"
SURS = (IMPORT, PROJET)
SUFFIXES = (".ts", ".tsx", ".d.ts", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte", ".json")
ECRIT_JS = {".js": (".ts", ".tsx", ".d.ts", ".jsx"), ".jsx": (".tsx",), ".mjs": (".mts", ".d.mts"), ".cjs": (".cts", ".d.cts")}  # TypeScript importe par le nom du fichier construit
CONSTRUITS = {"dist", "build", "lib", "out", "output", "es", "esm", "cjs", "umd", "types"}
MOTIFS = 100  # motifs « * » regardés dans un manifeste
PROLONGE = 6  # tsconfig qui en prolonge un autre, et ainsi de suite


def joindre(*morceaux):
    """Un chemin du dépôt, ou None s'il en sort. « » : sa racine."""
    chemin = posixpath.normpath(posixpath.join(*morceaux))
    return None if chemin.startswith(("../", "/")) or chemin == ".." else "" if chemin == "." else chemin


def dossier_de(chemin):
    return chemin.rpartition("/")[0]


def au_dessus(dossier):
    """Ce dossier, puis ceux qui le contiennent, jusqu'à la racine (« »)."""
    while dossier:
        yield dossier
        dossier = dossier_de(dossier)
    yield ""


class Carte:
    """Les fichiers d'un commit et ce qui sert à s'y retrouver : paquets, raccourcis, dossiers où Python cherche."""

    def __init__(self, chemins, siens, tsconfigs):
        self.chemins, self.tsconfigs, self._vus, self._bases, self._entrees = chemins, tsconfigs, {}, {}, {}
        self.repris = {}  # les réponses d'une autre carte, tant que celle-ci se remplit (`reprendre`)
        self.paquets = {}  # {dossier: [Paquet]} : un dossier peut porter deux manifestes
        self.nommes = {}  # {(genre, nom): Paquet}
        for p in siens:
            self.paquets.setdefault(p.dossier, []).append(p)
            if p.nom:
                self.nommes.setdefault((p.genre, p.nom), p)
        python = [p.dossier for p in siens if p.genre == paquets.PIP]
        self._racines = {"", "src", *python, *(f"{d}/src".lstrip("/") for d in python)}
        self._offrent, self._ailleurs = {}, {}
        for chemin in chemins:
            if chemin.endswith((".py", ".pyi")):
                self._situer(chemin.split("/"))

    def _situer(self, etages):
        for n in range(len(etages)):
            if (racine := "/".join(etages[:n])) in self._racines:
                self._offrent.setdefault(etages[n].partition(".")[0], set()).add(racine)
        if etages[-1] == "__init__.py" and len(etages) > 1:
            self._ailleurs.setdefault(etages[-2], set()).add("/".join(etages[:-2]))

    def reprendre(self, autre):
        """Les réponses d'une autre carte que rien, entre les deux, n'a pu changer : celles qui ne nomment aucun fichier arrivé ou parti. Un
        paquet, nommé ou désigné par son dossier, se cherche toujours de nouveau : son entrée peut s'appeler n'importe comment."""
        if self.paquets != autre.paquets:
            return
        bouge = {mot for chemin in self.chemins.keys() ^ autre.chemins.keys() for x in chemin.split("/")[-2:] for mot in (x.partition(".")[0],)}
        python = "__init__" not in bouge and self._offrent == autre._offrent  # sinon, Python ne cherche plus aux mêmes endroits
        bouge |= {d.rpartition("/")[2].partition(".")[0] for d in self.paquets}
        for cle, vu in autre._vus.items():
            _, cite, est_python = cle
            if est_python:
                nom = cite[0].rpartition(".")[2]  # vide (« from .. import x ») : le dossier visé n'est pas nommé
                if python and nom and nom not in bouge and bouge.isdisjoint(cite[1]):
                    self.repris[cle] = vu
            elif cite.startswith(("./", "../")):
                nom = cite.partition("?")[0].rpartition("/")[2].partition(".")[0]
                if nom and nom not in bouge:
                    self.repris[cle] = vu

    def paquet_de(self, dossier):
        """Le dossier du paquet qui contient celui-ci, ou None. Un manifeste à la racine réunit le dépôt, il n'y découpe rien."""
        return next((d for d in au_dessus(dossier) if d and d in self.paquets), None)

    def liens(self, chemin, lu):
        """((genre, vers), …) de ce que ce fichier importe, dans l'ordre où il l'écrit."""
        out, dossier = {}, sys.intern(dossier_de(chemin))
        for cite in lu.cites:
            cle = dossier, cite, lu.langue == PYTHON
            if cle not in self._vus:
                vu = self.repris.get(cle)
                self._vus[cle] = vu if vu is not None else tuple(self._python(dossier, *cite) if cle[2] else self._javascript(dossier, cite))
            for lien in self._vus[cle]:
                if lien[1] != chemin and (lien[1] not in out or out[lien[1]][0] not in SURS):  # lu une fois suffit
                    out[lien[1]] = lien
        return tuple(out.values())

    # ── Python ─────────────────────────────────────────────────────────────────────────────────

    def _module(self, base):
        return next((x for x in (f"{base}/__init__.py", f"{base}.py", f"{base}.pyi", f"{base}/__init__.pyi") if x in self.chemins), None)

    def _depuis(self, racine, etages, noms):
        """Les fichiers que charge cet import, cherché depuis ce dossier. Les `__init__.py` seulement traversés n'en sont pas : tout fichier d'un
        dossier semblerait sinon dépendre de tous les autres."""
        base = "/".join(filter(None, [racine, *etages]))
        siens = [self._module(f"{base}/{nom}".lstrip("/")) for nom in noms if nom != "*"]
        if not noms or "*" in noms or None in siens:  # un nom qui n'est pas un fichier est dans le module lui-même
            siens.append(self._module(base) if base else None)
        return [x for x in dict.fromkeys(siens) if x]

    def _base(self, dossier):
        """D'où Python voit ce fichier : le premier dossier au-dessus qui n'est pas un paquet."""
        if dossier not in self._bases:
            self._bases[dossier] = next(d for d in au_dessus(dossier) if not d or f"{d}/__init__.py" not in self.chemins)
        return self._bases[dossier]

    def _python(self, dossier, module, noms):
        nom = module.lstrip(".")
        etages = [x for x in nom.split(".") if x]
        if niveau := len(module) - len(nom):
            lieu = joindre(dossier or ".", "../" * (niveau - 1) or ".")
            return [(IMPORT, x) for x in self._depuis(lieu, etages, noms)] if lieu is not None else []
        if not etages:
            return []
        if trouves := self._depuis(self._base(dossier), etages, noms):
            return [(IMPORT, x) for x in trouves]
        if etages[0] in sys.stdlib_module_names:  # celui de Python passe devant tout autre
            return []
        offrent = self._offrent.get(etages[0], ())
        proches = [r for d in au_dessus(dossier) for r in (f"{d}/src".lstrip("/"), d) if r in offrent]
        for racine in proches or (offrent if len(offrent) == 1 else ()):
            if trouves := self._depuis(racine, etages, noms):
                return [(IMPORT, x) for x in trouves]
        ailleurs = self._ailleurs.get(etages[0], ())
        return [(NOM, x) for racine in ailleurs for x in self._depuis(racine, etages, noms)] if len(ailleurs) == 1 else []

    # ── JavaScript, TypeScript ─────────────────────────────────────────────────────────────────

    def _fichier(self, base):
        """Le fichier que désigne ce chemin écrit sans son extension, avec celle du fichier construit, ou par son dossier."""
        if not base:
            return next((f"index{s}" for s in SUFFIXES if f"index{s}" in self.chemins), None)
        if base in self.chemins:
            return base
        tronc, point, ext = base.rpartition(".")
        essais = [tronc + s for s in ECRIT_JS.get(point + ext, ())] + [base + s for s in SUFFIXES] + [f"{base}/index{s}" for s in SUFFIXES]
        return next((x for x in essais if x in self.chemins), None)

    def _javascript(self, dossier, cite):
        cite = cite.partition("?")[0]
        if cite.startswith(".") and cite.split("/")[0] in (".", ".."):
            lieu = joindre(dossier or ".", cite)
            trouve = lieu is not None and self._fichier(lieu)
            return [(IMPORT, trouve)] if trouve else self._entree(lieu) if lieu and lieu in self.paquets else []
        if cite.startswith("#") and (vu := self._interne(dossier, cite)):
            return [(IMPORT, vu)]
        if vu := self._raccourci(dossier, cite):
            return [(IMPORT, vu)]
        morceaux = cite.split("/")
        n = 2 if cite.startswith("@") else 1
        if p := self.nommes.get((paquets.NPM, "/".join(morceaux[:n]))):
            return self._entree(p.dossier, "/".join(morceaux[n:]))
        if cite.startswith(("@/", "~/", "/")):  # un raccourci d'usage, réglé dans la configuration d'un outil qui ne se lit pas
            suite = cite.partition("/")[2]
            for d in au_dessus(dossier):
                if (d in self.paquets or not d) and (vu := next((x for ou in ("src", "") if (x := self._fichier(posixpath.normpath(posixpath.join(d, ou, suite))))), None)):
                    return [(NOM, vu)]
        return []

    def _selon(self, table, cle):
        """[ce que dit `exports`, `imports` ou `paths` pour cette clé] : la clé exacte, sinon le motif « * » le plus précis."""
        if cle in table:
            return list(paquets.chemins_dits(table[cle]))
        motifs = [m.partition("*") for m in itertools.islice((m for m in table if m.count("*") == 1), MOTIFS)]
        voulus = [(a, b) for a, _, b in motifs if cle.startswith(a) and cle.endswith(b) and len(cle) >= len(a) + len(b)]
        if not voulus:
            return []
        a, b = max(voulus, key=lambda x: len(x[0]))
        return [x.replace("*", cle[len(a):len(cle) - len(b)]) for x in paquets.chemins_dits(table[f"{a}*{b}"])]

    def _interne(self, dossier, cite):
        """« #outils » : ce que le paquet se nomme à lui-même (`imports`)."""
        for d in au_dessus(dossier):
            for p in self.paquets.get(d, ()):
                if isinstance(table := p.entrees.get("imports"), dict):
                    return next((vu for x in self._selon(table, cite) if (lieu := joindre(d or ".", x)) and (vu := self._fichier(lieu))), None)
        return None

    def _raccourci(self, dossier, cite):
        """Les `paths` et le `baseUrl` du tsconfig le plus proche qui en a."""
        for d in au_dessus(dossier):
            for base, paths in self.tsconfigs.get(d, ()):
                lieux = [joindre(base or ".", x) for x in self._selon(paths, cite)] or [joindre(base or ".", cite)]
                if vu := next((vu for lieu in lieux if lieu and (vu := self._fichier(lieu))), None):
                    return vu
        return None

    def _entree(self, dossier, suite=""):
        """Le fichier par où l'on entre dans un paquet du dépôt."""
        if (dossier, suite) not in self._entrees:
            self._entrees[dossier, suite] = self._entrer(dossier, suite)
        return self._entrees[dossier, suite]

    def _entrer(self, dossier, suite):
        dits, ouvertes = [], {}
        for p in [p for p in self.paquets[dossier] if p.genre == paquets.NPM]:
            exports = p.entrees.get("exports")
            ouvertes = exports if isinstance(exports, dict) and any(k.startswith(".") for k in exports) else {".": exports} if exports else {}
            dits += self._selon(ouvertes, f"./{suite}" if suite else ".")
            if not suite:
                dits += [x for cle in ("source", "module", "main", "types", "typings", "svelte") for x in paquets.chemins_dits(p.entrees.get(cle))]
        lieux = [lieu for x in dits if (lieu := joindre(dossier or ".", x.lstrip("/")))]
        if vu := next((vu for lieu in lieux if (vu := self._fichier(lieu))), None):
            return [(IMPORT, vu)]
        if not ouvertes and (vu := self._fichier(joindre(dossier or ".", suite))):
            return [(IMPORT if suite or not dits else ENTREE, vu)]
        for lieu in [*map(self._source, lieux), joindre(dossier or ".", "src", suite), joindre(dossier or ".", suite)]:
            if lieu and (vu := self._fichier(lieu)):
                return [(ENTREE, vu)]
        return [(PAQUET, f"{dossier}/")] if dossier else []

    def _source(self, lieu):
        """« ui/dist/esm/index.js » → « ui/src/index »."""
        etages = lieu.split("/")
        ou = next((n for n, x in enumerate(etages) if x in CONSTRUITS), None)
        if ou is None:
            return None
        reste = [x for x in etages[ou:] if x not in CONSTRUITS]
        return "/".join([*etages[:ou], "src", *reste[:-1], reste[-1].partition(".")[0]]) if reste else None


def raccourcis(lus, nommes):
    """{dossier: [(d'où partent les cibles, {motif: cibles})]} des tsconfig qui en disent, ceux qu'ils prolongent compris."""
    def suivre(chemin, reste=PROLONGE):
        lu = lus.get(chemin)
        if not lu or not reste:
            return None
        suites, base, paths = lu
        ici = dossier_de(chemin)
        if base is not None or paths:
            return joindre(ici or ".", base or "."), paths
        for suite in suites:
            if suite.startswith("."):
                vers = joindre(ici or ".", suite)
            else:
                n = 2 if suite.startswith("@") else 1
                p = nommes.get((paquets.NPM, "/".join(suite.split("/")[:n])))
                vers = p and joindre(p.dossier or ".", "/".join(suite.split("/")[n:]) or "tsconfig.json")
            trouve = vers and (suivre(vers, reste - 1) or suivre(f"{vers}.json", reste - 1))
            if trouve:
                return trouve
        return None

    out = {}
    for chemin in sorted(lus, key=lambda c: (c.rpartition("/")[2] not in ("tsconfig.json", "jsconfig.json"), c)):
        if (vu := suivre(chemin)) and vu[0] is not None:
            out.setdefault(dossier_de(chemin), []).append(vu)
    return out
