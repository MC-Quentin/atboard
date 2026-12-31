"""Mesurer un programme de la machine : une chauffe, puis quelques passages. Une seule mesure à la fois, arrêtable à tout moment.

Où en est la mesure s'écrit dans `lab/machine.json`, que lit la page ; l'arrêt se demande par `lab/arret`, que la mesure regarde
entre deux lectures du noyau."""

import contextlib
import fcntl
import importlib
import os
import signal
import subprocess
import tempfile
import threading
import time

from atboard.lab import cibles, metriques, releves, sources
from atboard.lab.metriques import COMMANDE
from atboard.machine import mesure
from atboard.socle import commun, reglages, systeme

PAS_COMMANDE = 0.05  # une commande peut ne durer qu'une seconde
DEMARRE = 20  # secondes laissées à une mesure lancée par la page pour commencer
REFAITS = 1  # un redémarrage pendant la mesure se retente une fois


class Occupee(RuntimeError):
    """Une autre mesure tourne sur cette machine."""


class Arretee(RuntimeError):
    """Le propriétaire ou l'agent l'a arrêtée."""


# ── Où elle en est ─────────────────────────────────────────────────────────────────────────────


def _etat():
    return releves.dossier() + "/machine.json"


def _arret():
    return releves.dossier() + "/arret"


def _oublier_l_arret():
    with contextlib.suppress(FileNotFoundError):
        os.unlink(_arret())


def constater():
    """Ce que dit la dernière mesure d'un programme ; vide s'il n'y en a pas eu. Une mesure dont le programme est mort a échoué."""
    dit = commun.lire_json(_etat())
    if dit.get("etat") == "en_cours" and systeme.depart(dit.get("pid")) != dit.get("depart"):
        dit.update(etat="echec", erreur="la mesure s'est interrompue")
    if dit.get("etat") == "lancee" and time.time() - dit["debut"] > DEMARRE:
        dit.update(etat="echec", erreur="la mesure n'a pas démarré")
    return dit


def annoncer(cible, scenario, protocole, profil=False):
    """La page l'a demandée, son programme démarre. Occupee si une autre est en cours."""
    dit = constater()
    if dit.get("etat") in ("lancee", "en_cours"):
        raise Occupee(f"une autre mesure est en cours sur cette machine ({dit['cible']})")
    _oublier_l_arret()
    commun.ecrire_json(_etat(), {"cible": cible.nom, "scenario": scenario.nom, "protocole": protocole, "etat": "lancee", "passage": 0, "debut": time.time(), "releve": None, "erreur": None, "profil": profil, "profil_rendu": None})


def rater(erreur):
    commun.ecrire_json(_etat(), {**commun.lire_json(_etat()), "etat": "echec", "erreur": str(erreur)[:300]})


def arreter():
    """Demande l'arrêt de la mesure en cours, ou qui démarre ; faux s'il n'y en a pas."""
    if constater().get("etat") not in ("lancee", "en_cours"):
        return False
    commun.ecrire(_arret(), "")
    return True


@contextlib.contextmanager
def _seule():
    """La mesure de cette machine : une autre lancée pendant ce temps est refusée, elle ne s'ajoute pas."""
    with open(releves.dossier() + "/machine.verrou", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            dit = constater()
            raise Occupee(f"une autre mesure est en cours sur cette machine ({dit.get('cible') or '?'}) : elles se fausseraient l'une l'autre") from None
        if constater().get("etat") != "lancee":  # annoncée par la page : un arrêt demandé depuis vaut pour elle
            _oublier_l_arret()
        yield


def _tenir(jusqua, chaque=None, pas=0.5):
    """Attend cette heure (`time.monotonic`), en regardant à chaque pas si l'arrêt est demandé, et en appelant `chaque`."""
    while True:
        if os.path.exists(_arret()):
            raise Arretee("mesure arrêtée")
        if chaque:
            chaque()
        if (reste := jusqua - time.monotonic()) <= 0:
            return
        time.sleep(min(pas, reste))


def _charge():
    """Ce qu'il faut dire de la machine avant de commencer."""
    m = mesure.machine()
    dits = [f"machine {'saturée' if m['etat'] == 'saturee' else 'chargée'} au départ ({'processeur' if m['cause'] == 'processeur' else 'mémoire'})"] if m["etat"] != "calme" else []
    if not dits and m["coeurs"] and m["charge"] >= m["coeurs"]:
        dits.append(f"machine déjà occupée au départ (charge {metriques.dire(m['charge'], '', 1)} pour {m['coeurs']} cœurs)")
    return dits, {"appareil": "machine", "nom": reglages.MACHINE_NOM, "coeurs": m["coeurs"], "memoire_mo": m["memoire_mo"]}


# ── Ce que le projet ajoute ────────────────────────────────────────────────────────────────────


def _fonction(chemin):
    module, _, nom = chemin.partition(":")
    return getattr(importlib.import_module(module), nom)


class Ajoutees:
    """Les mesures d'un module du projet : une jauge se relit une fois par seconde, un cumul au début et à la fin du passage."""

    def __init__(self, cible):
        self.cible, self.mesures = cible, [(m, _fonction(lire), cumul) for m, lire, cumul in cibles.mesures_du_projet(cible.genre)]
        self.absents, self.prochaine = {}, 0.0

    def _lire(self, m, fonction):
        try:
            vu = metriques.nombre(fonction(self.cible.nom))
        except Exception as exc:  # noqa: BLE001  le module d'un projet ne fait pas échouer la mesure
            vu = None
            commun.dire(f"Lab, mesure {m.nom} : {type(exc).__name__} : {exc}")
        if vu is None:
            self.absents[m.nom] = "le module du projet n'a pas su la lire"
        return vu

    def debut(self):
        self.prochaine, self.jauges = 0.0, {m.nom: [] for m, _, cumul in self.mesures if not cumul}
        self.departs = {m.nom: self._lire(m, f) for m, f, cumul in self.mesures if cumul}

    def tour(self):
        if time.monotonic() < self.prochaine:
            return
        self.prochaine = time.monotonic() + 1
        for m, f, cumul in self.mesures:
            if not cumul and (vu := self._lire(m, f)) is not None:
                self.jauges[m.nom].append(vu)

    def fin(self):
        dits = {nom: metriques.mediane(vus) for nom, vus in self.jauges.items() if vus}
        for m, f, cumul in self.mesures:
            if cumul and self.departs[m.nom] is not None and (vu := self._lire(m, f)) is not None and vu >= self.departs[m.nom]:
                dits[m.nom] = vu - self.departs[m.nom]
        return dits


@contextlib.contextmanager
def _joue(scenario, cible, secondes):
    """Le scénario d'un module qui se sert du programme pendant le passage, dans son fil. Son échec est celui de la mesure."""
    if not scenario.agir:
        yield
        return
    fini, rate = threading.Event(), []

    def jouer():
        try:
            _fonction(scenario.agir)(cible.nom, secondes, fini)
        except Exception as exc:  # noqa: BLE001
            rate.append(exc)

    fil = threading.Thread(target=jouer, daemon=True)
    fil.start()
    try:
        yield
    finally:
        fini.set()
        fil.join(5)
    if rate:
        raise RuntimeError(f"le scénario « {scenario.nom} » a échoué : {type(rate[0]).__name__} : {rate[0]}")


# ── Un passage ─────────────────────────────────────────────────────────────────────────────────


def _regarder(source, duree, ajoutees, carte):
    """{mesure: valeur} de ce que la cible a consommé pendant `duree` secondes, et ce qui y pèse le plus."""
    memoire, processus_vus, cartes, prochaine = [], [], [], [0.0]

    def tour():
        dits = source.jauges()
        processus_vus.append(dits["processus"])
        if "memoire" in dits:
            memoire.append(dits["memoire"])
        ajoutees.tour()
        if carte.source and time.monotonic() >= prochaine[0]:
            prochaine[0] = time.monotonic() + 1
            if (vu := carte.lire()) is not None:
                cartes.append(vu)

    ajoutees.debut()
    noms, avant, debut = sources.noms(source.pids()), source.compteurs(), time.monotonic()
    _tenir(debut + duree, tour, source.pas)
    apres, passe = source.compteurs(), time.monotonic() - debut
    if apres["processeur"] < avant["processeur"]:
        raise sources.Redemarree
    dits = {"processeur": 100 * (apres["processeur"] - avant["processeur"]) / passe, "processus": metriques.mediane(processus_vus)}
    for nom in ("lectures", "ecritures", "reseau_recu", "reseau_envoye"):
        if nom in avant and nom in apres:
            dits[nom] = max(0, apres[nom] - avant[nom]) / 1000 / passe
    if memoire:
        dits["memoire"], dits["memoire_pic"] = metriques.mediane(memoire), max(memoire)
    if cartes:
        dits["carte_graphique"] = metriques.mediane(cartes)
    return {**dits, **ajoutees.fin()}, _poids(noms, sources.noms(source.pids()), passe)


def _poids(avant, apres, passe):
    """Les trois programmes de la cible qui prennent le plus, en mémoire puis en processeur."""
    memoire, processeur = {}, {}
    for pid, (nom, secondes, octets) in apres.items():
        memoire[nom] = memoire.get(nom, 0) + octets / sources.MO
        processeur[nom] = processeur.get(nom, 0) + 100 * max(0, secondes - avant.get(pid, (nom, 0, 0))[1]) / passe
    dits = []
    for de, vus, unite in (("memoire", memoire, "Mo"), ("processeur", processeur, "%")):
        total = sum(vus.values())
        dits += [{"de": de, "nom": nom, "valeur": round(x, 1), "unite": unite, "part": round(100 * x / total)} for nom, x in sorted(vus.items(), key=lambda kv: -kv[1])[:3] if total and x > 0]
    return dits


def _repeter(cible, dossier, duree):
    """{mesure: valeur} d'un passage : la commande relancée tant qu'il en reste, au moins une fois. Une commande d'un dixième de
    seconde lancée trois fois de suite ne verrait pas la machine ralentir l'instant d'après."""
    fin, faites = time.monotonic() + duree, []
    while not faites or time.monotonic() + faites[-1]["duree"] / 1000 < fin:
        faites.append(_executer(cible, dossier))
    hauts = ("memoire_pic", "processus")
    return {nom: (max if nom in hauts else metriques.mediane)([x[nom] for x in faites]) for nom in faites[0]}, len(faites)


def _executer(cible, dossier):
    """{mesure: valeur} d'une exécution entière de la commande. RuntimeError si elle échoue ou dure trop : son chiffre ne vaudrait rien."""
    with tempfile.TemporaryFile() as sortie:
        debut = time.monotonic()
        try:
            lance = subprocess.Popen(cible.commande, cwd=dossier, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=sortie, env=systeme.env_neutre(), start_new_session=True)
        except OSError as exc:
            raise RuntimeError(f"« {cible.nom} » ne se lance pas : {exc.strerror} ({cible.commande[0]})") from None
        memoire, combien = [0.0], [1]

        def tour():
            pids = sources.descendants(lance.pid)
            combien.append(len(pids))
            memoire.append(sum(map(sources.prive, pids)) / sources.MO)

        try:
            while True:
                pid, code, bilan = os.wait4(lance.pid, os.WNOHANG)
                if pid:
                    break
                if time.monotonic() - debut > cibles.DUREE_MAX:
                    raise RuntimeError(f"« {cible.nom} » dure plus de {cibles.DUREE_MAX} s : déclare plutôt le service ou les processus à regarder")
                _tenir(time.monotonic(), tour)
                time.sleep(PAS_COMMANDE)
        except BaseException:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(lance.pid, signal.SIGKILL)
            lance.wait()
            raise
        duree = time.monotonic() - debut
        lance.returncode = os.waitstatus_to_exitcode(code)  # déjà attendu ici : Popen n'a plus à le faire
        with contextlib.suppress(ProcessLookupError):
            os.killpg(lance.pid, signal.SIGKILL)  # ce qu'elle a laissé derrière elle
        if lance.returncode:
            sortie.seek(max(0, sortie.seek(0, 2) - 300))
            raise RuntimeError(f"« {cible.nom} » a rendu {lance.returncode} : {sortie.read().decode(errors='replace').strip() or 'sans rien dire'}")
    # Le plus haut de deux lectures : la somme des processus, vue de loin en loin, et le plus gros d'entre eux, que le noyau retient.
    return {"duree": 1000 * duree, "temps_processeur": 1000 * (bilan.ru_utime + bilan.ru_stime), "memoire_pic": max(*memoire, bilan.ru_maxrss / 1024),
            "processus": max(combien), "lu": bilan.ru_inblock * 512 / 1000, "ecrit": bilan.ru_oublock * 512 / 1000}  # fmt: skip


SOURCES_COMMANDE = {"duree": "de son lancement à sa fin", "temps_processeur": "wait4, ses enfants compris", "memoire_pic": "/proc, statm, et wait4 pour le plus gros processus",
                    "processus": "/proc, au plus haut", "lu": "wait4, ru_inblock", "ecrit": "wait4, ru_oublock"}  # fmt: skip


# ── La mesure ──────────────────────────────────────────────────────────────────────────────────


def _arbre():
    """L'arbre de travail d'où l'on appelle si c'est celui d'une tâche, sinon l'arbre principal : un agent mesure SON code."""
    try:
        ici = os.path.realpath(os.getcwd())
    except OSError:
        return reglages.MAIN
    for prefixe in reglages.WT_PREFIXES:
        if ici.startswith(prefixe):
            return prefixe + ici.removeprefix(prefixe).split("/")[0]
    return reglages.MAIN


def mesurer(cible, scenario, protocole, note="", suivre=lambda etat: None, faire=None):
    """Le relevé de cette cible, rangé. `suivre(etat)` : appelée à chaque étape. Occupee, Arretee, ou RuntimeError avec la raison. `faire` : autre
    chose qu'un relevé, avec la même place, la même file et le même arrêt (lab/profiler.py)."""
    with _seule():
        etat = {"cible": cible.nom, "scenario": scenario.nom, "protocole": protocole, "pid": os.getpid(), "depart": systeme.depart(os.getpid()), "etat": "en_cours",
                "etape": "chauffe", "passage": 0, "debut": time.time(), "releve": None, "erreur": None, "profil": faire is not None, "profil_rendu": None}  # fmt: skip

        def dire(**change):
            etat.update(change, maj=time.time())
            commun.ecrire_json(_etat(), etat)
            suivre(etat)

        dire()
        try:
            releve = (faire or _mesurer)(cible, scenario, protocole, note, dire)
        except BaseException as exc:
            dire(etat="arretee" if isinstance(exc, (Arretee, KeyboardInterrupt)) else "echec", erreur=str(exc)[:300] or type(exc).__name__)
            raise
        dire(etat="finie", **{"profil_rendu" if faire else "releve": releve["id"]})
        return releve


def _mesurer(cible, scenario, protocole, note, dire):
    avertissements, conditions = _charge()
    quand, depense, debut = time.time(), time.process_time(), time.monotonic()
    ajoutees, carte = Ajoutees(cible), sources.Carte()
    commande = cible.genre == COMMANDE
    arbre = _arbre()
    dossier = f"{arbre}/{cible.dossier}".rstrip("/")
    source = None if commande else sources.ouvrir(cible)

    def passage(secondes):
        if commande:
            ajoutees.debut()
            dits, combien = _repeter(cible, dossier, secondes)
            executions.append(combien)
            return {**dits, **ajoutees.fin()}, []
        with _joue(scenario, cible, secondes):
            return _regarder(source, secondes, ajoutees, carte)

    executions = []
    if commande:
        _executer(cible, dossier)  # la première remplit les caches : elle ne compte pas
    elif protocole["chauffe"]:
        with _joue(scenario, cible, protocole["chauffe"]):
            _tenir(time.monotonic() + protocole["chauffe"])
    faits, poids, refaits = [], [], 0
    while len(faits) < protocole["passages"]:
        dire(etape="passage", passage=len(faits) + 1)
        try:
            dits, poids = passage(protocole["duree"])
        except sources.Redemarree:
            if refaits >= REFAITS:
                raise RuntimeError(f"« {cible.nom} » redémarre ou s'arrête pendant la mesure") from None
            refaits += 1
            source = sources.ouvrir(cible)
            avertissements.append("la cible a redémarré pendant la mesure : un passage a été refait")
            continue
        faits.append(dits)
    if commande:
        protocole = {**protocole, "executions": sum(executions)}
    cout = 100 * (time.process_time() - depense) / max(0.001, time.monotonic() - debut)
    d_ou = {**(SOURCES_COMMANDE if commande else source.sources), "carte_graphique": carte.source}
    mesures, absents = {}, {}
    for nom in metriques.attendues(cible.genre):
        vus = [x.get(nom) for x in faits]
        if any(x is not None for x in vus):
            mesures[nom] = metriques.resumer(metriques.de(nom), vus, d_ou[nom])
        else:
            absents[nom] = (source.absents.get(nom) if source else "") or metriques.de(nom).absente or "rien n'a été relevé"
    for m, _, _ in ajoutees.mesures:
        vus = [x.get(m.nom) for x in faits]
        if any(x is not None for x in vus):
            mesures[m.nom] = metriques.resumer(m, vus, "module du projet")
        else:
            absents[m.nom] = ajoutees.absents.get(m.nom, "rien n'a été relevé")
    return releves.ranger(releves.construire(cible, scenario, protocole, conditions=conditions, mesures=mesures, absents=absents, quand=quand, note=note, poids=poids,
                                             version=releves.commit_de(arbre) if commande else None, avertissements=avertissements, cout={"valeur": round(cout, 2), "unite": "% d'un cœur"}))  # fmt: skip
