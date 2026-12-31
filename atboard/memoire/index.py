"""Toutes les notes d'un commit : où elles sont, qui cite qui, ce qui est à vérifier.

L'index se garde tant que la branche principale ne bouge pas. Quand elle avance, une note inchangée n'est pas relue (son numéro d'objet dit
qu'elle est la même), et l'histoire ne se lit que depuis le commit d'avant. Rien ne se calcule tant que personne n'ouvre la vue.

« À vérifier » n'est jamais « faux » : une note peut citer exprès ce qui n'existe plus. Une note caduque n'est pas vérifiée. Les PR se
comparent dans la page, qui sait déjà lesquelles sont fusionnées : ici, on relève seulement ce que la note en dit."""

import posixpath
import re
import subprocess
import threading
import urllib.parse

from atboard.memoire import arbre, dossiers, notes
from atboard.socle import commun

NOTES_MAX = 3000
OCTETS_NOTE = 256 << 10  # au-delà, une note se voit dans la liste, mais ne s'ouvre pas ici
OCTETS_TOUT = 12 << 20  # le texte gardé pour la recherche ; au-delà, les notes suivantes comme les trop longues
LOT = 4 << 20
CITES_MAX = 1500  # chemins introuvables cherchés dans l'histoire
AVIS_MAX = 500
NOTE, FICHIER, DOSSIER, ABSENTE, ABSENT, DEHORS = "note", "fichier", "dossier", "absente", "absent", "dehors"  # où mène un lien
RESULTATS = 60


def sans_echec(quoi, faire, sinon):
    """L'histoire est un plus : lente ou coupée, les notes se lisent quand même."""
    try:
        return faire()
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        commun.dire(f"mémoire, {quoi} : {type(exc).__name__} : {str(exc)[:200]}")
        return sinon


class Index:
    def __init__(self, commit, choisis, avant=None):
        ordinaires, self.presents = arbre.fichiers(commit)
        self.commit, self.choisis = commit, choisis
        self._dossiers = {posixpath.dirname(c) for c in self.presents}
        self.offerts = dossiers.offerts(f.chemin for f in ordinaires)
        self.deduits = dossiers.deduire(f.chemin for f in ordinaires)
        self.dossiers = self.deduits if choisis is None else choisis
        siennes = [f for f in ordinaires if dossiers.est_note(f.chemin) and dossiers.dans(f.chemin, self.dossiers)]
        self.coupe = len(siennes) > NOTES_MAX
        suite = avant if avant and arbre.descend(avant.commit, commit) else None  # la même histoire, prolongée
        self.notes = self._lire(siennes[:NOTES_MAX], avant.notes if avant else {})
        memes = suite if suite and suite.dossiers == self.dossiers else None
        self.dates = sans_echec("dates", lambda: {**(memes.dates if memes else {}), **arbre.dates(commit, self.dossiers, memes.commit if memes else "")}, {}) if self.notes else {}
        self._noms = {}
        for note in self.notes.values():
            for nom in {notes.cle(x) for x in (note.nom, note.titre, note.chemin.rpartition("/")[2][:-3])} - {""}:
                self._noms.setdefault(nom, []).append(note.chemin)
        self.liens = {chemin: {brut: self.resoudre(chemin, brut) for brut in note.liens} for chemin, note in self.notes.items()}
        self.citee_par = {}
        for chemin, liens in self.liens.items():
            for cible in {vers for genre, vers in liens.values() if genre == NOTE} - {chemin}:
                self.citee_par.setdefault(cible, []).append(chemin)
        self.vus = {}  # {chemin introuvable: a-t-il existé ?}
        self.avis = self._verifier(suite)

    def _lire(self, siennes, connues):
        lues = {f.chemin: connues[f.chemin] for f in siennes if f.chemin in connues and connues[f.chemin].blob == f.blob and connues[f.chemin].lue}
        neuves = [f for f in siennes if f.chemin not in lues]
        poids, reste = arbre.tailles([f.blob for f in neuves]), OCTETS_TOUT - sum(len(n.plie) for n in lues.values())
        lots, pris = [[]], 0
        for f in neuves:
            octets = poids.get(f.blob, OCTETS_NOTE + 1)
            if octets > OCTETS_NOTE or octets > reste:
                lues[f.chemin] = notes.sans_la_lire(f.chemin, f.blob)
                continue
            if pris + octets > LOT:
                lots.append([])
                pris = 0
            lots[-1].append(f)
            pris, reste = pris + octets, reste - octets
        for lot in lots:
            contenus = arbre.lire([f.blob for f in lot])
            lues.update((f.chemin, notes.lire(f.chemin, f.blob, contenus.get(f.blob, b""))) for f in lot)
        return {f.chemin: lues[f.chemin] for f in siennes}

    # ── Les liens ──────────────────────────────────────────────────────────────────────────────

    def resoudre(self, de, brut):
        """(genre, où il mène) de ce lien, tel qu'il est écrit dans la note `de`."""
        dossier = posixpath.dirname(de)
        if brut.startswith("[["):
            return self._nommee(de, dossier, brut[2:-2].split("#")[0].strip())
        cible = urllib.parse.unquote(re.split(r"[?#]", brut, maxsplit=1)[0])
        chemin = posixpath.normpath(cible.lstrip("/") if cible.startswith("/") else posixpath.join(dossier, cible))
        if chemin.split("/")[0] == "..":
            return DEHORS, ""
        for essai in (chemin, f"{chemin}.md"):
            if essai in self.notes:
                return NOTE, essai
        if chemin == "." or chemin in self._dossiers:
            return DOSSIER, "" if chemin == "." else chemin
        if chemin in self.presents:
            return FICHIER, chemin
        return ABSENTE if dossiers.est_note(chemin) else ABSENT, chemin

    def _nommee(self, de, dossier, nom):
        if not nom:  # « [[#section]] » : cette note
            return NOTE, de
        if "/" in nom or dossiers.est_note(nom):
            for base in (posixpath.join(dossier, nom), nom.lstrip("/")):
                for essai in (posixpath.normpath(base), f"{posixpath.normpath(base)}.md"):
                    if essai in self.notes:
                        return NOTE, essai
        trouvees = self._noms.get(notes.cle(re.sub(r"\.md$", "", nom.rpartition("/")[2], flags=re.I)))
        if trouvees:  # du même dossier d'abord, sinon la moins enfouie
            return NOTE, min(trouvees, key=lambda c: (posixpath.dirname(c) != dossier, c.count("/"), c))
        return ABSENTE, nom

    # ── À vérifier ─────────────────────────────────────────────────────────────────────────────

    def _verifier(self, suite):
        avis, cherches = [], []
        for chemin, note in self.notes.items():
            if note.statut == notes.CADUC:
                continue
            avis += [{"chemin": chemin, "genre": "note" if genre == ABSENTE else "fichier", "quoi": brut} for brut, (genre, _) in self.liens[chemin].items() if genre in (ABSENTE, ABSENT)]
            cherches += [(chemin, cite, lieux) for cite in note.chemins if (lieux := self._lieux(chemin, cite)) and not lieux & self.presents]
        cherches = self._introuvables(cherches)
        self.vus = self._ont_existe({lieu for _, _, lieux in cherches for lieu in lieux}, suite)
        avis += [{"chemin": chemin, "genre": "chemin", "quoi": cite} for chemin, cite, lieux in cherches if any(self.vus.get(lieu) for lieu in lieux)]
        return avis[:AVIS_MAX]

    @staticmethod
    def _lieux(de, cite):
        """Où ce chemin peut mener : depuis la racine du dépôt, ou depuis le dossier de la note."""
        dossier = posixpath.dirname(de)
        bases = (dossier,) if cite.startswith(("./", "../")) else ("", dossier)
        lieux = {posixpath.normpath(posixpath.join(base, cite)) for base in bases}
        return {lieu for lieu in lieux if lieu != "." and lieu.split("/")[0] not in ("..", "")}

    def _introuvables(self, cherches):
        """Sans ceux qui se terminent comme un chemin présent : on écrit souvent « js/page.js » pour « site/js/page.js »."""
        fins = {}
        voulus = {cite.rstrip("/").rpartition("/")[2] for _, cite, _ in cherches}
        for present in self.presents:
            if (base := present.rpartition("/")[2]) in voulus:
                fins.setdefault(base, []).append("/" + present)
        ailleurs = lambda cite: any(p.endswith("/" + cite.rstrip("/")) for p in fins.get(cite.rstrip("/").rpartition("/")[2], ()))  # noqa: E731
        return [x for x in cherches if not ailleurs(x[1])]

    def _ont_existe(self, lieux, suite):
        """{chemin: un commit l'a retiré un jour}. Ce que l'index d'avant sait déjà ne se cherche que dans les commits arrivés depuis."""
        lieux = sorted(lieux)[:CITES_MAX]
        connus = {lieu: suite.vus[lieu] for lieu in lieux if lieu in suite.vus} if suite else {}
        neufs, jamais = [x for x in lieux if x not in connus], [x for x, existe in connus.items() if not existe]
        partis = sans_echec("chemins cités", lambda: arbre.disparus(self.commit, neufs) | (arbre.disparus(self.commit, jamais, suite.commit) if jamais else set()), set())
        return {lieu: connus.get(lieu) or lieu in partis for lieu in lieux}

    # ── Ce que la page en lit ──────────────────────────────────────────────────────────────────

    def carte(self, note):
        """Une note dans une liste."""
        return {"chemin": note.chemin, "titre": note.titre, "nom": note.nom, "description": note.description, "genre": note.genre, "statut": note.statut, "statut_dit": note.statut_dit,
                "date": self.dates.get(note.chemin), "modifiee": note.modifiee, "lue": note.lue}  # fmt: skip

    def citent(self, chemin):
        """[Note] : celles qui citent ce fichier, par un lien ou par son chemin, même sans son début (« js/page.js » pour « site/js/page.js »)."""
        dit = lambda note, cite: chemin in self._lieux(note.chemin, cite) or "/" in cite and chemin.endswith(f"/{cite}")  # noqa: E731
        return [note for note in self.notes.values() if note.chemin != chemin and (any(vers == chemin for _, vers in self.liens[note.chemin].values()) or any(dit(note, cite) for cite in note.chemins))]

    def chercher(self, demande):
        """[{chemin, extrait}] : les notes où sont tous ces mots, dans leur titre, leur description ou leur texte ; les plus parlantes d'abord."""
        mots, trouvees = notes.plier(notes.propre(demande.encode())).split()[:8], []
        for note in self.notes.values() if mots else ():
            titre, dit = notes.plier(f"{note.titre} {note.nom} {note.chemin}"), notes.plier(f"{note.description} {note.genre}")
            ou = [0 if mot in titre else 1 if mot in dit else 2 if mot in note.plie else 3 for mot in mots]
            if 3 not in ou:
                trouvees.append((sum(ou), -(self.dates.get(note.chemin) or 0), note, next((mot for mot, x in zip(mots, ou) if x == 2), "")))
        trouvees.sort(key=lambda x: x[:2])
        gardees = trouvees[:RESULTATS]
        textes = arbre.lire(sorted({note.blob for _, _, note, mot in gardees if mot}))
        return {"total": len(trouvees), "resultats": [{"chemin": note.chemin, "extrait": self._extrait(note, mot, textes.get(note.blob)) if mot else ""} for _, _, note, mot in gardees]}

    @staticmethod
    def _extrait(note, mot, octets):
        corps, ou = notes.decouper(notes.propre(octets or b""))[1], note.plie.find(mot)  # la même place dans les deux : `plier` garde les longueurs
        de, a = max(0, ou - 60), ou + len(mot) + 100
        return f"{'…' if de else ''}{' '.join(corps[de:a].split())}{'…' if a < len(corps) else ''}"


_garde, _verrou = {"index": None}, threading.Lock()


def courant():
    """L'index de la branche principale telle qu'elle est maintenant. Un seul se bâtit à la fois ; les autres demandes l'attendent."""
    voulu = arbre.tete(), dossiers.choisis()
    with _verrou:
        garde = _garde["index"]
        if not garde or (garde.commit, garde.choisis) != voulu:
            garde = _garde["index"] = Index(*voulu, avant=garde)
        return garde
