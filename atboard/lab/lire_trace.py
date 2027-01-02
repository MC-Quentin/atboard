"""Lire une trace entière de Chrome sans la garder en mémoire : elle se déplie et se lit au fil de l'eau, et seul reste ce qui sert à dire où part le temps,
les piles de chaque fil et les intervalles que la page a nommés. Ce qu'on en tire est dans lab/fonctions.py.

Le fichier n'est pas de confiance : il est borné, rien n'en est exécuté, et un champ qui manque ou ment donne « illisible »."""

import codecs
import gzip
import json
import zlib

from atboard.lab import importer, noms, traces

MORCEAU = 1 << 20
NOEUDS, VUS, NOMMES = 1_000_000, 20_000_000, 200_000  # fonctions et échantillons par profil ; intervalles nommés
BLANCS = " \t\r\n,\x00"
Illisible = importer.Illisible


class _Flux:
    """Des valeurs JSON, l'une après l'autre, d'un fichier compressé."""

    def __init__(self, fichier):
        self.fichier, self.texte, self.ici, self.fini, self.lus = fichier, "", 0, False, 0
        self.decoder, self.valeur_de = codecs.getincrementaldecoder("utf-8-sig")(errors="replace"), json.JSONDecoder().raw_decode

    def _plus(self):
        lu = self.fichier.read(max(MORCEAU, len(self.texte) - self.ici))  # une valeur plus grande que tout : chaque essai double
        self.lus += len(lu)
        if self.lus > traces.DEPLIEE:
            raise Illisible("trace trop longue : enregistre moins longtemps")
        self.texte, self.ici, self.fini = self.texte[self.ici:] + self.decoder.decode(lu, not lu), 0, not lu

    def signe(self):
        """Le prochain caractère qui compte, sans le prendre ; « » à la fin."""
        while True:
            while self.ici < len(self.texte) and self.texte[self.ici] in BLANCS:
                self.ici += 1
            if self.ici < len(self.texte) or self.fini:
                return self.texte[self.ici:self.ici + 1]
            self._plus()

    def prendre(self, attendu):
        if self.signe() != attendu:
            raise Illisible("ce n'est pas une trace de Chrome, ou sa fin manque")
        self.ici += 1

    def valeur(self):
        self.signe()
        while True:
            try:
                dit, fin = self.valeur_de(self.texte, self.ici)
                if fin < len(self.texte) or self.fini:  # un nombre peut continuer dans le morceau suivant
                    self.ici = fin
                    return dit
            except ValueError:
                if self.fini:
                    raise Illisible("trace abîmée, ou sa fin manque") from None
            except RecursionError:
                raise Illisible("trace illisible") from None
            self._plus()


def _evenements(chemin):
    """Les événements de cette trace, un à un."""
    with gzip.open(chemin, "rb") as f:
        flux = _Flux(f)
        if flux.signe() == "{":  # {"metadata": …, "traceEvents": […]}, dans n'importe quel ordre
            flux.prendre("{")
            while flux.signe() == '"':
                cle = flux.valeur()
                flux.prendre(":")
                if cle == "traceEvents":
                    break
                flux.valeur()
            else:
                raise Illisible("ce n'est pas une trace de Chrome")
        flux.prendre("[")
        while flux.signe() != "]":
            if isinstance(e := flux.valeur(), dict):
                yield e


class Fil:
    """Les piles d'un fil, telles que V8 les a prises : une fonction par nœud, et à chaque instant le nœud où l'on était."""

    def __init__(self, cle, debut):
        self.cle, self.titre, self.debut, self.fin = cle, "", debut, None
        self.cadres, self.parents = {}, {}  # nœud → callFrame ; nœud → nœud qui l'appelle
        self.vus, self.heures = [], []  # le nœud de chaque échantillon ; son heure, en µs

    def ajouter(self, data):
        dit = data.get("cpuProfile") or {}
        for n in dit.get("nodes") or ():
            self.cadres[n["id"]] = n["callFrame"]
            if "parent" in n:
                self.parents[n["id"]] = n["parent"]
        heure = self.heures[-1] if self.heures else self.debut
        for x, ecart in zip(dit.get("samples") or (), data.get("timeDeltas") or (), strict=False):
            heure = max(heure, heure + ecart)  # V8 rend parfois un écart négatif
            self.vus.append(x)
            self.heures.append(heure)
        if type(fin := data.get("endTime") or dit.get("endTime")) in (int, float):
            self.fin = fin
        if len(self.cadres) > NOEUDS or len(self.vus) > VUS:
            raise Illisible("trop de fonctions ou d'échantillons : enregistre moins longtemps")


def lire(chemin):
    """{"debut", "fin", "fils": [Fil], "nommes": [(nom, début, fin, titre du fil)]} ; les heures sont celles de Chrome, en µs."""
    titres, fils, ouverts, nommes, debut, fin = {}, {}, {}, [], None, 0
    try:
        for e in _evenements(chemin):
            sorte, nom, fil, t = e.get("ph"), e.get("name"), (e.get("pid"), e.get("tid")), e.get("ts")
            if sorte == "M":
                if nom == "thread_name":
                    titres[fil] = str(e["args"].get("name") or "")
                continue
            if type(t) not in (int, float) or t <= 0:
                continue
            debut, fin = t if debut is None else min(debut, t), max(fin, t)
            if nom == "Profile":
                depart = e["args"]["data"].get("startTime")
                fils[e.get("pid"), e.get("id")] = Fil(fil, depart if type(depart) in (int, float) and depart > 0 else t)
            elif nom == "ProfileChunk":
                if f := fils.get((e.get("pid"), e.get("id"))):
                    f.ajouter(e["args"]["data"])
            elif sorte in ("b", "e") and "blink.user_timing" in str(e.get("cat")):
                cle = (*fil[:1], str(e.get("id") or e.get("id2")), nom)
                if sorte == "b":
                    ouverts[cle] = t, fil
                elif (o := ouverts.pop(cle, None)) and len(nommes) < NOMMES:
                    nommes.append((str(nom), o[0], t, o[1]))
    except (OSError, EOFError, zlib.error):
        raise Illisible("fichier abîmé ou coupé en route") from None
    except (KeyError, TypeError, AttributeError, OverflowError):
        raise Illisible("cette trace ne se lit pas") from None
    vivants, deja, de = sorted((f for f in fils.values() if f.vus), key=lambda f: -len(f.vus)), {}, {}
    if not vivants:
        raise Illisible("cette trace n'a aucune pile de JavaScript : enregistre-la par l'onglet Performances, ou `atboard navigateur profiler`")
    for f in vivants:
        f.titre = de[f.cle] = importer.titre_du_fil(titres.get(f.cle, ""), deja)
    return {"debut": debut, "fin": max(fin, *(f.fin or f.heures[-1] for f in vivants)), "fils": vivants,
            "nommes": sorted(((noms.nettoyer(nom, 80), d, f, de.get(fil, "")) for nom, d, f, fil in nommes), key=lambda x: x[1])}  # fmt: skip
