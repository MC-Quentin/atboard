"""Les compteurs du noyau : ce que dit un cgroup, ce que disent des processus. Rien ici n'attend ni ne lance quoi que ce soit, sauf
`nvidia-smi` et `systemctl show`, chacun borné, et seulement s'ils ont quelque chose à dire.

Une source rend des compteurs (ils ne font que monter : c'est leur écart qui compte) et des jauges (leur valeur du moment). Ce
qu'elle ne sait pas dire est dans `absents`, avec la raison : jamais un zéro à la place."""

import contextlib
import glob
import os
import re
import shutil
import subprocess

from atboard.lab.metriques import CONTENEUR, SERVICE
from atboard.machine import mesure, processus
from atboard.socle import commun, reglages

HZ, PAGE_OCTETS, MO = processus.HZ, processus.PAGE_OCTETS, mesure.MO
SANS_RESEAU = "le noyau ne compte pas le réseau par processus"


class Introuvable(RuntimeError):
    """Ce que désigne la cible ne tourne pas."""


class Redemarree(RuntimeError):
    """Ses compteurs sont repartis de zéro en cours de route : le passage ne vaut rien."""


# ── Lire /proc ─────────────────────────────────────────────────────────────────────────────────


def champs(pid):
    """Ce que dit /proc/<pid>/stat après le nom du programme, qui peut contenir n'importe quoi ; [] s'il est fini."""
    return commun.lire(f"/proc/{pid}/stat").rpartition(")")[2].split()


def temps(dits):
    """Les secondes de processeur d'un processus et de ses enfants finis : un enfant qui part passe son compte à son père."""
    return sum(map(int, dits[11:15])) / HZ if len(dits) > 14 else 0.0


def prive(pid):
    """Les octets qu'il ne partage avec personne."""
    dits = commun.lire(f"/proc/{pid}/statm").split()
    return (int(dits[1]) - int(dits[2])) * PAGE_OCTETS if len(dits) > 2 else 0


def disque(pid):
    """(lus, écrits) au disque, ou None : illisible, ou fini."""
    dits = dict(ligne.split(": ", 1) for ligne in commun.lire(f"/proc/{pid}/io").splitlines() if ": " in ligne)
    return (int(dits["read_bytes"]), int(dits["write_bytes"])) if "read_bytes" in dits and "write_bytes" in dits else None


def descendants(pid):
    """Ce processus et tout ce qu'il a lancé, d'après le noyau (`children`) : pas besoin de relire toute la machine."""
    vus, a_voir = [], [pid]
    while a_voir:
        ici = a_voir.pop()
        vus.append(ici)
        for liste in glob.glob(f"/proc/{ici}/task/*/children"):
            a_voir += [int(x) for x in commun.lire(liste).split() if int(x) not in vus]
    return vus


def reseau_de(pid):
    """(reçus, envoyés) de l'espace réseau de ce processus, hors boucle locale ; None s'il partage celui de la machine : ce serait
    le trafic de tout le monde."""
    try:
        if os.readlink(f"/proc/{pid}/ns/net") == os.readlink("/proc/1/ns/net"):
            return None
    except OSError:
        return None
    recus = envoyes = 0
    for ligne in commun.lire(f"/proc/{pid}/net/dev").splitlines()[2:]:
        carte, _, dits = ligne.partition(":")
        nombres = dits.split()
        if carte.strip() != "lo" and len(nombres) > 8:
            recus, envoyes = recus + int(nombres[0]), envoyes + int(nombres[8])
    return recus, envoyes


def noms(pids):
    """{pid: (nom, secondes, octets)} : de quoi dire ce qui pèse le plus. Le nom du programme, jamais ses arguments."""
    return {pid: (commun.lire(f"/proc/{pid}/comm").strip()[:15] or "?", temps(champs(pid)), prive(pid)) for pid in pids}


# ── La carte graphique : toute la machine, si elle la donne ────────────────────────────────────


class Carte:
    """Une carte AMD dit son usage dans un fichier ; une NVIDIA, par son programme."""

    def __init__(self):
        self.fichiers = [f for f in glob.glob("/sys/class/drm/card*/device/gpu_busy_percent") if mesure.entier(commun.lire(f)) is not None]
        self.programme = None if self.fichiers else shutil.which("nvidia-smi")

    @property
    def source(self):
        return "gpu_busy_percent" if self.fichiers else "nvidia-smi" if self.programme else ""

    def lire(self):
        """L'usage de la carte la plus occupée, en %, ou None."""
        if self.fichiers:
            vus = [mesure.entier(commun.lire(f)) for f in self.fichiers]
        elif self.programme:
            try:
                fait = subprocess.run([self.programme, "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                return None
            vus = [mesure.entier(ligne) for ligne in fait.stdout.splitlines()]
        else:
            return None
        return max((x for x in vus if x is not None), default=None)


# ── Un cgroup : un service, un conteneur ───────────────────────────────────────────────────────


def cgroup_du_service(unite):
    """Le dossier du cgroup de cette unité. Cherché dans les tranches, où systemd le range : `systemctl` ne répond plus à temps
    quand la machine sature."""
    a_voir = [reglages.CGROUPS]
    while a_voir:
        ici = a_voir.pop()
        with contextlib.suppress(OSError), os.scandir(ici) as entrees:
            for e in entrees:
                if e.name == unite and e.is_dir():
                    return e.path
                if (e.name.endswith(".slice") or re.fullmatch(r"user@\d+\.service", e.name)) and e.is_dir():
                    a_voir.append(e.path)
    raise Introuvable(f"{unite} ne tourne pas sur cette machine")


def cgroup_du_conteneur(nom):
    """(dossier du cgroup, premier processus) de ce conteneur de Docker, par ce que Docker en écrit."""
    for chemin in glob.glob(f"{reglages.DOCKER}/*/config.v2.json"):
        dit = commun.lire_json(chemin)
        if str(dit.get("Name") or "").strip("/") != nom:
            continue
        pid = (dit.get("State") or {}).get("Pid")
        ou = commun.lire(f"/proc/{pid}/cgroup").strip().partition("::")[2] if pid else ""
        if ou and os.path.isdir(reglages.CGROUPS + ou):
            return reglages.CGROUPS + ou, pid
        raise Introuvable(f"le conteneur « {nom} » est arrêté")
    raise Introuvable(f"aucun conteneur de Docker ne s'appelle « {nom} »")


class Cgroup:
    pas = 0.5  # quatre petits fichiers : le lire souvent ne coûte rien

    def __init__(self, cible):
        self.unite = cible.unite if cible.genre == SERVICE else ""
        self.dossier, self.premier = (cgroup_du_service(cible.unite), None) if cible.genre == SERVICE else cgroup_du_conteneur(cible.conteneur)
        self.signe = os.stat(self.dossier).st_ino
        self.absents = {}
        self.reseau = self._compteur_reseau()
        for nom, fichier in (("memoire", "memory.current"), ("memoire_pic", "memory.current"), ("lectures", "io.stat"), ("ecritures", "io.stat")):
            if not os.path.exists(f"{self.dossier}/{fichier}"):
                self.absents[nom] = f"le noyau ne tient pas {fichier} pour ce groupe"
        self.sources = {"processeur": "cgroup, cpu.stat", "memoire": "cgroup, memory.current moins inactive_file", "memoire_pic": "cgroup, memory.current moins inactive_file",
                        "lectures": "cgroup, io.stat", "ecritures": "cgroup, io.stat", "processus": "cgroup, cgroup.procs"}  # fmt: skip
        if self.reseau:
            self.sources["reseau_recu"] = self.sources["reseau_envoye"] = self.reseau[0]

    def _lire(self, fichier):
        return commun.lire(f"{self.dossier}/{fichier}")

    def _valeurs(self, fichier):
        return dict(ligne.split(" ", 1) for ligne in self._lire(fichier).splitlines() if " " in ligne)

    def _compteur_reseau(self):
        """(d'où, fonction) du compteur de son réseau, ou None et la raison dans `absents`."""
        pid = self.premier or next(iter(self.pids()), None)
        if pid and reseau_de(pid) is not None:
            return "/proc/<pid>/net/dev de son espace réseau", lambda: reseau_de(self.premier or next(iter(self.pids()), 0))
        if self.unite and self._ip() is not None:
            return "systemd, IPAccounting", self._ip
        raison = "l'unité ne compte pas son réseau (IPAccounting=yes)" if self.unite else "ce conteneur partage le réseau de la machine"
        self.absents.update(reseau_recu=raison, reseau_envoye=raison)
        return None

    def _ip(self):
        try:
            fait = subprocess.run(["systemctl", "show", "--property=IPIngressBytes,IPEgressBytes", self.unite], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return None
        dits = dict(ligne.split("=", 1) for ligne in fait.stdout.splitlines() if "=" in ligne)
        vus = [mesure.entier(dits.get(cle)) for cle in ("IPIngressBytes", "IPEgressBytes")]
        return tuple(vus) if all(x is not None and x < 1 << 63 for x in vus) else None  # « [no data] », ou le plus grand entier : pas compté

    def pids(self):
        vus = []
        for ici, _, _ in os.walk(self.dossier):
            vus += [int(x) for x in commun.lire(f"{ici}/cgroup.procs").split() if x != "0"]
        return vus

    def compteurs(self):
        try:
            if os.stat(self.dossier).st_ino != self.signe:
                raise Redemarree
        except OSError:
            raise Redemarree from None
        dits = {"processeur": int(self._valeurs("cpu.stat").get("usage_usec", 0)) / 1e6}
        if "lectures" not in self.absents:
            io = self._lire("io.stat")
            dits["lectures"], dits["ecritures"] = (sum(map(int, re.findall(rf"\b{cle}=(\d+)", io))) for cle in ("rbytes", "wbytes"))
        if self.reseau and (vu := self.reseau[1]()):
            dits["reseau_recu"], dits["reseau_envoye"] = vu
        return dits

    def jauges(self):
        dits = {"processus": len(self.pids())}
        if "memoire" not in self.absents and (occupee := mesure.entier(self._lire("memory.current"))) is not None:
            dits["memoire"] = max(0, occupee - int(self._valeurs("memory.stat").get("inactive_file", 0))) / MO
        return dits


# ── Des processus ──────────────────────────────────────────────────────────────────────────────


class Processus:
    """Un groupe de processus : ceux que `pids` désigne, relus à chaque fois."""

    def __init__(self, pids, pas=1.0):
        self._pids, self.pas = pids, pas
        self.absents = {"reseau_recu": SANS_RESEAU, "reseau_envoye": SANS_RESEAU}
        self.sources = {"processeur": "/proc, stat", "memoire": "/proc, statm : résident moins partagé", "memoire_pic": "/proc, statm : résident moins partagé",
                        "lectures": "/proc, io", "ecritures": "/proc, io", "processus": "/proc"}  # fmt: skip
        self.vus = []
        if not self.pids():
            raise Introuvable("aucun processus ne répond à ce motif")

    def pids(self):
        self.vus = self._pids()
        return self.vus

    def compteurs(self):
        pids = self.pids()
        if not pids:
            raise Redemarree
        dits, io = {"processeur": sum(temps(champs(p)) for p in pids)}, [disque(p) for p in pids]
        if any(io):
            dits["lectures"], dits["ecritures"] = (sum(x[k] for x in io if x) for k in (0, 1))
        else:
            self.absents.update(lectures="/proc/<pid>/io ne se lit pas : il est à un autre compte", ecritures="/proc/<pid>/io ne se lit pas : il est à un autre compte")
        return dits

    def jauges(self):
        pids = self.pids()
        return {"processus": len(pids), "memoire": sum(map(prive, pids)) / MO}


def du_motif(motif):
    """Les processus dont la ligne de commande répond à ce motif, et leurs enfants. Jamais le Lab, ni ce qui l'a lancé : leur ligne
    de commande peut citer la cible."""
    cherche = re.compile(motif)

    def pids():
        procs = processus.processus()
        fils, a_nous, ici = processus.enfants(procs), set(), os.getpid()
        while ici in procs and ici not in a_nous:
            a_nous.add(ici)
            ici = procs[ici].ppid
        vus = set()
        for pid, p in procs.items():
            if pid not in a_nous and cherche.search(" ".join(p.argv)):
                vus.update(processus.arbre(pid, fils))
        return sorted(vus - a_nous)

    return pids


def ouvrir(cible):
    """La source de cette cible, ou Introuvable. Une commande n'en a pas : elle se lance (lab/programme.py)."""
    return Cgroup(cible) if cible.genre in (SERVICE, CONTENEUR) else Processus(du_motif(cible.motif))
