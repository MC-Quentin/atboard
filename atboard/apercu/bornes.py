"""Ce qu'un agent peut demander d'aperçus. En construire un coûte (des minutes de CI, la machine) et un agent en demanderait un par commit : entre deux
aperçus NEUFS d'une même tâche il se passe un délai, il y en a tant par jour (`[apercu] agent_delai` et `agent_par_jour`, réglables dans la page),
et une version qui a échoué ne repart pas pour lui.

Jamais bornés : le geste d'une personne, la branche principale, ce que l'outil prépare d'avance (taches/apercus_seuls.py), un aperçu déjà ouvert et
une version déjà construite. Un refus tombe avant que rien ne parte ni ne cède sa place ; il dit pourquoi, quand redemander, et quoi faire d'ici là."""

import contextlib
import os
import re
import time

from atboard.socle import ajustes, commun, reglages, systeme

PERSONNE, AGENT, OUTIL = "personne", "agent", "outil"  # de qui vient une demande
JOUR = 86400
GARDES = 300  # échecs retenus
LIGNES, SIGNES = 40, 3000  # la fin d'un journal que lit un agent
_COULEURS = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


class Refus(RuntimeError):
    """Cet aperçu ne part pas, et rien n'a changé. Un module du projet en lève un aussi (docs/modules.md). `quand` : l'heure où redemander, en
    secondes ; `en_attendant` : quoi faire d'ici là."""

    def __init__(self, pourquoi, quand=None, en_attendant=""):
        self.pourquoi, self.quand, self.en_attendant = pourquoi, quand, en_attendant
        super().__init__(f"{pourquoi}{f' ; redemande {heure(quand)}' if quand else ''}.{f' En attendant : {en_attendant}.' if en_attendant else ''}")

    def dire(self):
        return {"pourquoi": self.pourquoi, "quand": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.quand)) if self.quand else None, "en_attendant": self.en_attendant or None}


def heure(quand):
    """« à 14:32 », « demain à 09:10 », « le 02/01 à 09:10 », à l'heure de la machine. À la minute d'après : jamais trop tôt."""
    quand = quand + 59
    jour = lambda t: time.strftime("%Y%m%d", time.localtime(t))  # noqa: E731
    mot = "à %H:%M" if jour(quand) == jour(time.time()) else "demain à %H:%M" if jour(quand) == jour(time.time() + JOUR) else "le %d/%m à %H:%M"
    return time.strftime(mot, time.localtime(quand))


def qui():
    """(« agent », sa tâche) si cette commande est lancée depuis une session d'agent, où qu'il se soit mis ; sinon (« personne », ""). Il arrête une méprise ;
    ce n'est pas une barrière."""
    racines = [os.path.realpath(p) + "/" for p in (*reglages.WT_PREFIXES, reglages.DISCUSSIONS)]
    for pid in systeme.lignee(os.getpid()):
        with contextlib.suppress(OSError):
            ici = os.readlink(f"/proc/{pid}/cwd") + "/"
            if racine := next((r for r in racines if ici.startswith(r) and len(ici) > len(r)), None):
                return AGENT, ici[len(racine):].split("/", 1)[0]
    return (AGENT if os.environ.get("CLAUDECODE") else PERSONNE), ""


# ── Ce qui s'en retient ────────────────────────────────────────────────────────────────────────


def _fichier():
    return f"{reglages.STATE}/{reglages.A_PART}/apercus-agents.json"


def _lire():
    """{demandes: [{t, tache, sha}], echecs: {sha: {t, message, journal}}}."""
    lu = commun.lire_json(_fichier())
    demandes, echecs = lu.get("demandes"), lu.get("echecs")
    return {"demandes": [d for d in demandes if isinstance(d, dict) and d.get("t")] if isinstance(demandes, list) else [], "echecs": echecs if isinstance(echecs, dict) else {}}


def _changer(geste):
    """Un état qui ne s'écrit pas n'empêche aucun aperçu."""
    try:
        os.makedirs(os.path.dirname(_fichier()), mode=0o755, exist_ok=True)
        with commun.verrou(os.path.dirname(_fichier()), ".apercus-agents"):
            vu = _lire()
            geste(vu)
            vu["demandes"] = [d for d in vu["demandes"] if time.time() - d["t"] < JOUR]
            vu["echecs"] = dict(sorted(vu["echecs"].items(), key=lambda kv: kv[1].get("t") or 0)[-GARDES:])
            commun.ecrire_json(_fichier(), vu, mode=0o600)  # la fin d'un journal n'est qu'aux agents d'ici
    except OSError as exc:
        commun.dire(f"aperçus des agents : {type(exc).__name__}")


def fin_utile(journal):
    """La fin d'un journal, sans ses couleurs ni ses lignes vides : ce qu'il faut pour corriger."""
    lignes = [x.rstrip().rpartition("\r")[2] for x in _COULEURS.sub("", str(journal or "")).split("\n")]
    return "\n".join([x for x in lignes if x.strip()][-LIGNES:])[-SIGNES:]


def echouer(sha, message, journal=""):
    """La préparation de cette version a échoué, qui que ce soit qui l'ait demandée."""
    if sha:
        _changer(lambda vu: vu["echecs"].update({sha: {"t": int(time.time()), "message": str(message or "")[:600], "journal": fin_utile(journal)}}))


def reussir(sha):
    """Elle a fini par aboutir : une personne l'a retentée."""
    if sha in _lire()["echecs"]:
        _changer(lambda vu: vu["echecs"].pop(sha, None))


def compter(tache, sha):
    _changer(lambda vu: vu["demandes"].append({"t": time.time(), "tache": tache, "sha": sha}))


# ── La règle ───────────────────────────────────────────────────────────────────────────────────


NE_REPART_PAS = Refus("cette version a déjà échoué : elle ne repart pas pour un agent", en_attendant="corrige, commite, et demande l'aperçu du commit suivant")


def echec_de(sha):
    """L'échec connu de cette version, {message, journal, refus}, ou None."""
    vu = _lire()["echecs"].get(sha)
    return vu and {"message": vu.get("message"), "journal": vu.get("journal"), "refus": NE_REPART_PAS.dire()}


def verifier(tache, prets=None):
    """Lève `Refus` si cette tâche vient d'en demander un neuf, ou en a eu son compte. Après un échec, la version suivante n'attend pas. `prets` : {commit: adresse}
    de ceux qui répondent."""
    vu, now = _lire(), time.time()
    siennes = sorted((d for d in vu["demandes"] if d.get("tache") == tache and now - d["t"] < JOUR), key=lambda d: d["t"])
    delai, par_jour = 60 * ajustes.valeur("apercu.agent_delai"), ajustes.valeur("apercu.agent_par_jour")
    encore = next((d["sha"] for d in reversed(siennes) if d.get("sha") in (prets or {})), None)
    attendre = "réunis tes changements dans un seul commit et lance les tests de ce que tu touches" + (f" ; ta version {encore[:8]} répond toujours à {prets[encore]}" if encore else "")
    nom = f"« {tache} »" if tache else "un agent sans tâche"
    if par_jour and len(siennes) >= par_jour:
        raise Refus(f"{nom} a déjà demandé {len(siennes)} aperçus neufs en 24 h, pour {par_jour} permis", siennes[-par_jour]["t"] + JOUR, f"{attendre} ; le propriétaire, lui, peut ouvrir celui-ci depuis la page")
    if delai and siennes and now - siennes[-1]["t"] < delai and siennes[-1].get("sha") not in vu["echecs"]:
        raise Refus(f"{nom} a demandé un aperçu neuf il y a {max(1, round((now - siennes[-1]['t']) / 60))} min, et il en faut {delai // 60} entre deux", siennes[-1]["t"] + delai, attendre)
