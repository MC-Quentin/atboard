"""Ce qu'un agent demande au navigateur d'une machine jumelée : une file d'un seul travail, remise à la machine quand elle appelle, rendue par elle.

Un dossier par machine, à ce compte seul, à côté de `jumelage.json` : `etat.json` (qui s'en sert, sur quelle adresse, le travail en cours), les dernières
images et les dernières traces. Un travail qui n'est pas rendu à temps est oublié, jamais rejoué. L'accord se relit à chaque remise : repris, le
navigateur se ferme dans la seconde. Ce qui a été saisi quitte le fichier avec son travail, et n'est écrit nulle part ailleurs."""

import contextlib
import functools
import json
import os
import re
import secrets
import shutil
import time

from atboard.jumelage import capacites, gestes, registre
from atboard.socle import commun, reglages

NAVIGATEUR = "navigateur"
SANS_GESTE, EN_TOUT = 600, 3600  # secondes ; la machine les compte aussi (poste.py)
DELAIS = {"ouvrir": 150, "tracer": 120}  # secondes laissées à un travail ; les autres :
DELAI, PAS = 75, 0.15
LIGNE, OCTETS = 64 << 10, 25 << 20  # un rendu : ce qu'il dit, puis l'image ou la trace
IMAGES, TRACES, GARDE = 20, 3, 86400  # au plus, et secondes
PAGE, LA_BAS = "page", "machine"  # qui a dit « Arrêter »
IDENT = re.compile(r"[0-9a-f]{12}")


class Echec(RuntimeError):
    """Ce travail n'est pas fait : un mot pour le programme, une phrase pour l'agent."""

    def __init__(self, raison, phrase):
        super().__init__(phrase)
        self.raison = raison


def adresses():
    """Les origines de ce projet : l'app que sert Atboard, puis celles de ses réglages. Jamais la page. Une qui ne va pas est dite, et laissée."""
    faites = []
    for dite in [*([reglages.APP_SERVIE] if reglages.APP_MAIN else []), *(reglages.JUMELAGE_ADRESSES if isinstance(reglages.JUMELAGE_ADRESSES, list) else [])]:
        try:
            faites = gestes.adresses_refaites([*faites, dite], jamais=reglages.ORIGIN)
        except ValueError as exc:
            commun.dire(f"[jumelage] adresses : {exc}")
    return faites


def brancher():
    capacites.brancher(NAVIGATEUR, {g: functools.partial(_refaire, g) for g in gestes.GESTES})


def _refaire(geste, demande):
    return gestes.geste_refait(geste, demande, adresses())


# ── Le dossier d'une machine ───────────────────────────────────────────────────────────────────


def _racine():
    return os.path.join(os.path.dirname(reglages.JUMELAGE), "navigateur")


def dossier(ident):
    if not IDENT.fullmatch(ident):
        raise ValueError("cette machine n'existe pas")
    return os.path.join(_racine(), ident)


def _a_jour(e, t):
    """Ce qui est gardé, le temps passé compris."""
    o, w = e.get("ouverture"), e.get("travail")
    if w and t > w["limite"]:
        e["travail"] = w = None
    if o and not w and (t - o["vu"] > SANS_GESTE or t - o["depuis"] > EN_TOUT):
        e["ouverture"] = None
    return e


def lire(ident):
    return _a_jour(commun.lire_json(f"{dossier(ident)}/etat.json"), time.time())


@contextlib.contextmanager
def _changer(ident):
    ici = dossier(ident)
    os.makedirs(_racine(), mode=0o700, exist_ok=True)
    os.makedirs(ici, mode=0o700, exist_ok=True)
    with commun.verrou(ici):
        e = lire(ident)
        yield e
        commun.ecrire_json(f"{ici}/etat.json", e, mode=0o600)


def _fichiers(ident, sorte):
    """Les images ou les traces gardées, la plus récente en tête."""
    try:
        vus = [x for x in os.scandir(dossier(ident)) if x.name.startswith(f"{sorte}-")]
    except FileNotFoundError:
        return []
    return [x.path for x in sorted(vus, key=lambda x: x.stat().st_mtime, reverse=True)]


def ranger():
    """Retire ce qui a fait son temps : les images et les traces d'hier, et tout ce qui vient d'une machine qui n'est plus jumelée."""
    with contextlib.suppress(FileNotFoundError):
        jumelees = registre.machines(registre.JUMELEE)
        for nom in os.listdir(_racine()):
            if nom not in jumelees:
                shutil.rmtree(os.path.join(_racine(), nom), ignore_errors=True)
                continue
            for sorte, combien in (("image", IMAGES), ("trace", TRACES)):
                for k, chemin in enumerate(_fichiers(nom, sorte)):
                    with contextlib.suppress(FileNotFoundError):
                        if k >= combien or time.time() - os.path.getmtime(chemin) > GARDE:
                            os.unlink(chemin)


def _garder(ident, sorte, travail, octets):
    chemin = f"{dossier(ident)}/{sorte}-{travail}.{'jpg' if sorte == 'image' else 'json.gz'}"
    with open(os.open(chemin, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(octets)
    return chemin


# ── Ce que demande un agent ────────────────────────────────────────────────────────────────────

PHRASES = {"arretee": "le propriétaire a arrêté le navigateur : ne le rouvre pas, dis-lui ce que tu voulais y voir",
           "occupee": "un autre travail s'en sert", "fermee": "aucun navigateur n'est ouvert pour cette tâche : atboard navigateur ouvrir",
           "delai": "la machine n'a pas répondu à temps (en veille ?) : rien ne sera rejoué"}  # fmt: skip


def _empeche(ident):
    """Lève Echec si cette machine ne peut rien faire à l'instant."""
    machine = registre.machines().get(ident)
    if raison := capacites.raison(machine, NAVIGATEUR) if machine else "retiree":
        raise Echec(raison, capacites.MANQUES[raison])


def _poser(ident, tache, geste, demande, plus):
    """Le travail, posé dans la file : son identifiant."""
    try:
        refaite = capacites.controler(ident, NAVIGATEUR, geste, demande)
    except ValueError as exc:
        _empeche(ident)
        raise Echec("demande", str(exc)) from None
    with _changer(ident) as e:
        t, o = time.time(), e.get("ouverture")
        if e.get("arretee"):
            raise Echec("arretee", PHRASES["arretee"])
        if e.get("travail") or o and o["tache"] != tache:
            raise Echec("occupee", f"{PHRASES['occupee']} ({o['tache'] or 'une personne'})" if o else PHRASES["occupee"])
        if geste == "ouvrir":
            o = e["ouverture"] = {"id": o["id"] if o else secrets.token_hex(6), "tache": tache, "depuis": o["depuis"] if o else t, **plus, "adresse": refaite["adresse"].split("?")[0].split("#")[0]}
        elif not o:
            raise Echec("fermee", PHRASES["fermee"])
        o["vu"] = t
        e["travail"] = {"id": secrets.token_hex(8), "ouverture": o["id"], "tache": tache, "geste": geste, "demande": refaite, "limite": t + DELAIS.get(geste, DELAI)}
        e["rendu"] = None
        return e["travail"]


def demander(ident, tache, geste, demande, **plus):
    """Le fait faire, et l'attend : {…, "fichier": l'image ou la trace, ou None}. Echec : pourquoi il n'est pas fait. `plus` : ce que la page dira de cette
    ouverture."""
    _empeche(ident)
    travail = _poser(ident, tache, geste, demande, plus)
    try:
        while True:
            e = lire(ident)
            if (rendu := e.get("rendu")) and rendu["id"] == travail["id"]:
                break
            if e.get("arretee") or geste != "fermer" and not e.get("ouverture"):
                raise Echec("arretee" if e.get("arretee") else "fermee", PHRASES["arretee" if e.get("arretee") else "fermee"])
            _empeche(ident)
            if time.time() > travail["limite"]:
                raise Echec("delai", PHRASES["delai"])
            time.sleep(PAS)
    finally:
        with _changer(ident) as e:
            if e.get("travail") and e["travail"]["id"] == travail["id"]:  # pas rendu : ce qu'il portait ne reste pas
                e["travail"] = None
            e["rendu"] = None
    if not rendu["dit"].get("ok"):
        raise Echec(str(rendu["dit"].get("raison") or "navigateur")[:20], commun.court(str(rendu["dit"].get("erreur") or "sans raison"), 400))
    return {**rendu["dit"], "fichier": rendu["fichier"]}


# ── Avec la machine ────────────────────────────────────────────────────────────────────────────


def nouvelles(ident, dit):
    """Ce que la machine dit de son navigateur, à chaque appel."""
    dit, e = dit if isinstance(dit, dict) else {}, lire(ident)
    fermee, perdue = dit.get("fermee") is True, e.get("ouverture") and not e.get("travail") and dit.get("ouverture") != e["ouverture"]["id"]
    if perdue or fermee != (e.get("arretee") == LA_BAS) and e.get("arretee") != PAGE:
        with _changer(ident) as e:
            if e.get("arretee") != PAGE:
                e["arretee"] = LA_BAS if fermee else None
            if e.get("ouverture") and not e.get("travail") and dit.get("ouverture") != e["ouverture"]["id"]:  # relu sous le verrou
                e["ouverture"] = None


def pour_elle(ident):
    """(ce que la machine doit savoir de son navigateur, une marque qui change avec lui)."""
    machine = registre.machines().get(ident)
    e = lire(ident) if machine and not capacites.raison(machine, NAVIGATEUR) else {}
    if e.get("arretee"):
        e = {}
    o, w = e.get("ouverture"), e.get("travail")
    dit = {"ouverture": o["id"] if o else None, "travail": {k: w[k] for k in ("id", "ouverture", "tache", "geste", "demande")} if w else None}
    return dit, f"{dit['ouverture'] or ''}.{w['id'] if w else ''}"


def rendre(ident, corps):
    """Ce qu'un travail a donné. ValueError : ce n'est pas celui qu'on attend, rien n'en est gardé."""
    ligne, _, octets = corps.partition(b"\n")
    dit = json.loads(ligne) if len(ligne) <= LIGNE else None
    if not isinstance(dit, dict):
        raise ValueError("rendu illisible")
    with _changer(ident) as e:
        w, o = e.get("travail"), e.get("ouverture")
        if not w or dit.get("id") != w["id"]:
            raise ValueError("ce travail n'attend plus")
        sorte = "trace" if octets[:2] == b"\x1f\x8b" and w["geste"] == "tracer" else "image" if octets[:3] == b"\xff\xd8\xff" else ""
        fichier = _garder(ident, sorte, w["id"], octets) if sorte else None
        e.update(travail=None, rendu={"id": w["id"], "dit": dit, "fichier": fichier})
        if o:
            o["vu"] = time.time()
            if sorte == "image":
                o["image"] = w["id"]
            if dit.get("ouverte") is not True:
                e["ouverture"] = None
    ranger()


# ── Avec le propriétaire ───────────────────────────────────────────────────────────────────────


def arreter(ident, oui):
    """Ferme le navigateur, et n'en laisse rouvrir aucun avant que le propriétaire le dise. Ce qui a été arrêté là-bas ne se lève que là-bas."""
    registre.noter(ident, "navigateur : arrêté depuis la page" if oui else "navigateur : les agents peuvent reprendre")
    with _changer(ident) as e:
        if oui:
            e.update(arretee=PAGE, ouverture=None, travail=None)
        elif e.get("arretee") == PAGE:
            e["arretee"] = None


def montrer(ident):
    """Pour la page : qui s'en sert, où, et la dernière image."""
    e = lire(ident)
    o = e.get("ouverture")
    images = _fichiers(ident, "image")
    derniere = re.search(r"image-([0-9a-f]{16})\.jpg$", images[0]) if images else None
    return {"arretee": e.get("arretee") or "", "ouverture": {k: o.get(k) for k in ("tache", "adresse", "version", "depuis", "vu")} if o else None,
            "image": {"id": derniere[1], "t": os.path.getmtime(images[0])} if derniere else None}  # fmt: skip


def image(ident, quoi):
    """Les octets de cette image, ou None."""
    if re.fullmatch(r"[0-9a-f]{16}", quoi):
        with contextlib.suppress(OSError, ValueError), open(f"{dossier(ident)}/image-{quoi}.jpg", "rb") as f:
            return f.read()
    return None
