"""Les machines jumelées : l'invitation ouverte, les jumelages, leur durée, leur fin. Tout se décide ici, sous verrou.

Un jumelage va de l'un à l'autre : la page ouvre une invitation (un code court, une fois, dix minutes) ; la machine la rend avec l'empreinte d'un
jeton qu'elle vient de créer et qu'elle garde (« attente ») ; le propriétaire compare un nombre des deux côtés et confirme (« jumelee »). Retirée
d'ici ou de là-bas, refusée, ou sa durée passée, elle est « finie » : son jeton ne vaut plus rien, et sa ligne reste un temps pour dire pourquoi.

Gardé dans `jumelage.json`, dans l'état de l'installation qui a la page : ses machines servent à tous les projets qu'elle montre. Ni code ni jeton
n'y sont, seulement leur empreinte : lire ce fichier ne permet pas de se faire passer pour une machine."""

import contextlib
import hashlib
import hmac
import os
import re
import secrets
import time

from atboard.jumelage import infos
from atboard.socle import commun, reglages

ATTENTE, JUMELEE, FINIE = "attente", "jumelee", "finie"
DUREES = {"heure": 3600, "jour": 86400, "semaine": 7 * 86400, "toujours": None}
DELAI = 600  # secondes : pour rendre un code, puis pour confirmer
ESSAIS = 20  # codes faux, après quoi l'invitation est perdue : on n'en essaie pas des milliers
SIGNES = "23456789ABCDEFGHJKMNPQRSTVWXYZ"  # rien qui se confonde à la lecture
AU_PLUS, FINIES, JOURNAL = 10, 10, 50
EN_LIGNE = 75  # secondes sans nouvelles ; elle en donne toutes les 25 (porte.py)
EMPREINTE = re.compile(r"[0-9a-f]{64}")
# Pourquoi c'est fini, tel que la page et la machine le disent.
FINS = {"page": "retirée depuis la page", "machine": "retirée depuis la machine", "duree": "sa durée est passée", "refus": "refusée dans la page", "delai": "pas confirmée à temps"}


class Refus(ValueError):
    """Pourquoi cette machine n'entre pas : un mot pour le compagnon, une phrase pour qui la lit."""

    def __init__(self, raison, phrase):
        super().__init__(phrase)
        self.raison = raison


REFUS = {
    "inconnu": "ce code n'est pas le bon",
    "expire": "ce code a expiré : demandes-en un autre dans la page",
    "utilise": "ce code a déjà servi : demandes-en un autre dans la page",
    "epuise": "trop de codes faux : demandes-en un autre dans la page",
}  # fmt: skip


def empreinte(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


def nombre(empreinte_du_jeton):
    """Ce que les deux côtés montrent et que le propriétaire compare : une autre machine qui aurait pris le code en montrerait un autre."""
    n = int(hashlib.sha256(f"atboard:{empreinte_du_jeton}".encode()).hexdigest(), 16) % 1_000_000
    return f"{n // 1000:03d} {n % 1000:03d}"


def _pareil(a, b):
    return hmac.compare_digest(str(a).encode(), str(b).encode())


# ── Le fichier ─────────────────────────────────────────────────────────────────────────────────


def _dire(machine, mot, t):
    machine["journal"] = [*machine.get("journal", []), [int(t), mot]][-JOURNAL:]


def _finir(machine, raison, t):
    """Son jeton ne vaut plus rien dès cet instant ; ce qui lui était accordé s'en va avec."""
    machine.update(etat=FINIE, raison=raison, finie=t, capacites=[], accepte=[], en_cours=[])
    _dire(machine, FINS[raison], t)


def _a_jour(garde, t):
    """Ce qui est gardé, le temps passé compris : une durée finie l'est, que quelqu'un l'ait écrit ou non."""
    machines = garde.setdefault("machines", {})
    for m in machines.values():
        if m["etat"] == ATTENTE and t >= m["demande"] + DELAI:
            _finir(m, "delai", m["demande"] + DELAI)
        elif m["etat"] == JUMELEE and m["fin"] and t >= m["fin"]:
            _finir(m, "duree", m["fin"])
    finies = sorted((m["finie"], ident) for ident, m in machines.items() if m["etat"] == FINIE)
    for _, ident in finies[:-FINIES]:
        del machines[ident]
    return garde


def lire():
    return _a_jour(commun.lire_json(reglages.JUMELAGE) if reglages.JUMELAGE else {}, time.time())


@contextlib.contextmanager
def _changer():
    """Ce qui est gardé, tenu le temps de le changer, puis réécrit ; une erreur n'écrit rien."""
    if reglages.ESSAI:
        raise ValueError("cette page est à l'essai : une machine se jumelle depuis celle qui est installée")
    if not reglages.JUMELAGE:
        raise ValueError("cette installation ne garde aucune machine")
    dossier = os.path.dirname(reglages.JUMELAGE)
    os.makedirs(dossier, mode=0o755, exist_ok=True)
    with commun.verrou(dossier, ".jumelage"):
        garde = lire()
        yield garde
        commun.ecrire_json(reglages.JUMELAGE, garde, mode=0o600)


def machines(etat=None):
    """{identifiant: machine}, celles de cet état seulement s'il est dit."""
    return {ident: m for ident, m in lire()["machines"].items() if etat in (None, m["etat"])}


def en_ligne(machine):
    return machine["etat"] == JUMELEE and not machine["arretee"] and time.time() - machine["vu"] < EN_LIGNE


# ── Les gestes du propriétaire, dans la page ───────────────────────────────────────────────────


def _vivantes(garde):
    return [m for m in garde["machines"].values() if m["etat"] != FINIE]


def inviter(duree):
    """Le code d'une invitation neuve ; celle d'avant ne vaut plus rien."""
    if duree not in DUREES:
        raise ValueError("cette durée n'existe pas")
    code = "".join(secrets.choice(SIGNES) for _ in range(8))
    with _changer() as garde:
        if len(_vivantes(garde)) >= AU_PLUS:
            raise ValueError(f"{AU_PLUS} machines au plus")
        garde["invitation"] = {"empreinte": empreinte(code), "fin": time.time() + DELAI, "duree": duree, "essais": 0, "utilisee": False}
    return f"{code[:4]}-{code[4:]}"


def invitation():
    """{fin, duree} de celle qui attend encore une machine, ou None."""
    vue = lire().get("invitation")
    ouverte = vue and not vue["utilisee"] and vue["essais"] < ESSAIS and time.time() < vue["fin"]
    return {"fin": vue["fin"], "duree": vue["duree"]} if ouverte else None


def annuler():
    with _changer() as garde:
        garde.pop("invitation", None)


def _trouver(garde, ident, *etats):
    machine = garde["machines"].get(ident) if isinstance(ident, str) else None
    if not machine or machine["etat"] not in etats:
        raise ValueError("cette machine n'attend plus" if etats == (ATTENTE,) else "cette machine n'est plus jumelée")
    return machine


def confirmer(ident):
    with _changer() as garde:
        machine, t = _trouver(garde, ident, ATTENTE), time.time()
        duree = DUREES[machine["duree"]]
        machine.update(etat=JUMELEE, depuis=t, fin=t + duree if duree else None)
        _dire(machine, "jumelée", t)


def retirer(ident):
    """La retire tout de suite, confirmée ou non : sa question en cours reçoit la réponse dans la seconde."""
    with _changer() as garde:
        machine = _trouver(garde, ident, ATTENTE, JUMELEE)
        _finir(machine, "refus" if machine["etat"] == ATTENTE else "page", time.time())


def noter(ident, mot):
    with _changer() as garde:
        _dire(_trouver(garde, ident, JUMELEE), mot, time.time())


def accorder(ident, capacite, oui):
    """Une capacité de la liste, accordée ou reprise. Ce que vaut cet accord se juge à chaque travail (capacites.controler)."""
    with _changer() as garde:
        machine = _trouver(garde, ident, JUMELEE)
        reste = [c for c in machine["capacites"] if c != capacite]
        machine["capacites"] = [*reste, capacite] if oui else reste
        _dire(machine, f"{capacite} : {'accordé' if oui else 'repris'}", time.time())


# ── Ce que demande la machine, par son compagnon ───────────────────────────────────────────────


def _raison(vue, code, t):
    """Pourquoi ce code n'ouvre rien, ou « » ; on ne dit « expiré » ou « déjà servi » qu'à qui a le bon."""
    if not vue:
        return "inconnu"
    if vue["essais"] >= ESSAIS:
        return "epuise"
    if not _pareil(vue["empreinte"], empreinte(re.sub(r"[^A-Z0-9]", "", code.upper()))):
        vue["essais"] += 1
        return "inconnu"
    return "utilise" if vue["utilisee"] else "expire" if t >= vue["fin"] else ""


def demander(code, jeton_empreinte, dit):
    """La machine rend son code : elle attend maintenant qu'on la confirme. Rend la durée qui lui est offerte, en secondes, ou None."""
    if not isinstance(code, str) or len(code) > 40 or not isinstance(jeton_empreinte, str) or not EMPREINTE.fullmatch(jeton_empreinte):
        raise Refus("inconnu", "demande illisible")
    with _changer() as garde:
        t, vue = time.time(), garde.get("invitation")
        raison = _raison(vue, code, t)
        if not raison:
            vue["utilisee"] = True
            machine = {"jeton": jeton_empreinte, "etat": ATTENTE, "demande": t, "duree": vue["duree"], "depuis": None, "fin": None, "vu": t, "arretee": False, "raison": "",
                       "infos": infos.refaire(dit), "capacites": [], "accepte": [], "en_cours": [], "journal": []}  # fmt: skip
            _dire(machine, "a rendu son code", t)
            garde["machines"][secrets.token_hex(6)] = machine
    if raison:
        raise Refus(raison, REFUS[raison])
    return DUREES[vue["duree"]]


def _du_jeton(garde, jeton):
    cherche, trouvee = empreinte(jeton), None
    for machine in garde["machines"].values():
        if _pareil(machine["jeton"], cherche):
            trouvee = machine
    if not trouvee:
        raise Refus("jeton", "cette machine n'est pas connue ici")
    return trouvee


def _pour_elle(machine):
    """Ce que le compagnon a besoin de savoir ; `marque` change avec lui."""
    reste = max(0, round(machine["fin"] - time.time())) if machine["fin"] else None
    su = {"etat": machine["etat"], "raison": machine["raison"], "dit": FINS.get(machine["raison"], ""), "capacites": machine["capacites"]}
    return {**su, "marque": empreinte(repr((su, machine["fin"])))[:12], "reste": reste}


def suivre(jeton):
    """Où en est le jumelage de ce jeton, sans rien noter."""
    return _pour_elle(_du_jeton(lire(), jeton))


def identifiant(jeton):
    """Celui de la machine qui porte ce jeton."""
    garde = lire()
    elle = _du_jeton(garde, jeton)
    return next(ident for ident, m in garde["machines"].items() if m is elle)


def contact(jeton, dit=None, accepte=(), en_cours=(), arret=False, tour=""):
    """Elle donne de ses nouvelles. Finie, elle l'apprend, et rien d'autre n'est noté. `tour` : ce lancement du compagnon ; arrêté, ce qu'il avait
    envoyé juste avant peut arriver après, et ne la dit pas reprise."""
    with _changer() as garde:
        machine, t = _du_jeton(garde, jeton), time.time()
        if machine["etat"] == FINIE or not arret and tour and tour == machine.get("arrete"):
            return _pour_elle(machine)
        if arret is not machine["arretee"]:
            _dire(machine, "arrêtée depuis la machine" if arret else "reprise", t)
        machine.update(vu=t, arretee=arret, arrete=tour if arret else "", accepte=list(accepte), en_cours=[] if arret else infos.en_cours(en_cours))
        if dit is not None:
            machine["infos"] = infos.refaire(dit)
        return _pour_elle(machine)


def quitter(jeton):
    """Retirée depuis la machine."""
    with _changer() as garde:
        machine = _du_jeton(garde, jeton)
        if machine["etat"] != FINIE:
            _finir(machine, "machine", time.time())
