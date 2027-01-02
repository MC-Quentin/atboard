"""Un test : l'accord que donne un toucher du propriétaire, l'onglet qu'il ouvre, et ce qu'un agent y demande, un travail à la fois.

L'accord naît dans la page d'Atboard et de nulle part ailleurs. Il vaut pour une tâche, une version (et la branche principale, pour comparer), un onglet, une
demi-heure. L'onglet en tient la preuve, un jeton dont il ne reste ici que l'empreinte. Ce qu'il regarde vient de nginx (`X-Atboard-Vue`), jamais de lui.

Tout tient dans `tester/etat.json`, à ce compte seul, que la commande de l'agent et le service changent chacun sous verrou. Le texte d'un « saisir » n'y entre
pas : il passe par un tube (`_boite`), que le service vide en remettant le travail, et qui disparaît avec la commande."""

import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import time

from atboard.lab import visee
from atboard.socle import commun, reglages

DUREE = 1800  # s : ce que vaut un accord
PREPARER, OUVRIR = 1800, 90  # s laissées à l'aperçu, puis à l'app pour que sa sonde réponde
PARTI, SILENCE = 15, 120  # s sans nouvelles : l'onglet fermé ou rechargé ; celui qui se tait sans l'avoir dit
DEMANDE = 20  # s : une commande qui attend le redit ; au-delà, elle n'est plus là
GARDES, FICHIERS, GARDE = 20, 30, 86400  # tests finis, puis images et rendus, gardés au plus, et un jour
TEXTES = 60_000  # octets : ce que tient un tube sans lecteur
PREPARE, OUVERT, ACTIF, FINI = "prepare", "ouvert", "actif", "fini"
ATTEND, PRIS = "attend", "pris"
MAIN, VERSION = visee.MAIN, "version"  # les deux côtés d'un accord
ARRET = "arrêté par le propriétaire"
IDENT = re.compile(r"[0-9a-f]{12}")


class Refus(RuntimeError):
    """Ce que l'onglet demande n'est pas permis, ou plus."""


class Arrete(RuntimeError):
    """Le test a fini avant le travail demandé : pourquoi. `voulu` : le propriétaire l'a arrêté."""

    def __init__(self, raison):
        super().__init__(raison)
        self.voulu = raison == ARRET


# ── Ce qui est gardé ───────────────────────────────────────────────────────────────────────────


def dossier():
    ici = f"{reglages.STATE}/{reglages.A_PART}/tester"
    os.makedirs(ici, mode=0o700, exist_ok=True)
    return ici


def _fin(e, t):
    """Pourquoi ce test est fini, ou « »."""
    w = e["travail"]
    if t > e["jusqu"]:
        return "l'aperçu n'a pas été prêt à temps" if e["etat"] == PREPARE else "la demi-heure accordée est passée"
    if e["etat"] == PREPARE:
        return ""
    if e["etat"] == OUVERT:
        return "l'app s'est ouverte mais sa sonde n'a rien dit : elle doit la charger en développement (docs/lab.md), et l'onglet rester à l'écran" if t - e["vu"] > OUVRIR else ""
    if e["parti"] and t - e["parti"] > PARTI:
        return "l'onglet a été fermé, ou a quitté l'app"
    return "l'onglet ne répond plus : fermé, ou en arrière-plan depuis trop longtemps" if t - max(e["vu"], w["limite"] if w and w["etat"] == PRIS else 0) > SILENCE else ""


def _finir(e, raison, quand=None):
    e.update(etat=FINI, fin=raison, travail=None, maj=quand or time.time())


def _lu():
    """{demandes, essais} tels qu'ils sont maintenant, le temps passé compris."""
    dit, t = commun.lire_json(f"{dossier()}/etat.json"), time.time()
    lu = {"demandes": {k: d for k, d in (dit.get("demandes") or {}).items() if t - d["vu"] < DEMANDE}, "essais": dit.get("essais") or []}
    for e in lu["essais"]:
        if e["etat"] != FINI and (raison := _fin(e, t)):
            _finir(e, raison, min(t, max(e["maj"], e["vu"]) + PARTI))  # la même heure à chaque lecture, tant que rien ne l'écrit
    return lu


@contextlib.contextmanager
def _tenir():
    with commun.verrou(dossier()):
        lu = _lu()
        yield lu
        finis = sorted((e for e in lu["essais"] if e["etat"] == FINI), key=lambda e: e["maj"])[:-GARDES]
        commun.ecrire_json(f"{dossier()}/etat.json", {**lu, "essais": [e for e in lu["essais"] if e not in finis]}, mode=0o600)


def _empreinte(jeton):
    return hashlib.sha256(str(jeton).encode()).hexdigest()


def de(tache):
    """Le test en cours de cette tâche, ou None."""
    return next((e for e in _lu()["essais"] if e["tache"] == tache and e["etat"] != FINI), None)


def trouver(ident):
    return next((e for e in _lu()["essais"] if e["id"] == ident), None)


def publics():
    """Pour la page : ce que des agents attendent, et où en est chaque test. Ni empreinte, ni geste."""
    lu = _lu()
    return {"demandes": [{"tache": nom, "version": d["version"], "main": d["vise"]["vue"] == visee.MAIN} for nom, d in lu["demandes"].items()],
            "essais": [{"id": e["id"], "tache": e["tache"], "version": e["version"], "main": e["vise"]["vue"] == visee.MAIN, "etat": e["etat"], "jusqu": e["jusqu"], "fin": e["fin"], "maj": e["maj"],
                        "occupe": bool(e["travail"])} for e in lu["essais"]]}  # fmt: skip


# ── L'agent attend l'accord ────────────────────────────────────────────────────────────────────


def demander(tache, vise):
    """Dit, et redit tant que la commande attend, que cette tâche voudrait tester cette version."""
    with _tenir() as lu:
        lu["demandes"][tache] = {"vise": _vise(vise), "version": visee.en_clair(vise), "vu": time.time()}


def oublier(tache):
    with _tenir() as lu:
        lu["demandes"].pop(tache, None)


def _vise(vise):
    return {"vue": vise["vue"], "commit": vise["commit"]}


# ── Le propriétaire touche « Tester » ──────────────────────────────────────────────────────────


def voulue(tache, sur_main=False):
    """(tâche, version visée, son nom) de ce que ce toucher accorde : ce qu'un agent de cette tâche attend, sinon la version que « Voir » montre. Sur la branche
    principale, la plus ancienne demande qui la vise ; sans demande, elle n'est à aucune tâche. RuntimeError : cette tâche n'existe pas."""
    demandes = _lu()["demandes"]
    if sur_main:
        tache = next((nom for nom, d in demandes.items() if d["vise"]["vue"] == visee.MAIN), "")
    if (d := demandes.get(tache)) and (sur_main or d["vise"]["vue"] != visee.MAIN):
        return tache, d["vise"], d["version"]
    vise = visee.de_main() if sur_main else visee.choisie(tache)
    return tache, _vise(vise), visee.en_clair(vise)


def accorder(tache, vise, version):
    """(identifiant, preuve de départ) d'un test neuf : la preuve est à l'onglet qui s'ouvre. Celui que cette tâche avait encore s'arrête."""
    t, depart = time.time(), secrets.token_urlsafe(24)
    neuf = {"id": secrets.token_hex(6), "tache": tache, "vise": _vise(vise), "version": version, "etat": PREPARE, "fin": "", "depuis": t, "jusqu": t + PREPARER, "maj": t, "depart": _empreinte(depart),
            "jeton": None, "vues": {}, "cote": "", "onglet": "", "vu": t, "parti": None, "travail": None, "n": 0, "prepare": False}  # fmt: skip
    with _tenir() as lu:
        for e in lu["essais"]:
            if e["tache"] == tache and e["etat"] != FINI:
                _finir(e, "remplacé par un test plus récent")
        lu["essais"].append(neuf)
    ranger()
    return neuf["id"], depart


def en_depart(ident, depart):
    """Le test que cet onglet vient d'ouvrir, s'il n'est pas encore dans l'app. Refus sinon."""
    e = trouver(ident)
    if not e or e["etat"] not in (PREPARE, OUVERT) or not hmac.compare_digest(e["depart"], _empreinte(depart)):
        raise Refus((e and e["fin"]) or "ce test n'attend plus cet onglet")
    return e


def noter_preparation(ident):
    """Son aperçu est demandé : s'il échoue maintenant, cela se dit, et ne se relance pas tout seul."""
    with _tenir() as lu:
        for e in lu["essais"]:
            if e["id"] == ident:
                e["prepare"] = True


def ouvrir(ident, vues):
    """Le jeton de l'onglet, qui part vers l'app. `vues` : {côté: ce que nginx dira de lui}. Tant que l'app n'a pas répondu, il peut en redemander un."""
    jeton, t = secrets.token_urlsafe(32), time.time()
    with _tenir() as lu:
        e = next((e for e in lu["essais"] if e["id"] == ident and e["etat"] in (PREPARE, OUVERT)), None)
        if not e:
            raise Refus("ce test n'attend plus cet onglet")
        e.update(etat=OUVERT, jeton=_empreinte(jeton), vues=vues, cote=VERSION if VERSION in vues else MAIN, vu=t, maj=t, jusqu=t + DUREE)
        lu["demandes"].pop(e["tache"], None)
    return jeton


def arreter(ident="", tache=None, raison=ARRET):
    """Ce test, ou celui de cette tâche ; faux s'il n'y en a pas."""
    with _tenir() as lu:
        vus = [e for e in lu["essais"] if e["etat"] != FINI and (e["id"] == ident or tache is not None and e["tache"] == tache)]
        for e in vus:
            _finir(e, raison)
        return bool(vus)


# ── Avec l'onglet ──────────────────────────────────────────────────────────────────────────────


def _sien(lu, jeton, vue, onglet=None):
    """Le test de ce jeton, s'il dure, dans l'onglet et sur la version accordés."""
    e = next((e for e in lu["essais"] if e["jeton"] and hmac.compare_digest(e["jeton"], _empreinte(jeton))), None)
    if not e or e["etat"] == FINI:
        raise Refus(e["fin"] if e else "ce test est fini")
    if e["vues"].get(e["cote"]) != vue:
        _finir(e, "ce navigateur est passé à une autre version : l'accord ne valait que pour celle-ci")
        return None
    if onglet is not None and e["onglet"] != onglet:
        raise Refus("le test continue dans un autre onglet")
    e["vu"] = time.time()
    return e


@contextlib.contextmanager
def _avec(jeton, vue, onglet=None):
    """Son test, à changer sous verrou. Ce qui l'arrête s'écrit avant d'être refusé."""
    with _tenir() as lu:
        if e := _sien(lu, jeton, vue, onglet):
            yield e
    if not e:
        raise Refus("ce navigateur est passé à une autre version")


def arriver(jeton, vue, onglet):
    """Une page de l'app vient de se charger dans l'onglet : elle prend la suite de la précédente, et le dernier arrivé est le seul. Rend ce que son bandeau
    dit, et le travail que la page d'avant n'a pas rendu."""
    with _avec(jeton, vue) as e:
        e.update(etat=ACTIF, onglet=onglet, parti=None, maj=time.time())
        w = e["travail"]
        dit = {"tache": e["tache"], "version": e["version"] if e["cote"] == VERSION or e["vise"]["vue"] == visee.MAIN else reglages.BRANCHE, "jusqu": e["jusqu"], "en_cours": w["n"] if w and w["etat"] == PRIS else None}
    return dit


def battre(jeton, vue, onglet):
    """Il travaille encore ; Refus s'il doit s'arrêter."""
    with _avec(jeton, vue, onglet):
        pass


def partir(jeton, vue, onglet):
    with _avec(jeton, vue, onglet) as e:
        e["parti"] = time.time()


def guetter(jeton, vue, onglet, duree, pas=0.25):
    """Attend, sans rien écrire, qu'un travail soit demandé à cet onglet ou que son test finisse. Faux si rien n'est venu."""
    fin, empreinte = time.monotonic() + duree, _empreinte(jeton)
    while True:
        e = next((e for e in _lu()["essais"] if e["jeton"] == empreinte), None)
        if not e or e["etat"] == FINI or e["onglet"] != onglet or e["vues"].get(e["cote"]) != vue or e["travail"] and e["travail"]["etat"] == ATTEND:
            return True
        if time.monotonic() > fin:
            return False
        time.sleep(pas)


def stopper(jeton, vue, onglet):
    """« Arrêter », dans le bandeau de l'app."""
    with _avec(jeton, vue, onglet) as e:
        _finir(e, ARRET)


def prendre(jeton, vue, onglet):
    """Le travail qui attend cet onglet, remis une fois, avec ce qu'il faut saisir ; None s'il n'y en a pas."""
    with _avec(jeton, vue, onglet) as e:
        w = e["travail"]
        if not w or w["etat"] != ATTEND:
            return None
        w["etat"], textes = PRIS, _vider(e["id"], w["n"])
        demande = json.loads(json.dumps(w["demande"]))
        for g in demande.get("suite") or ():
            if "texte" in g:
                g["texte"] = textes.pop(0) if textes else ""
    return {"n": w["n"], "sorte": w["sorte"], **demande}


def changer(jeton, vue, onglet, cote):
    """Ce que nginx dira de cet onglet une fois passé de ce côté de l'accord. Refus : il n'en fait pas partie, ou aucun travail ne le demande."""
    with _avec(jeton, vue, onglet) as e:
        w = e["travail"]
        if cote not in e["vues"] or not w or w["etat"] != PRIS or w["demande"].get("cote") != cote:
            raise Refus("cette version n'est pas dans l'accord")
        e["cote"] = cote
        return e["vues"][cote]


def rendre(jeton, vue, onglet, n, dit):
    """Ce qu'a donné le travail `n`, déjà refait (tester/recevoir.py). Refus : ce n'est pas celui qu'on attend."""
    with _avec(jeton, vue, onglet) as e:
        w = e["travail"]
        if not w or w["n"] != n or w["etat"] != PRIS:
            raise Refus("ce travail n'attend plus")
        commun.ecrire_json(_rendu(e["id"], n), {"tache": e["tache"], "version": e["version"], "cote": e["cote"], "t": time.time(), **dit}, indent=None, mode=0o600)
        e["travail"] = None
    ranger()


def garder_image(jeton, vue, onglet, n, octets):
    with _avec(jeton, vue, onglet) as e:
        if not e["travail"] or e["travail"]["n"] != n or octets[:3] != b"\xff\xd8\xff":
            raise Refus("cette image n'est pas attendue")
        with open(os.open(image(e["id"], n), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(octets)


# ── Ce que demande l'agent ─────────────────────────────────────────────────────────────────────


def _rendu(ident, n):
    return f"{dossier()}/rendu-{ident}-{n}.json"


def image(ident, n):
    return f"{dossier()}/image-{ident}-{n}.jpg"


def _boite(ident, n):
    return f"{dossier()}/boite-{ident}-{n}"


@contextlib.contextmanager
def _remplir(ident, n, textes):
    """Un tube qui tient ces textes dans la mémoire du noyau, le temps du travail : rien ne s'en écrit sur le disque."""
    if not textes:
        yield
        return
    octets = json.dumps(textes).encode()
    if len(octets) > TEXTES:
        raise ValueError("trop de texte à saisir à la fois")
    os.mkfifo(_boite(ident, n), 0o600)
    bout = os.open(_boite(ident, n), os.O_RDWR | os.O_NONBLOCK)
    try:
        os.write(bout, octets)
        yield
    finally:
        os.close(bout)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(_boite(ident, n))


def _vider(ident, n):
    try:
        bout = os.open(_boite(ident, n), os.O_RDONLY | os.O_NONBLOCK)
    except FileNotFoundError:
        return []
    try:
        lu = b""
        while morceau := os.read(bout, 65536):
            lu += morceau
            if lu.endswith(b"]"):
                with contextlib.suppress(ValueError):
                    return json.loads(lu)
    except BlockingIOError:
        pass
    finally:
        os.close(bout)
    return []


def faire(ident, sorte, demande, delai, pas=0.2):
    """Fait faire ce travail à l'onglet, et l'attend : ce qu'il a rendu, avec « n ». Arrete : le test a fini avant. RuntimeError : il est occupé, ou trop long."""
    textes = [g["texte"] for g in demande.get("suite") or () if "texte" in g]
    sans = {**demande, **({"suite": [{**g, "texte": ""} if "texte" in g else g for g in demande["suite"]]} if "suite" in demande else {})}
    with _tenir() as lu:
        e = next((e for e in lu["essais"] if e["id"] == ident), None)
        if not e or e["etat"] == FINI:
            raise Arrete(e["fin"] if e else "ce test est fini")
        if e["travail"]:
            raise RuntimeError("cet onglet fait déjà un travail : attends qu'il soit rendu")
        n = e["n"] = e["n"] + 1
    with _remplir(ident, n, textes):
        with _tenir() as lu:
            e = next(e for e in lu["essais"] if e["id"] == ident)
            if e["etat"] == FINI:
                raise Arrete(e["fin"])
            if e["travail"]:  # une autre commande est passée entre-temps
                raise RuntimeError("cet onglet fait déjà un travail : attends qu'il soit rendu")
            e["travail"] = {"n": n, "sorte": sorte, "demande": sans, "etat": ATTEND, "limite": time.time() + delai}
        try:
            fin = time.monotonic() + delai
            while not os.path.exists(_rendu(ident, n)):
                e = trouver(ident)
                if e["etat"] == FINI:
                    raise Arrete(e["fin"])
                if time.monotonic() > fin:
                    raise RuntimeError("l'onglet n'a pas rendu ce travail à temps : il ne sera pas rejoué. Demande au propriétaire s'il est toujours à l'écran")
                time.sleep(pas)
        finally:
            with _tenir() as lu:
                for e in lu["essais"]:
                    if e["id"] == ident and e["travail"] and e["travail"]["n"] == n:
                        e["travail"] = None
    dit = commun.lire_json(_rendu(ident, n))
    with contextlib.suppress(FileNotFoundError):
        os.unlink(_rendu(ident, n))
    return {"n": n, **dit}


def retenir(tache, bilan):
    """Garde ce qui a été rendu à l'agent, pour le détail qu'il en demandera."""
    commun.ecrire_json(f"{dossier()}/resume-{secrets.token_hex(6)}.json", {"tache": tache, **bilan}, indent=None, mode=0o600)
    ranger()


def dernier(tache):
    """Le dernier bilan de cette tâche, et d'elle seule."""
    vus = sorted((x.path for x in os.scandir(dossier()) if x.name.startswith("resume-")), key=os.path.getmtime, reverse=True)
    if dit := next((d for c in vus if (d := commun.lire_json(c)).get("tache") == tache), None):
        return dit
    raise RuntimeError("rien n'a encore été mesuré ici, ou c'est trop vieux : un test se garde un jour")


def ranger():
    """Retire ce qui a fait son temps."""
    for sorte in ("rendu", "image", "boite", "resume"):
        vus = []
        for x in os.scandir(dossier()):
            if x.name.startswith(sorte + "-"):
                with contextlib.suppress(FileNotFoundError):
                    vus.append((x.stat().st_mtime, x.path))
        for k, (quand, chemin) in enumerate(sorted(vus, reverse=True)):
            if k >= FICHIERS or time.time() - quand > GARDE:
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(chemin)
