"""Les aperçus ouverts, plusieurs à la fois : un état par commit, une adresse par commit, et qui cède sa place.

Le protocole d'un module qui sert PLUSIEURS commits (celui qui n'en sert qu'un : apercu/etat.py). Il se déclare par
`modules.apercus("mon_module.apercu:preparer")` (socle/modules.py) ; l'exemple entier : docs/modules.md. L'outil tient la commande
`atboard apercu` (apercu/commande.py), la liste, les adresses, le nombre et la fermeture ; le module, lui, construit et sert :

    preparer(sha, adresse)          appelée UNE fois par commit demandé : lance la préparation dans son unité et rend la main. Avec un paramètre
                                    `demande`, elle sait aussi de qui elle vient ; et elle peut lever `Refus`, avant d'avoir rien lancé
        lancer_preparation(sha, commande)       cette unité
        lancer_serveur(sha, commande)           l'unité du serveur, qui écoute sur 127.<adresse>, au port `port()`
        attendre_serveur(sha)                   vrai dès qu'il y écoute
        noter(sha, etape=…, servi=…, etat=…)    où il en est ; faux si cet aperçu a été fermé entre-temps : il n'y a plus qu'à s'arrêter
    construits([sha, …])            ce qui est construit d'avance, sans être servi : la page le montre

L'état d'un aperçu : `etat` (« preparation », « pret », « echec »), `etape`, `sha`, `libelle`, `branche`, `pr`, `adresse` (« a.b.c »),
`servi`, `message` et `journal` (d'un échec), `debut` et `pret` (heures ISO), `regarde` (secondes) ; `habituel`, pendant qu'il se prépare : combien de secondes
cela prend d'ordinaire (apercu/durees.py) ; `seul` : l'outil l'a préparé d'avance (taches/apercus_seuls.py), et personne ne l'a
demandé ni ouvert depuis. Deux unités de systemd par commit font foi, comme pour un seul.

Ce qui ne se négocie pas. Une adresse est à UN commit : elle n'en sert jamais un autre, même fermé puis rouvert. Son témoin, que lit
nginx, n'existe que si le serveur de CET aperçu écoute lui-même à cette adresse : le code d'un autre aperçu, qui écouterait partout, ne
répond pas à sa place. Il part avant le serveur, et avec lui s'il tombe.
"""

import contextlib
import glob
import hashlib
import importlib
import inspect
import itertools
import os
import re
import socket
import subprocess
import sys
import time
import urllib.parse

from atboard.apercu import bornes, durees
from atboard.apercu.bornes import Refus  # ce que lève aussi le module d'un projet : `ouverts.Refus`
from atboard.socle import commun, depot, modules, reglages, systeme

RECENT = 3600  # s : ce qu'une personne a ouvert depuis moins longtemps ne cède pas sa place
DEPART = 120  # s laissées à `preparer` pour lancer son unité, avant que la page ne la dise morte
ECHEC_GARDE = 86400  # s : un échec que personne n'a fermé s'oublie
MEMOIRE = 500  # adresses et constructions retenues
ETATS = ("preparation", "pret", "echec")
CHAMPS = ("etat", "etape", "servi", "message", "journal", "libelle", "branche", "pr")  # ce que le module dit ; le reste est à l'outil
PUBLICS = ("etat", "etape", "sha", "libelle", "branche", "pr", "adresse", "servi", "message", "debut", "pret", "regarde", "maj", "habituel", "seul")
UNITE_RE = re.compile(rf"/{re.escape(reglages.APERCU_PREP.removesuffix('-prep'))}(-prep)?-[0-9a-f]{{12}}\.service")


class PasDePlace(RuntimeError):
    """Aucun aperçu ouvert ne peut céder la sienne."""


def unites(sha):
    """(préparation, serveur) : les deux unités de l'aperçu de ce commit."""
    return f"{reglages.APERCU_PREP}-{sha[:12]}.service", f"{reglages.APERCU_UNIT.removesuffix('.service')}-{sha[:12]}.service"


def port():
    """Le port où écoute le serveur de chaque aperçu, à son adresse : celui que nginx relaie (installation/rendre.py)."""
    return reglages.APERCU_PORT or urllib.parse.urlsplit(reglages.APP_MAIN).port or 80


def url(adresse):
    """L'aperçu, vu de cette machine."""
    return f"http://127.{adresse}:{port()}/"


# ── L'état écrit ───────────────────────────────────────────────────────────────────────────────


def _lire():
    lu = commun.lire_json(reglages.APERCU_STATE)
    return {cle: lu[cle] if isinstance(lu.get(cle), dict) else {} for cle in ("apercus", "construits", "adresses")}


def _verrou(nom):
    dossier, fichier = os.path.split(reglages.APERCU_STATE)
    os.makedirs(dossier, mode=0o755, exist_ok=True)
    return commun.verrou(dossier, f"{fichier}.{nom}")


@contextlib.contextmanager
def _changer():
    """L'état, à changer d'un seul tenant. Jamais pendant un geste qui dure : le module y écrit aussi."""
    with _verrou("lock"):
        state = _lire()
        yield state
        for cle in ("construits", "adresses"):
            state[cle] = dict(list(state[cle].items())[-MEMOIRE:])
        commun.ecrire_json(reglages.APERCU_STATE, state, indent=None)


def _gestes():
    """Ouvrir et fermer, un geste à la fois : deux demandes du même commit n'en préparent qu'un, et une fermeture n'éteint pas ce
    qu'une demande vient de rouvrir."""
    return _verrou("gestes")


def _temoin(adresse):
    return f"{reglages.APERCU_ACTIF}/{adresse}"


def _allumer(adresse):
    os.makedirs(reglages.APERCU_ACTIF, exist_ok=True)
    os.chmod(reglages.APERCU_ACTIF, 0o755)
    os.close(os.open(_temoin(adresse), os.O_WRONLY | os.O_CREAT, 0o644))


def _souffler(adresse):
    with contextlib.suppress(OSError):
        os.remove(_temoin(adresse))


# ── Ce qui tourne vraiment ─────────────────────────────────────────────────────────────────────


def ecoute(sha, adresse):
    """Le serveur de CET aperçu écoute-t-il à SON adresse ? Un serveur qui écoute partout répondrait aussi à celle-ci : il ne compte
    pas. Le noyau donne la priorité à qui écoute à l'adresse exacte."""
    ici = f"{int.from_bytes(socket.inet_aton('127.' + adresse), sys.byteorder):08X}:{port():04X}"
    prises = set()
    for ligne in commun.lire("/proc/net/tcp", 1 << 24).splitlines()[1:]:
        champs = ligne.split()
        if len(champs) > 9 and champs[1] == ici and champs[3] == "0A":
            prises.add(f"socket:[{champs[9]}]")
    if not prises:
        return False
    for liste in glob.glob(f"{reglages.CGROUPS}/{reglages.SLICE}/{unites(sha)[1]}/**/cgroup.procs", recursive=True):
        for pid in commun.lire(liste).split():
            for fd in glob.glob(f"/proc/{pid}/fd/*"):
                with contextlib.suppress(OSError):
                    if os.readlink(fd) in prises:
                        return True
    return False


def _constater(x, geste=False):
    """Un aperçu, confronté à ce qui tourne. `geste` : aucun autre n'est en route, un départ écrit est donc un départ manqué."""
    vu, (prepare, _) = dict(x), unites(x["sha"])
    part = not geste and time.time() - (vu.get("depart") or 0) < DEPART
    vu["servi"] = bool(vu.get("servi")) and ecoute(vu["sha"], vu["adresse"])
    if vu.get("etat") == "preparation" and not part and not systeme.peuple(prepare):
        vu.update(etat="echec", message=vu.get("message") or "préparation interrompue")
    if vu.get("etat") == "pret" and not vu["servi"]:
        vu["etat"] = "arrete"
    return vu


def constater():
    """Ce que la page montre : les aperçus, le dernier regardé d'abord, ce qui est construit d'avance, et le nombre qui tient."""
    if not os.path.exists(reglages.APERCU_STATE):
        vus, construits_ = [], {}
    else:
        with _verrou("lock"):  # une préparation qui finit écrit son état avant de s'arrêter : on ne lit jamais entre les deux
            state = _lire()
            vus, construits_ = [_constater(x) for x in state["apercus"].values()], state["construits"]
            for x, vu in zip(state["apercus"].values(), vus, strict=True):  # un serveur vivant qui n'écoute plus ne se relaie plus, le temps qu'il revienne
                if x.get("servi"):
                    (_allumer if vu["servi"] else _souffler)(x["adresse"])
    vus = sorted((v for v in vus if v["etat"] != "arrete"), key=lambda v: -(v.get("regarde") or 0))
    for v in vus:
        v.update(habituel=durees.habituel(v) if v["etat"] == "preparation" else None, seul=bool(v.get("seul")))
    return {"apercus": [{k: v.get(k) for k in PUBLICS} for v in vus], "construits": list(construits_), "max": maximum()}


def ecrits():
    """L'état écrit est-il celui de plusieurs aperçus ? Pour qui le lit sans charger les modules du projet."""
    return "apercus" in commun.lire_json(reglages.APERCU_STATE)


def prets():
    """Les commits (sha complets) qu'un aperçu sert."""
    return {x["sha"] for x in constater()["apercus"] if x["etat"] == "pret"}


# ── Ce que le module appelle ───────────────────────────────────────────────────────────────────


def noter(sha, **champs):
    """(le module) Où en est cet aperçu. Faux s'il a été fermé : le module s'arrête là. `servi` (« pret » le suppose) n'est cru que si
    son serveur écoute à son adresse ; nginx le relaie dès cet instant."""
    if set(champs) - set(CHAMPS) or champs.get("etat", "pret") not in ETATS:
        raise ValueError(f"état d'aperçu inconnu : {champs}")
    with _changer() as state:
        x = state["apercus"].get(sha)
        if not x:
            return False
        if champs.get("etat") == "pret":
            champs = {"servi": True, **champs, "pret": commun.now_iso()}
            x["regarde"] = time.time()  # prêt à l'instant : ce n'est pas à lui de céder la place
        if champs.get("servi"):
            if not ecoute(sha, x["adresse"]):
                raise RuntimeError(f"le serveur de l'aperçu n'écoute pas à 127.{x['adresse']}:{port()}")
            _allumer(x["adresse"])
        elif "servi" in champs:
            _souffler(x["adresse"])
        if champs.get("etape") == "construction":
            x["a_construit"] = True
        if champs.get("etat") == "pret" and x["etat"] == "preparation":
            durees.retenir({**x, **champs})
        if champs.get("journal"):
            champs["journal"] = bornes.fin_utile(champs["journal"])
        x.update(champs, maj=commun.now_iso())
    if champs.get("etat") == "echec":
        bornes.echouer(sha, x.get("message"), x.get("journal"))
    elif champs.get("etat") == "pret":
        bornes.reussir(sha)
    return True


def attendre_serveur(sha, delai=60):
    """(le module) Vrai dès que son serveur écoute ; faux s'il ne l'a pas fait à temps, ou si l'aperçu a été fermé."""
    fin = time.monotonic() + delai
    while x := _lire()["apercus"].get(sha):
        if ecoute(sha, x["adresse"]):
            return True
        if time.monotonic() >= fin:
            break
        time.sleep(0.2)
    return False


def construits(shas):
    """(le module) Tout ce qui est construit d'avance, le plus récent en dernier : remplace ce qu'il avait dit."""
    if not all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in shas):
        raise ValueError("un commit construit se dit par son sha complet")
    with _changer() as state:
        state["construits"] = dict.fromkeys(shas, commun.now_iso())


def _lancer(unite, titre, commande, dossier, env, proprietes):
    # `$$` : systemd remplacerait `${…}`. Un arrêt ne traîne pas : la page l'attend.
    cmd = ["systemd-run", f"--unit={unite}", f"--description={titre}", "--collect", "--quiet", f"--slice={reglages.SLICE}", "--property=TimeoutStopSec=10",
           *(f"--property={p}" for p in proprietes), *([f"--working-directory={dossier}"] if dossier else []),
           *(f"--setenv={k}={v}" for k, v in {"HOME": reglages.DOMICILE, **({"ATBOARD_CONFIG": reglages.CONFIG} if reglages.CONFIG else {}), **(env or {})}.items()),
           *(str(mot).replace("$", "$$") for mot in commande)]  # fmt: skip
    commun.run(cmd, cwd="/", timeout=60)


def lancer_preparation(sha, commande, dossier=None, env=None, proprietes=()):
    """(le module) Cette commande, dans l'unité qui prépare ce commit. `proprietes` : celles de systemd (« MemoryMax=2G »)."""
    _lancer(unites(sha)[0], f"Atboard — aperçu {sha[:8]}, préparation", commande, dossier, env, proprietes)


def lancer_serveur(sha, commande, dossier=None, env=None, proprietes=()):
    """(le module) Cette commande, dans l'unité qui sert ce commit. S'il tombe, son témoin part avec lui."""
    x = _lire()["apercus"].get(sha)
    if not x:
        raise RuntimeError("cet aperçu a été fermé")
    _lancer(unites(sha)[1], f"Atboard — aperçu {sha[:8]}", commande, dossier, env, (*proprietes, f"ExecStopPost=+/bin/rm -f {_temoin(x['adresse'])}"))


# ── Ouvrir et fermer ───────────────────────────────────────────────────────────────────────────


def maximum():
    return max(1, reglages.APERCU_MAX)


def _adresse(state, sha):
    """L'adresse de ce commit : tirée de lui, donc toujours la même, et à lui seul. Jamais 127.0.x.x, où écoute la machine."""
    for essai in itertools.count():
        a, b, c = hashlib.sha256(f"{sha}:{essai}".encode()).digest()[:3]
        adresse = f"{a % 254 + 1}.{b}.{c % 254 + 1}"
        if state["adresses"].get(adresse, sha) == sha:
            state["adresses"].pop(adresse, None)  # la dernière servie se garde le plus longtemps
            state["adresses"][adresse] = sha
            return adresse


def _appeler(chemin, *args, **plus):
    module, _, fonction = chemin.partition(":")
    return getattr(importlib.import_module(module), fonction)(*args, **plus)


def de_qui(chemin, **demande):
    """{"demande": …} si la fonction de ce module veut savoir d'où vient la demande ; {} pour toutes celles d'avant, qui n'ont pas ce paramètre."""
    module, _, fonction = chemin.partition(":")
    try:
        return {"demande": demande} if "demande" in inspect.signature(getattr(importlib.import_module(module), fonction)).parameters else {}
    except Exception:  # noqa: BLE001  l'appeler dira ce qui ne va pas
        return {}


def _arreter(unite):
    if systeme.peuple(unite):
        with contextlib.suppress(subprocess.TimeoutExpired):  # ce qui tourne encore se constate ensuite
            commun.run(["systemctl", "stop", unite], cwd="/", check=False, timeout=40)


def _eteindre(sha):
    """Sous `_gestes`. Le témoin d'abord : plus rien ne se relaie quand le serveur s'arrête."""
    with _changer() as state:
        x = state["apercus"].get(sha)
        if not x:
            return
        _souffler(x["adresse"])
        x.update(etat="echec", servi=False, message="fermeture interrompue")
    siennes = unites(sha)
    for unite in siennes:  # la préparation d'abord : elle relancerait le serveur
        _arreter(unite)
    if any(map(systeme.peuple, siennes)):
        raise RuntimeError(f"l'aperçu {sha[:8]} ne s'éteint pas")
    _, eteindre = modules.plusieurs_apercus() or ("", "")
    if eteindre:
        try:
            _appeler(eteindre, sha)
        except Exception as exc:  # noqa: BLE001  il est éteint : ce que le module n'a pas rangé ne le rallume pas
            commun.dire(f"module (apercus) : {type(exc).__name__} : {exc}")
    with _changer() as state:
        state["apercus"].pop(sha, None)


def fermer(sha, seul=False):
    """Éteint cet aperçu, et lui seul. Faux s'il n'était pas ouvert. `seul` : à condition que personne ne l'ait demandé ni ouvert entre-temps."""
    with _gestes():
        x = _lire()["apercus"].get(sha)
        la = bool(x) and (not seul or bool(x.get("seul")))
        if la:
            _eteindre(sha)
    return la


def _occupe(vu):
    return vu["etat"] == "preparation" or any(map(systeme.peuple, unites(vu["sha"])))


def tetes_de_main():
    return {depot.git("rev-parse", "--verify", "--quiet", ref, check=False, timeout=10) for ref in (f"refs/heads/{reglages.BRANCHE}", f"refs/remotes/{reglages.ORIGINE}")} - {""}


def _qui_cede(sha, seul=False):
    """Sous `_gestes`. Oublie ce qui ne tourne plus, et rend ceux qui céderont leur place à ce commit : ceux que personne n'a regardés depuis le plus
    longtemps. Aucun ne s'éteint encore : le module peut refuser. Un aperçu préparé d'avance cède le premier, même en préparation, et n'en éteint
    aucun pour lui (`seul`)."""
    for unite in (f"{reglages.APERCU_PREP}.service", reglages.APERCU_UNIT):  # ce qu'a laissé un module qui n'en servait qu'un
        _arreter(unite)
    with _changer() as state:  # un témoin sans aperçu ne relaie plus rien
        siens = {x["adresse"] for x in state["apercus"].values() if x.get("servi")}
        for adresse in os.listdir(reglages.APERCU_ACTIF) if os.path.isdir(reglages.APERCU_ACTIF) else ():
            if adresse not in siens:
                _souffler(adresse)
    now, vus = time.time(), [_constater(x, geste=True) for x in _lire()["apercus"].values()]
    for vu in vus:
        if vu["sha"] != sha and not _occupe(vu) and (vu["etat"] == "arrete" or now - (commun.epoch(vu.get("maj")) or 0) > ECHEC_GARDE):
            _eteindre(vu["sha"])
    ouverts, cedent = [vu for vu in vus if vu["sha"] != sha and _occupe(vu)], []
    while len(ouverts) >= maximum():
        if seul:
            raise PasDePlace(f"{len(ouverts)} aperçus déjà ouverts")
        mains = tetes_de_main()
        libres = [vu for vu in ouverts if vu.get("seul")] or [vu for vu in ouverts if vu["etat"] != "preparation" and vu["sha"] not in mains and now - (vu.get("personne") or 0) >= RECENT]
        if not libres:
            raise PasDePlace(f"{len(ouverts)} aperçus déjà ouverts, aucun ne peut céder sa place : fermes-en un")
        cedent.append(min(libres, key=lambda vu: vu.get("regarde") or 0))
        ouverts.remove(cedent[-1])
    return [vu["sha"] for vu in cedent]


def _regarde(x, personne, pendant=RECENT):
    x["regarde"] = time.time()
    x.pop("seul", None)  # quelqu'un s'en sert : il compte désormais comme les autres
    if personne:
        x["personne"] = max(x.get("personne") or 0, x["regarde"] - RECENT + pendant)


def regarder(sha, personne=False, pendant=RECENT):
    """Quelqu'un ouvre cet aperçu ; il ne cède pas sa place `pendant` ce temps. Faux s'il vient d'être fermé."""
    with _changer() as state:
        x = state["apercus"].get(sha)
        if x:
            _regarde(x, personne, pendant)
        return bool(x)


def _borner(sha, tache, state):
    """Un agent veut construire cette version : son échec déjà connu, ou None ; lève `Refus` s'il en a demandé trop, ou trop vite."""
    if sha in tetes_de_main():
        return None
    if echec := bornes.echec_de(sha):
        return echec
    if sha not in state["construits"]:
        bornes.verifier(tache, {x["sha"]: url(x["adresse"]) for x in map(_constater, state["apercus"].values()) if x["etat"] == "pret"})
    return None


def demander(sha, libelle=None, branche=None, pr=None, personne=False, refaire=False, seul=False, origine=bornes.PERSONNE, tache=""):
    """L'aperçu de ce commit (sha complet) : le même s'il est servi, se prépare ou a échoué (`refaire` : le retente) ; sinon le
    prépare. `personne` : la demande vient de quelqu'un devant la page, pas d'un agent.
    `seul` : de personne, l'outil le prépare d'avance. `origine`, `tache` : de qui elle vient (bornes.py), qu'un agent borne et que le module peut lire.
    Lève `Refus`, et rien n'a changé : ni cet aperçu, ni celui qui aurait cédé sa place."""
    declare = modules.plusieurs_apercus()
    if not declare:
        raise RuntimeError("aucun module du projet ne sert plusieurs aperçus")
    with _gestes():
        agent = origine == bornes.AGENT and not seul
        with _changer() as state:
            x = state["apercus"].get(sha)
            vu = _constater(x, geste=True) if x else None
            if vu and (vu["etat"] in ("pret", "preparation") or vu["etat"] == "echec" and (not refaire or agent and sha not in tetes_de_main())):
                if not seul:
                    _regarde(x, personne)
                return {**vu, "refus": bornes.NE_REPART_PAS.dire()} if agent and vu["etat"] == "echec" else vu
        if agent and (echec := _borner(sha, tache, state)):
            return {"etat": "echec", "sha": sha, "libelle": libelle or sha[:7], "branche": branche, "pr": pr, **echec}
        cedent = _qui_cede(sha, seul)
        if vu:
            _eteindre(sha)
        with _changer() as state:
            adresse = _adresse(state, sha)
            x = state["apercus"][sha] = {"etat": "preparation", "etape": "version", "sha": sha, "libelle": libelle or sha[:7], "branche": branche, "pr": pr, "adresse": adresse,
                                         "servi": False, "debut": commun.now_iso(), "maj": commun.now_iso(), "depart": time.time(),
                                         "avance": sha in state["construits"] if state["construits"] else None}  # fmt: skip
            _regarde(x, personne)
            if seul:
                x["seul"] = True
        erreur = None
        try:
            _appeler(declare[0], sha, adresse, **de_qui(declare[0], origine=bornes.OUTIL if seul else origine, tache=tache, libelle=x["libelle"], branche=branche, pr=pr, refaire=refaire))
        except Refus:
            with _changer() as state:
                state["apercus"].pop(sha, None)
                if vu and vu["etat"] == "echec":
                    state["apercus"][sha] = {**vu, "servi": False}
            raise
        except (Exception, SystemExit) as exc:  # noqa: BLE001  le code d'un projet : son échec est celui de cet aperçu
            erreur = f"{type(exc).__name__} : {exc}"[:600]
            bornes.echouer(sha, erreur)
        if agent and sha not in state["construits"]:
            bornes.compter(tache, sha)
        try:
            for autre in cedent if not erreur else ():
                _eteindre(autre)
        except RuntimeError:  # sa place n'est pas libre : le nouveau ne reste pas en plus
            _eteindre(sha)
            raise
        with _changer() as state:
            x = state["apercus"][sha]
            x.pop("depart", None)
            if erreur:
                x.update(etat="echec", message=erreur, maj=commun.now_iso())
            return _constater(x, geste=True)
