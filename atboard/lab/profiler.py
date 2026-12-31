"""Où part le temps d'un programme de la machine, avec ce qu'elle a déjà : `perf`, et `node --cpu-prof`. Rien ne s'installe.

Sans l'un ni l'autre, il reste ce que le noyau dit à tous : le processeur de chaque fil, la mémoire de chaque programme. Le profil dit alors
ce qui manque, et la marche à suivre."""

import glob
import os
import resource
import shutil
import signal
import subprocess
import tempfile
import time

from atboard.lab import cibles, importer, noms, profils, programme, releves, sources
from atboard.lab.arbre import Arbre
from atboard.lab.metriques import COMMANDE
from atboard.lab.noms import Nom
from atboard.lab.profils import CARTE, MEMOIRE, OCTETS, PROCESSEUR, PROJET, Piste
from atboard.socle import commun, reglages, systeme

FREQUENCE = 99  # échantillons par seconde : pas un compte rond, pour ne pas battre au rythme d'un programme
SORTIE_MAX = 256 << 20  # ce que `perf script` a le droit d'écrire
EVENEMENT = ("-e", "cpu-clock", "-F", str(FREQUENCE), "-g")
SANS_PERF = ("`perf` n'est pas sur cette machine : le paquet `linux-perf` (Debian) ou `linux-tools` (Ubuntu) l'apporte. Sinon, enregistre ailleurs et importe : "
             "`{nom} lab profil importer <fichier>` (docs/lab.md)")  # fmt: skip


def _perf():
    return shutil.which("perf") or ""


def _racines(dossier):
    return tuple(dict.fromkeys((dossier, reglages.MAIN)))


# ── Une commande ───────────────────────────────────────────────────────────────────────────────


def _jouer(argv, dossier, env):
    """La durée de cette commande, en secondes ; RuntimeError si elle échoue ou dure trop."""
    with tempfile.TemporaryFile() as sortie:
        debut = time.monotonic()
        try:
            p = subprocess.Popen(argv, cwd=dossier, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=sortie, env=env, start_new_session=True)
        except OSError as exc:
            raise RuntimeError(f"la commande ne se lance pas : {exc.strerror} ({argv[0]})") from None
        try:
            while p.poll() is None:
                if time.monotonic() - debut > cibles.DUREE_MAX:
                    raise RuntimeError(f"la commande dure plus de {cibles.DUREE_MAX} s")
                programme._tenir(time.monotonic())
                time.sleep(programme.PAS_COMMANDE)
        finally:
            _tuer(p)
        if p.returncode:
            sortie.seek(max(0, sortie.seek(0, 2) - 300))
            raise RuntimeError(f"la commande a rendu {p.returncode} : {sortie.read().decode(errors='replace').strip() or 'sans rien dire'}")
        return time.monotonic() - debut


def _tuer(p):
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    p.wait()


def _une_commande(cible, dossier, protocole, dire):
    """([Piste], [(ressource, titre, raison)], coût, outil). Chaque passage est une exécution entière."""
    env, perf, avec_node = systeme.env_neutre(), _perf(), os.path.basename(cible.commande[0]) in ("node", "npm", "npx", "nodejs")
    _jouer(list(cible.commande), dossier, env)  # la première remplit les caches
    seche = _jouer(list(cible.commande), dossier, env)
    passages, durees = [], []
    for k in range(protocole["passages"]):
        dire(etape="passage", passage=k + 1)
        with tempfile.TemporaryDirectory(prefix="atboard-profil-") as ici:
            if perf and not avec_node:
                durees.append(_jouer([perf, "record", *EVENEMENT, "-o", f"{ici}/perf.data", "--", *cible.commande], dossier, env))
                passages.append(_de_perf(perf, ici, dossier, durees[-1]))
            else:  # par l'environnement : un `npm run` ou un script qui lance Node y passe aussi
                options = f"{env.get('NODE_OPTIONS', '')} --cpu-prof --cpu-prof-dir={ici}".strip()
                durees.append(_jouer(list(cible.commande), dossier, {**env, "NODE_OPTIONS": options}))
                passages.append(_de_node(ici, dossier))
    pistes = _assembler(passages)
    if not pistes:
        raise RuntimeError(SANS_PERF.format(nom=reglages.NOM) if not perf else "la commande n'a rien fait que l'outil ait vu")
    cout = 100 * (sum(durees) / len(durees) - seche) / seche
    return pistes, [(MEMOIRE, "Mémoire", "une commande finit avant qu'on la lise : son plus haut est dans un relevé (`mesurer`)")], {"valeur": round(max(0, cout), 1), "unite": "% de temps en plus pour la commande"}


def _de_node(ici, dossier):
    """{titre: Piste d'un passage} des profils que Node a écrits : un par processus ou worker."""
    faites = []
    for chemin in glob.glob(f"{ici}/*.cpuprofile"):
        try:
            faites += importer.lire(chemin, _racines(dossier)).pistes
        except importer.Illisible as exc:  # un processus coupé net n'écrit pas tout
            commun.dire(f"Lab, profil de Node : {exc}")
    return {("Node" if k == 0 else f"Node, processus ou worker {k + 1}"): p for k, p in enumerate(sorted(faites, key=lambda p: -sum(p.passages[0][0].propre[1:])))}


# ── Un service, un conteneur, des processus ────────────────────────────────────────────────────


def _un_programme(cible, scenario, protocole, dire):
    source, perf, raison = sources.ouvrir(cible), _perf(), SANS_PERF.format(nom=reglages.NOM)
    if protocole["chauffe"]:
        with programme._joue(scenario, cible, protocole["chauffe"]):
            programme._tenir(time.monotonic() + protocole["chauffe"])
    passages, cpu, memoire, depense, debut = [], [], [], _enfants(), time.monotonic()
    for k in range(protocole["passages"]):
        dire(etape="passage", passage=k + 1)
        pids = source.pids()
        if not pids:
            raise RuntimeError(f"« {cible.nom} » ne tourne plus")
        avant, depart = _fils(pids), time.monotonic()
        with programme._joue(scenario, cible, protocole["duree"]):
            if perf:
                try:
                    passages.append(_ecouter(perf, pids, protocole["duree"]))
                except _Refuse as exc:
                    perf, passages, raison = "", [], str(exc)
            programme._tenir(depart + protocole["duree"])
        pids, ecoule = source.pids(), round(1e6 * (time.monotonic() - depart))
        apres = _fils(pids)
        a = Arbre()
        for fil, (de, nom, secondes) in apres.items():
            if (pris := round(1e6 * (secondes - avant.get(fil, (de, nom, 0))[2]))) > 0:
                a.propre[a.chemin((Nom(de), Nom(nom)))] += pris
        cpu.append((a, ecoule, None))
        b = Arbre()
        for nom, _, octets in sources.noms(pids).values():
            k_ = b.enfant(0, Nom(nom))
            b.propre[k_] += round(octets)
            b.appels[k_] += 1  # combien de processus portent ce nom
        memoire.append((b, 0, None))
    pistes = _assembler(passages) if passages else []
    absents = [] if pistes else [(PROCESSEUR, "Processeur, fonction par fonction", raison if not passages else "`perf` n'a vu aucune activité : ces processus n'ont fait qu'attendre")]
    pistes.append(Piste("programmes", "Processeur, programme par programme", PROCESSEUR, "/proc, stat de chaque fil", cpu, cumule=True))
    pistes.append(Piste("memoire", "Mémoire, programme par programme", MEMOIRE, "/proc, statm : résident moins partagé, en fin de passage", memoire, unite=OCTETS))
    cout = 100 * (_enfants() - depense) / (time.monotonic() - debut)
    return pistes, absents, {"valeur": round(cout, 2), "unite": "% d'un cœur, sans compter ce que perf prend dans le programme"} if perf else None


def _enfants():
    u = resource.getrusage(resource.RUSAGE_CHILDREN)
    return u.ru_utime + u.ru_stime


def _fils(pids):
    """{(pid, tid): (nom du programme, nom du fil, secondes de processeur)}. Les enfants finis ont leur ligne : le noyau donne leur temps à leur père."""
    dits = {}
    for pid in pids:
        de = commun.lire(f"/proc/{pid}/comm").strip()[:15] or "?"
        for ici in glob.glob(f"/proc/{pid}/task/[0-9]*"):
            tid = ici.rpartition("/")[2]
            champs = commun.lire(f"{ici}/stat").rpartition(")")[2].split()
            if len(champs) > 12:
                dits[pid, tid] = de, noms.nettoyer(commun.lire(f"{ici}/comm").strip(), 30) or "?", sum(map(int, champs[11:13])) / sources.HZ
        if len(champs := sources.champs(pid)) > 14:
            dits[pid, "enfants"] = de, "(ses programmes finis)", sum(map(int, champs[13:15])) / sources.HZ
    return dits


class _Refuse(RuntimeError):
    """`perf` est là, et le noyau ou ses droits ne le laissent pas faire."""


def _ecouter(perf, pids, duree):
    """{titre: Piste d'un passage} de ces processus pendant `duree` secondes, un fil par piste."""
    with tempfile.TemporaryDirectory(prefix="atboard-profil-") as ici, tempfile.TemporaryFile() as erreurs:
        argv = [perf, "record", *EVENEMENT, "-o", f"{ici}/perf.data", "-p", ",".join(map(str, pids)), "--", "sleep", str(duree)]
        p, debut = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=erreurs, start_new_session=True), time.monotonic()
        try:
            while p.poll() is None:
                programme._tenir(time.monotonic())
                if time.monotonic() - debut > duree + 30:
                    raise RuntimeError("`perf` ne s'arrête pas")
                time.sleep(programme.PAS_COMMANDE)
        finally:
            _tuer(p)
        if p.returncode or not os.path.exists(f"{ici}/perf.data"):
            erreurs.seek(max(0, erreurs.seek(0, 2) - 300))
            dit = " ".join(erreurs.read().decode(errors="replace").split())
            raise _Refuse(f"`perf` a refusé : {dit[-200:] or 'sans rien dire'}. Vois `kernel.perf_event_paranoid` (docs/lab.md)")
        return _de_perf(perf, ici, reglages.MAIN, duree)


def _de_perf(perf, ici, dossier, duree):
    with open(f"{ici}/dit", "w+b") as f:
        fait = subprocess.run([perf, "script", "-i", f"{ici}/perf.data", "-F", "comm,pid,tid,time,period,event,ip,sym,dso"], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.DEVNULL, timeout=120)
        if fait.returncode or f.seek(0, 2) > SORTIE_MAX:
            raise RuntimeError("`perf script` n'a pas rendu ses échantillons" if fait.returncode else "trop d'échantillons : un passage plus court suffit")
        f.seek(0)
        texte = f.read().decode(errors="replace")
    try:
        fils, unite = importer.de_perf(texte, _racines(dossier))
    except importer.Illisible:
        return {}  # rien n'a tourné pendant ce passage
    ecoule, deja, dits = round(1e6 * duree), {}, {}
    for nom, a, _, _ in sorted(fils.values(), key=lambda x: -sum(x[1].propre)):
        titre = noms.nettoyer(nom, 40) or "?"
        deja[titre] = deja.get(titre, 0) + 1
        ici_ = titre if deja[titre] == 1 else f"{titre} {deja[titre]}"
        temps = unite == profils.TEMPS
        dits[ici_] = Piste("", ici_, PROCESSEUR, "échantillons de perf", [(a, importer.reposer(a, ecoule) if temps else sum(a.propre), None)], unite=unite, pas=round(1e6 / FREQUENCE) if temps else 1)
    return dits


# ── Le profil ──────────────────────────────────────────────────────────────────────────────────


def _assembler(passages):
    """Les pistes de tous les passages : celles du même titre n'en font qu'une. Un fil absent d'un passage n'y a rien fait."""
    faites = []
    for titre in dict.fromkeys(t for p in passages for t in p):
        modele = next(p[titre] for p in passages if titre in p)
        vus = []
        for p in passages:
            if titre in p:
                vus.append(p[titre].passages[0])
            else:
                a, duree = Arbre(), next((x.passages[0][1] for x in p.values()), modele.passages[0][1])
                a.propre[a.enfant(0, importer.AU_REPOS)] += duree
                vus.append((a, duree, None))
        faites.append(modele._replace(id=f"fils:{titre}", titre=titre, passages=vus))
    return profils.des_fils(faites)


def faire(cible, scenario, protocole, note, dire):
    """Le profil de ce programme, rangé (lab/programme.py : `mesurer(faire=…)`)."""
    avertissements, conditions = programme._charge()
    quand, arbre = time.time(), programme._arbre()
    dossier = f"{arbre}/{cible.dossier}".rstrip("/")
    commande = cible.genre == COMMANDE
    pistes, absents, cout = _une_commande(cible, dossier, protocole, dire) if commande else _un_programme(cible, scenario, protocole, dire)
    absents = [*absents, (CARTE, "Carte graphique", "le noyau n'en donne qu'un pourcentage pour toute la machine : il est dans un relevé (`mesurer`), sans dire où il part"),
               (PROJET, profils.TITRES[PROJET], "un programme de la machine ne déclare rien : c'est une page qui le peut (docs/modules.md)")]  # fmt: skip
    return profils.ranger(profils.construire(cible.nom, scenario.nom, {**protocole, "executions": protocole["passages"]} if commande else protocole, pistes=pistes, absents=absents, conditions=conditions, quand=quand, empreinte=cible.empreinte, genre=cible.genre,
                                             version=releves.commit_de(arbre) if commande else None, note=note, avertissements=avertissements, cout=cout))  # fmt: skip
