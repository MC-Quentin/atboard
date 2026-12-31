"""Lire un profil enregistré ailleurs : par les outils de Chrome (.cpuprofile, trace), le Firefox Profiler, `perf script`, ou en piles repliées.

Le fichier n'est pas de confiance. Il est borné en taille, rien de ce qu'il contient ne s'exécute, et chaque nom passe par lab/noms.py. Un
champ qui manque ou ment donne « illisible », jamais une exception qui remonte. Les formats et leurs sources : docs/lab.md."""

import gzip
import json
import re
import time
import typing

from atboard.lab import noms, profils
from atboard.lab.arbre import Arbre, des_intervalles
from atboard.lab.noms import REPOS, Nom
from atboard.lab.profils import ECHANTILLONS, MEMOIRE, OCTETS, PROCESSEUR, TEMPS, Piste

OCTETS_ENVOI, OCTETS_LUS = 24 << 20, 64 << 20  # le fichier ; une fois décompressé
MEMOIRE_MAX = 1536 << 20  # celle du programme qui le lit pour la page
EVENEMENTS, NOEUDS_LUS = 3_000_000, 1_000_000
JOUR = 86_400_000_000  # µs : au-delà, ce n'est pas une durée

HORS_JS = Nom("(hors JavaScript)", "moteur")
RAMASSE = Nom("(ramasse-miettes)", "moteur")
AU_REPOS = Nom(REPOS)
SPECIAUX = {"(program)": HORS_JS, "(garbage collector)": RAMASSE, "(idle)": AU_REPOS}
FILS_CONNUS = {"CrRendererMain": "Fil principal", "GeckoMain": "Fil principal", "DedicatedWorker thread": "Worker", "DOM Worker": "Worker", "Compositor": "Compositeur"}


class Illisible(RuntimeError):
    """Ce fichier n'est pas un profil que le Lab sait lire."""


class Lu(typing.NamedTuple):
    origine: str  # l'outil : « chrome », « trace », « firefox », « perf », « piles »
    outil: str  # en clair
    pistes: list
    avertissements: list


# ── Le fichier ─────────────────────────────────────────────────────────────────────────────────


def _texte(chemin):
    try:
        with open(chemin, "rb") as f:
            debut = f.read(2)
            f.seek(0)
            octets = (gzip.GzipFile(fileobj=f) if debut == b"\x1f\x8b" else f).read(OCTETS_LUS + 1)
    except OSError as exc:  # gzip abîmé compris
        raise Illisible(f"le fichier ne se lit pas : {exc.strerror or 'archive abîmée'}") from None
    except (EOFError, ValueError):
        raise Illisible("le fichier ne se lit pas : archive abîmée") from None
    if len(octets) > OCTETS_LUS:
        raise Illisible(f"plus de {OCTETS_LUS >> 20} Mo une fois décompressé : enregistre moins longtemps")
    if octets.startswith(b"JSLB"):
        raise Illisible("profil Firefox au format binaire : enregistre-le en JSON depuis profiler.firefox.com")
    return octets.decode("utf-8", errors="replace").lstrip("\ufeff")


def lire(chemin, racines=()):
    """Le `Lu` de ce fichier, ou Illisible avec la raison. `racines` : les dossiers du projet, quand le profil vient de cette machine."""
    texte = _texte(chemin)
    if not texte.strip():
        raise Illisible("le fichier est vide")
    try:
        lu = _json(texte, racines) if texte.lstrip()[0] in "[{" else du_texte(texte)
    except Illisible:
        raise
    except RecursionError:
        raise Illisible("le fichier est trop profond pour être un profil") from None
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, OverflowError):
        raise Illisible("le fichier ressemble à un profil, mais il est abîmé ou d'un format trop différent") from None
    pistes = [p for p in lu.pistes if any(len(a.parents) > 1 for a, _, _ in p.passages)]
    if not pistes:
        raise Illisible("aucun échantillon dans ce profil")
    return lu._replace(pistes=pistes)


def _json(texte, racines):
    dit = json.loads(texte)
    if isinstance(dit, list) or isinstance(dit.get("traceEvents"), list):
        return de_la_trace(dit if isinstance(dit, list) else dit["traceEvents"])
    if isinstance(dit.get("nodes"), list) and "startTime" in dit:
        return Lu("chrome", "profil V8 (.cpuprofile)", [_piste_v8("fil", "Fil principal", dit["nodes"], dit.get("samples"), dit.get("timeDeltas"), dit["startTime"], dit.get("endTime"), racines)], [])
    if isinstance(dit.get("threads"), list) and isinstance(dit.get("meta"), dict):
        return de_firefox(dit)
    raise Illisible("ce JSON n'est ni une trace de Chrome, ni un .cpuprofile, ni un profil du Firefox Profiler")


def _duree(x):
    """Ce nombre de microsecondes, en entier et dans ses bornes."""
    x = float(x)
    if not 0 <= x <= JOUR:
        raise ValueError("durée hors bornes")
    return round(x)


# ── Chrome et Node ─────────────────────────────────────────────────────────────────────────────


def _nom_v8(cadre, racines):
    dit = cadre.get("functionName") or ""
    if dit in SPECIAUX:
        return SPECIAUX[dit]
    ligne = cadre.get("lineNumber")
    return noms.fonction(dit, cadre.get("url") or "", ligne + 1 if type(ligne) is int and ligne >= 0 else 0, racines=racines)


def _piste_v8(ident, titre, noeuds, echantillons, ecarts, debut, fin, racines=()):
    """La piste d'un profil de V8. Chaque échantillon vaut jusqu'au suivant ; sans échantillons datés, chacun vaut la même durée."""
    if len(noeuds) > NOEUDS_LUS:
        raise Illisible("trop de fonctions dans ce profil")
    connus = {n["id"]: n for n in noeuds}
    parents = {n["id"]: n["parent"] for n in noeuds if n.get("parent") in connus}
    parents.update((e, n["id"]) for n in noeuds for e in n.get("children") or ())
    a = Arbre()
    ici = {}

    def placer(x):
        """Le nœud de x, ses parents d'abord : un fichier peut les donner dans n'importe quel ordre, ou en rond."""
        chemin = []
        while x in connus and x not in ici:
            ici[x] = 0
            chemin.append(x)
            x = parents.get(x)
        noeud = ici.get(x, 0)
        for x in reversed(chemin):
            cadre = connus[x]["callFrame"]
            if cadre.get("functionName") != "(root)":
                noeud = a.enfant(noeud, _nom_v8(cadre, racines))
            ici[x] = noeud

    for x in connus:
        placer(x)
    if echantillons and ecarts:
        heures, heure = [], 0.0
        for e in ecarts[:len(echantillons)]:
            heure += float(e)
            heures.append(max(heure, heures[-1] if heures else 0.0))  # V8 rend parfois un écart négatif
        heures = [_duree(h) for h in heures]
        pas = sorted(b - c for c, b in zip(heures, heures[1:], strict=False))[len(heures) // 2 - 1] if len(heures) > 1 else 1000
        duree = max(_duree(fin - debut) if fin else 0, heures[-1] + (0 if fin else pas))
        for x, d, f in zip(echantillons, heures, [*heures[1:], duree], strict=False):
            a.propre[ici.get(x, 0)] += f - d
    else:
        comptes = {x: n.get("hitCount") or 0 for x, n in connus.items()}
        duree = _duree(fin - debut)
        tous = sum(comptes.values()) or 1
        pas = duree // tous
        for x, n in comptes.items():
            a.propre[ici[x]] += int(duree * n // tous)
    a.fermer(duree)
    return Piste(ident, titre, PROCESSEUR, "échantillons de V8", [(a, duree, None)], pas=max(1, pas))


def _titre_du_fil(nom, deja):
    """Le titre d'un fil, unique dans ce profil."""
    base = next((clair for debut, clair in FILS_CONNUS.items() if nom.startswith(debut)), noms.nettoyer(nom, 40) or "Fil sans nom")
    deja[base] = deja.get(base, 0) + 1
    return base if deja[base] == 1 else f"{base} {deja[base]}"


def _identifiant(titre):
    return "fil" if titre == "Fil principal" else f"fils:{titre}"


def de_la_trace(evenements):
    """Une trace de Chrome : ses échantillons de V8 (`Profile`, `ProfileChunk`) s'il y en a, sinon ses intervalles (`X`, `B` et `E`)."""
    if len(evenements) > EVENEMENTS:
        raise Illisible("trop d'événements dans cette trace : enregistre moins longtemps")
    fils, v8, intervalles = {}, {}, {}
    for e in evenements:
        if not isinstance(e, dict):
            continue
        sorte, nom, fil = e.get("ph"), e.get("name"), (e.get("pid"), e.get("tid"))
        if sorte == "M" and nom == "thread_name":
            fils[fil] = str(e["args"].get("name") or "")
        elif nom == "Profile":
            v8[e.get("pid"), e.get("id")] = {"fil": fil, "debut": e["args"]["data"].get("startTime") or e["ts"], "fin": None, "noeuds": [], "vus": [], "ecarts": []}
        elif nom == "ProfileChunk" and (p := v8.get((e.get("pid"), e.get("id")))):
            data = e["args"]["data"]
            dit = data.get("cpuProfile") or {}
            p["noeuds"] += dit.get("nodes") or []
            p["vus"] += dit.get("samples") or []
            p["ecarts"] += data.get("timeDeltas") or []
            p["fin"] = data.get("endTime") or dit.get("endTime") or p["fin"]
        elif sorte in ("X", "B", "E") and type(e.get("ts")) in (int, float):
            intervalles.setdefault(fil, []).append(e)
    deja, pistes = {}, []
    if v8 := {k: p for k, p in v8.items() if p["vus"] and p["noeuds"]}:
        for p in sorted(v8.values(), key=lambda p: -len(p["vus"])):
            titre = _titre_du_fil(fils.get(p["fil"], ""), deja)
            pistes.append(_piste_v8(_identifiant(titre), titre, p["noeuds"], p["vus"], p["ecarts"], p["debut"], p["fin"]))
        return Lu("trace", "trace de Chrome, échantillons de V8", profils.des_fils(pistes), [])
    lots = {fil: lot for fil, vus in intervalles.items() if (lot := _paires(vus))}
    if not lots:
        raise Illisible("cette trace n'a ni échantillon de JavaScript, ni intervalle : dans l'onglet Performances de Chrome, enregistre puis « Save profile »")
    debut, fin = min(d for lot in lots.values() for _, d, _ in lot), max(f for lot in lots.values() for _, _, f in lot)
    duree, chevauches = _duree(fin - debut), 0
    for fil, lot in sorted(lots.items(), key=lambda x: -len(x[1])):
        a, n = des_intervalles([(nom, round(d - debut), round(f - debut)) for nom, d, f in lot])
        chevauches += n
        a.fermer(duree)
        titre = _titre_du_fil(fils.get(fil, ""), deja)
        pistes.append(Piste(_identifiant(titre), titre, PROCESSEUR, "intervalles de la trace", [(a, duree, None)]))
    return Lu("trace", "trace de Chrome, intervalles", profils.des_fils(pistes), [f"{chevauches} intervalles se chevauchent sans s'emboîter"] if chevauches else [])


def _paires(vus):
    """[(Nom, début, fin)] des événements d'un fil : entiers (`X`), ou en deux moitiés (`B`, `E`) qui s'emboîtent."""
    lot, ouverts, connus = [], [], {}

    def nom(e):
        cle = str(e.get("name")), str(e.get("cat") or "").split(",")[0]
        if cle not in connus:
            connus[cle] = noms.fonction(cle[0], famille=cle[1])
        return connus[cle]

    for e in sorted(vus, key=lambda e: e["ts"]):
        if e["ph"] == "X":
            lot.append((nom(e), e["ts"], e["ts"] + _duree(e.get("dur") or 0)))
        elif e["ph"] == "B":
            ouverts.append((nom(e), e["ts"]))
        elif ouverts:
            n, d = ouverts.pop()
            lot.append((n, d, e["ts"]))
    return lot


# ── Firefox ────────────────────────────────────────────────────────────────────────────────────

IDLE = "Idle"
A_CATEGORIE, A_RESSOURCE, A_SOURCE, A_LIGNE = 1 << 2, 1 << 2, 1 << 3, 1 << 4  # les drapeaux des tables, depuis les versions 71 et 75


def de_firefox(dit):
    """Un profil enregistré depuis le Firefox Profiler, de l'ancien format (tables par fil) au nouveau (tables communes, drapeaux)."""
    if "preprocessedProfileVersion" not in dit["meta"]:
        raise Illisible("profil brut de Firefox : ouvre-le dans profiler.firefox.com, puis enregistre-le de là")
    commun_, deja, temps, memoire = dit.get("shared") or {}, {}, [], []
    categories = [c.get("name") if isinstance(c, dict) else "" for c in dit["meta"].get("categories") or []]
    intervalle = float(dit["meta"].get("interval") or 1)
    for fil in dit["threads"]:
        vus = fil.get("samples") or {}
        if not vus.get("stack"):
            continue
        lecteur = _Firefox({**commun_, **{k: v for k, v in fil.items() if v is not None}}, categories)
        nom = str(fil.get("name") or "")
        titre = _titre_du_fil(nom if fil.get("isMainThread") is not True or nom != "GeckoMain" else "GeckoMain", deja)
        piste = lecteur.piste(titre, vus, intervalle)
        (memoire if piste.unite == OCTETS else temps).append(piste)
    return Lu("firefox", "Firefox Profiler", [*profils.des_fils(temps), *memoire[:3]], [])


class _Firefox:
    def __init__(self, tables, categories):
        self.categories = categories
        self.mots = tables.get("stringArray") or tables.get("stringTable")
        self.piles, self.cadres, self.fonctions = tables["stackTable"], tables["frameTable"], tables["funcTable"]
        self.ressources, self.sources = tables.get("resourceTable") or {}, tables.get("sources") or {}
        self.connus = {}

    def _mot(self, k):
        return self.mots[k] if type(k) is int and 0 <= k < len(self.mots) else ""

    def _de_la_fonction(self, table, colonne, k, drapeau):
        """La valeur de cette colonne, ou None : absente, ou dite sans valeur par son drapeau."""
        vus = table.get(colonne)
        if vus is None or ("flags" in table and not table["flags"][k] & drapeau):
            return None
        return vus[k]

    def nom(self, f):
        if f not in self.connus:
            t = self.fonctions
            source = self._de_la_fonction(t, "source", f, A_SOURCE)
            ou = self._mot(self.sources["filename"][source]) if source is not None and source >= 0 else self._mot((t.get("fileName") or {f: None})[f])
            ressource, bibliotheque = self._de_la_fonction(t, "resource", f, A_RESSOURCE), ""
            if ressource is not None and ressource >= 0 and self.ressources["type"][ressource] == 1:  # une bibliothèque du système
                bibliotheque = noms.fichier("/" + self._mot(self.ressources["name"][ressource]))[1] or self._mot(self.ressources["name"][ressource])
            self.connus[f] = noms.fonction(self._mot(t["name"][f]), ou, self._de_la_fonction(t, "lineNumber", f, A_LIGNE) or 0, bibliotheque=bibliotheque)
        return self.connus[f]

    def _parent(self, k):
        if "prefixOffset" in self.piles:
            ecart = self.piles["prefixOffset"][k]
            return k - ecart if ecart else None
        p = self.piles["prefix"][k]
        return None if p is None or p < 0 else p

    def piste(self, titre, vus, intervalle):
        a, noeuds, repos = Arbre(), [], []
        n = self.piles.get("length") or len(self.piles["frame"])
        if n > NOEUDS_LUS:
            raise Illisible("trop de piles dans ce profil")
        for k in range(n):  # un parent vient toujours avant ses enfants
            parent, cadre = self._parent(k), self.piles["frame"][k]
            if parent is not None and not 0 <= parent < k:
                raise ValueError("pile en rond")
            noeuds.append(a.enfant(0 if parent is None else noeuds[parent], self.nom(self.cadres["func"][cadre])))
            c = self._de_la_fonction(self.cadres, "category", cadre, A_CATEGORIE)
            repos.append(repos[parent] if c is None and parent is not None else c is not None and 0 <= c < len(self.categories) and self.categories[c] == IDLE)
        piles, sorte = vus["stack"], vus.get("weightType") or "samples"
        poids = vus.get("weight") or [1] * len(piles)
        if sorte == "bytes":
            for pile, x in zip(piles, poids, strict=True):
                a.propre[0 if pile is None or pile < 0 else noeuds[pile]] += max(0, int(x))
            return Piste(f"memoire:{titre}", f"Mémoire, {titre}", MEMOIRE, "allocations relevées par Firefox", [(a, 0, None)], unite=OCTETS)
        if sorte == "tracing-ms":
            durees = [_duree(1000 * x) for x in poids]
            duree = sum(durees)
        else:
            heures = vus.get("time")
            if not heures:
                heures, t = [], 0.0
                for e in vus["timeDeltas"]:
                    t += e
                    heures.append(t)
            heures = [round(1000 * (t - heures[0])) for t in heures]
            fins = [*heures[1:], heures[-1] + round(1000 * intervalle)]
            durees, duree = [max(0, f - d) for d, f in zip(heures, fins, strict=True)], _duree(fins[-1])
        for pile, d in zip(piles, durees, strict=True):
            if pile is not None and pile >= 0:
                a.propre[a.enfant(0, AU_REPOS) if repos[pile] else noeuds[pile]] += d
        a.fermer(duree)
        return Piste(_identifiant(titre), titre, PROCESSEUR, "échantillons du Firefox Profiler", [(a, duree, None)], pas=max(1, round(1000 * intervalle)))


# ── Du texte : `perf script`, piles repliées ───────────────────────────────────────────────────

_ENTETE = re.compile(r"^(\S.*?)\s+(?:(\d+)/)?(\d+)\s+(?:\[\d+\]\s+)?(\d+\.\d+):\s+(?:(\d+)\s+)?(\S+?):(?:\s|$)")
_CADRE = re.compile(r"^\s+([0-9a-f]+)\s+(.*?)(?:\+0x[0-9a-f]+)?\s+\((.*)\)\s*$")
_REPLIEE = re.compile(r"^(.*\S)\s+(\d+(?:\.\d+)?)$")
_LIEU = re.compile(r"^(.*?) \(([^()]+?):(\d+)\)$")  # « fonction (fichier.py:12) », comme l'écrivent py-spy et d'autres
HORLOGES = ("cpu-clock", "task-clock")  # leur période est en nanosecondes de processeur


def du_texte(texte):
    premieres = [ligne for ligne in texte[:200_000].splitlines() if ligne.strip() and not ligne.startswith("#")][:50]
    if any(_ENTETE.match(ligne) for ligne in premieres):
        fils, unite = de_perf(texte)
        durees = {cle: sum(a.propre) for cle, (_, a, _, _) in fils.items()}
        vus = [x for _, _, d, f in fils.values() for x in (d, f)]
        ecoule = max(1, round(1e6 * (max(vus) - min(vus))))
        deja, pistes = {}, []
        for cle, (nom, a, _, _) in sorted(fils.items(), key=lambda x: -durees[x[0]]):
            titre = _titre_du_fil(nom, deja)
            pistes.append(Piste(_identifiant(titre), titre, PROCESSEUR, "échantillons de perf", [(a, reposer(a, ecoule) if unite == TEMPS else durees[cle], None)], unite=unite))
        return Lu("perf", "perf", profils.des_fils(pistes), [])
    a = Arbre()
    for ligne in texte.splitlines():
        if not (m := _REPLIEE.match(ligne)):
            continue
        a.propre[a.chemin(_replie(x) for x in m[1].split(";") if x)] += _duree(float(m[2]))
    if len(a.parents) == 1 or not a.somme():
        raise Illisible("ce fichier n'est ni un profil connu, ni des piles repliées (« a;b;c 12 », une par ligne)")
    return Lu("piles", "piles repliées", [Piste("fil", "Toutes les piles", PROCESSEUR, "piles repliées", [(a, a.somme(), None)], unite=ECHANTILLONS, pas=1)],
              ["des piles repliées ne disent ni la durée, ni le fil : les parts sont celles des échantillons"])  # fmt: skip


def reposer(a, ecoule):
    """La durée de ce fil : ce que `perf` n'a pas vu sur un processeur, le fil l'a passé à attendre."""
    occupe = sum(a.propre)
    if occupe < ecoule:
        a.propre[a.enfant(0, AU_REPOS)] += ecoule - occupe
    return max(ecoule, occupe)


def _replie(dit):
    if m := _LIEU.match(dit):
        return noms.fonction(m[1], m[2], int(m[3][:7]))
    return noms.fonction(re.sub(r"_\[[a-z]\]$", "", dit))


def de_perf(texte, racines=()):
    """({(pid, tid): (nom du fil, Arbre, première heure, dernière)}, unité) de ce que rend `perf script`. Les piles y vont de la feuille au tronc."""
    fils, entete, pile, connus, horloges = {}, None, [], {}, set()

    def finir():
        if not entete:
            return
        comm, pid, tid, heure, periode, evenement = entete
        horloge = evenement.partition(":")[0] in HORLOGES and periode is not None
        horloges.add(horloge)
        nom, a, premiere, derniere = fils.get((pid, tid)) or (comm, Arbre(), heure, heure)
        a.propre[a.chemin(reversed(pile))] += round(periode / 1000) if horloge else 1
        fils[pid, tid] = nom, a, min(premiere, heure), max(derniere, heure)

    for ligne in texte.splitlines():
        if not ligne.strip():
            finir()
            entete, pile = None, []
        elif m := _ENTETE.match(ligne):
            finir()
            entete, pile = (m[1], m[2], m[3], float(m[4]), int(m[5]) if m[5] else None, m[6]), []
        elif entete and (m := _CADRE.match(ligne)):
            cle = m[2], m[3]
            if cle not in connus:
                connus[cle] = _de_l_objet(*cle, racines)
            pile.append(connus[cle])
    finir()
    if not fils:
        raise Illisible("aucun échantillon dans ce que rend perf")
    if len(horloges) > 1:
        raise Illisible("plusieurs sortes d'événements dans cet enregistrement de perf : n'en garde qu'une (`-e cpu-clock`)")
    return fils, TEMPS if horloges == {True} else ECHANTILLONS


def _de_l_objet(symbole, objet, racines):
    chemin, bibliotheque = noms.fichier(objet, racines)
    if objet.startswith("["):
        chemin, bibliotheque = "", "noyau" if objet.startswith("[kernel") or objet.startswith("[guest") else noms.nettoyer(objet, 30)
    nom = noms.nettoyer(symbole)
    return Nom("(inconnue)" if nom in ("", "[unknown]") else nom, "", chemin, 0, bibliotheque)


# ── Le profil ──────────────────────────────────────────────────────────────────────────────────


def importer(chemin, cible=None, scenario=None, note=""):
    """Le profil rangé de ce fichier. `cible`, `scenario` : de quoi il parle, si on le dit."""
    lu = lire(chemin)
    faites = {p.ressource for p in lu.pistes}
    absents = [(r, profils.TITRES[r], f"ce fichier ({lu.outil}) n'en dit rien") for r in profils.RESSOURCES if r not in faites and r != profils.PROJET]
    return profils.ranger(profils.construire(
        cible.nom if cible else profils.IMPORT, scenario.nom if scenario else profils.IMPORT, {"chauffe": 0, "duree": 0, "passages": 1}, pistes=lu.pistes, absents=absents,
        conditions={"appareil": "import", "nom": lu.outil}, quand=time.time(), empreinte=cible.empreinte if cible else "", genre=cible.genre if cible else "",
        note=noms.nettoyer(note, 60), avertissements=lu.avertissements, origine=lu.origine))  # fmt: skip
