"""Le service de la machine — ce qui tourne, pour quelle tâche, et si la machine étouffe.

  GET /traitements.json   (à l'adresse de la page, sans session : nginx ne l'ouvre qu'aux réseaux de la page)

Lu par la page, et par qui veut le même état ailleurs (un widget). Format (v = 1), heures en secondes (epoch) :

    v, t            1, et maintenant
    machine         mesurée à l'instant : etat (calme, chargee, saturee), cause (plafond_agents, memoire, processeur ou null),
                    attente_memoire_pct, charge, coeurs, memoire_mo, dispo_mo, swap_mo, agents_mo, agents_frein_mo
    releve          l'heure des listes qui suivent ; en retard : la machine peine à se lire ; null : pas encore lues
    taches          une entrée par tâche qui a une session ouverte ou un traitement : groupe, tache, branche, titre, pr, compte,
                    agent (travaille, attend ou null), depuis, mo, jetons. Ce qui travaille hors de ce projet, pour un autre
                    peut-être, a son nom pour groupe, et ni tâche ni branche
    en_cours        les traitements, chacun à sa tâche par `groupe` : genre, nom, ou (machine, github), etat, depuis, verrou
                    (false : lancé à côté du verrou des traitements lourds), mo, cpu_s, habitude_s, long
    attente         ceux qui attendent : le verrou, ou une place dans la CI
    termines        les derniers finis : genre, nom, ou, debut, fin, duree_s, resultat (ok, echec, memoire, coupe, vide ou null)
    github_releve   l'heure du dernier relevé de GitHub
    a_decider       ce qui attend le propriétaire, la plus ancienne attente d'abord : genre (question, pr, essai, livraison), tache, titre, pr,
                    depuis, lien (où y répondre), conseil (« aperçu conseillé », ou absent : rien ne l'exige). Relevé par le suivi des PR et par la page (pr/decider.py), lu ici
                    (livraison : l'accord qu'une tâche de livraison demande ; une mise à jour possible n'attend personne, elle n'y est pas)
    a_decider_releve   l'heure du dernier relevé des PR ; null : pas encore fait, et une liste vide ne dit alors rien

  GET /traitements.json?courbe=1   la charge des dernières 24 heures, seule : v, t, et courbe (machine/courbe.py)

Un titre est celui de la PR, sinon le titre déclaré de la tâche, sinon son nom : jamais un mot de la consigne. D'une question, on lit
qu'elle attend et depuis quand, jamais ce qu'elle demande.

Il doit répondre PENDANT une saturation : c'est là qu'on en a besoin. Donc : un service à part, HORS de la tranche des agents
(reglages.SLICE) que le noyau freine avec eux, sans swap ; tout se lit dans /proc et les cgroups, aucune commande n'est lancée
pour répondre ; l'état de la machine se mesure à chaque demande, et une liste des traitements qui traîne laisse place à la
précédente, avec son heure.
Il ne charge pas ce qu'il observe : une mesure seulement quand on la demande (gardée 3 s), GitHub au plus une fois par
minute et seulement si quelqu'un regarde. Sans demande, deux gestes : lire toutes les 20 s qui tient chaque place des
traitements lourds (machine/lourdes.py), pour noter la durée de ceux qui ne la notent pas eux-mêmes (plus courts, ils
peuvent manquer) ; et noter toutes les cinq minutes la charge du moment (machine/courbe.py).
"""

import json
import threading
import time

from atboard.jetons import releve
from atboard.machine import agents, autres, courbe, lourdes, mesure, processus, rattachement, releve_github, termines
from atboard.socle import commun, reglages, serveur, voisins

NOM = reglages.MACHINE_UNITE.removesuffix(".service")
CHEMIN = "/traitements.json"
GARDE = 3  # une mesure sert pendant 3 s
TERMINES = 8


def construire():
    """La liste de ce qui tourne. Elle lit les processus un à un : l'un d'eux, parti en swap, peut la faire attendre."""
    now = time.time()
    procs = processus.processus()
    fils = processus.enfants(procs)
    tiennent, pris = lourdes.taches_lourdes(procs, fils)
    ci_cours, ci_file, ci_finies = autres.passes_ci(releve_github._github["runs"])
    par_pr = autres.relecteurs(procs, fils)
    relisent = set().union(*par_pr.values())
    cours = [*tiennent, *autres.hors_verrou(procs, fils, pris | relisent), *autres.conteneurs(), *autres.relectures(procs, par_pr), *autres.apercu(), *ci_cours]
    attente = lourdes.en_attente(procs, fils, pris) + ci_file
    ouvertes = agents.sessions(procs, fils, ailleurs=relisent)
    taches = agents.par_tache(ouvertes, cours + attente, procs, releve.lire())
    finis = termines.lire_finis()
    termines.juger(cours, termines.habitudes(finis), now)
    recents = [{**{k: x[k] for k in x if k not in ("dossier", "pid")}, **rattachement.appartenance(x["dossier"])} for x in finis[:TERMINES]]
    return {
        "releve": int(now),
        "taches": taches,
        "en_cours": cours,
        "attente": attente,
        "termines": sorted(recents + ci_finies, key=lambda x: -x["fin"])[:TERMINES],
        "github_releve": releve_github._github["releve"],
    }


ATTEND = ("genre", "tache", "titre", "pr", "depuis", "lien")


def a_decider():
    """Du relevé de pr/decider.py, ces champs-là et eux seuls : cette adresse se lit sans session."""
    lu = commun.lire_json(reglages.A_DECIDER)
    elements = [{**{k: e.get(k) for k in ATTEND}, **({"conseil": e["conseil"]} if e.get("conseil") else {})} for e in lu.get("elements") or [] if isinstance(e, dict)]
    return {"a_decider": sorted(elements, key=lambda e: e["depuis"] or 0), "a_decider_releve": lu.get("prs")}


VIDE = {"releve": None, "taches": [], "en_cours": [], "attente": [], "termines": [], "github_releve": None}
_mesure = {"liste": VIDE, "quand": -GARDE, "cours": None, "debut": 0.0}
_mesure_lock = threading.Lock()


def _mesurer(fini):
    try:
        _mesure.update(liste=construire(), quand=time.monotonic())
    except Exception as exc:  # noqa: BLE001  la dernière liste reste servie, avec son heure ; le journal dit pourquoi
        commun.dire(f"mesure : {type(exc).__name__} : {exc}")
    finally:
        _mesure["cours"] = None
        fini.set()


def reponse():
    """L'état de la machine, mesuré à CHAQUE demande (quelques fichiers du noyau, rien qui puisse attendre), et la liste du
    moment, ou la dernière si celle-ci tarde plus de 2 s : `releve` dit son heure. Une liste bloquée ne fige donc jamais
    l'état sur « calme »."""
    releve_github.demander_github()
    with _mesure_lock:
        now, fini = time.monotonic(), _mesure["cours"]
        if fini is None and now - _mesure["quand"] >= GARDE:
            fini = _mesure["cours"] = threading.Event()
            _mesure["debut"] = now
            threading.Thread(target=_mesurer, args=(fini,), daemon=True).start()
    if fini:
        fini.wait(max(0.0, _mesure["debut"] + 2 - now))
    return _json(machine=mesure.machine(), **_mesure["liste"], **a_decider())


def _json(**dit):
    return json.dumps({"v": 1, "t": int(time.time()), **dit}, ensure_ascii=False, separators=(",", ":")).encode()


class Handler(serveur.Reponses):
    server_version = NOM

    def do_GET(self):
        reglages.rafraichir()  # un compte ajouté dans la page depuis le démarrage
        if voisins.relayer(self, "traitements"):
            return None
        chemin, _, demande = self.path.partition("?")
        if chemin != CHEMIN:
            return self.send(404, b'{"erreur":"inconnu"}')
        try:
            corps = _json(courbe=courbe.lire()) if "courbe=1" in demande.split("&") else reponse()
        except Exception as exc:  # noqa: BLE001
            commun.dire(f"réponse : {type(exc).__name__} : {exc}")
            return self.send(503, b'{"erreur":"mesure impossible"}')
        return self.send(200, corps)

    def send(self, status, corps):
        self.emettre(status, {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", "Content-Length": str(len(corps))}, corps)


def main():
    for veille, args in (*((termines.veiller, place) for place in lourdes.toutes()), (courbe.veiller, ())):
        threading.Thread(target=veille, args=args, daemon=True).start()
    commun.dire(f"{NOM} : {reglages.SOCKET_MACHINE}")
    serveur.ServeurUnix(reglages.SOCKET_MACHINE, Handler).serve_forever()
