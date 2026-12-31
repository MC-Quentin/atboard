"""L'aperçu d'une PR se prépare de lui-même, avant qu'on ne le demande (`[apercu] seul`, réglable dans la page).

À chaque tour du suivi (pr/suivi.py), un au plus, et seulement si tout y est :

- le projet sait servir un commit, et son module déclare qu'aucun service payant ou limité n'y passe (`gratuit`, socle/modules.py) ;
- la machine est calme, aux seuils de `[charge]` (machine/mesure.py), sans traitement lourd ni préparation en route ;
- l'agent d'ici a fini : la PR est à essayer ou à fusionner, au relevé que le suivi vient de faire (pr/decider.py). Celle d'un fork n'y a pas de
  tâche : son code ne se lance jamais sans qu'on le demande ;
- elle change ce qui se voit, et le propriétaire ne l'a pas ouverte. Git muet : on ne sait pas, rien ne part ;
- cette version n'a jamais été préparée ainsi. Un échec, une fermeture ou une place cédée ne la font pas revenir.

Il n'éteint rien pour se faire une place, et cède la sienne à toute demande (apercu/ouverts.py). Celui d'une version dépassée ou d'une PR finie,
que personne n'a regardé, s'éteint."""

import subprocess
import time

from atboard.apercu import bornes, commande, etat, ouverts
from atboard.machine import lourdes, mesure
from atboard.pr import decider, github, rendu
from atboard.socle import ajustes, commun, modules, reglages

NOTES = f"{reglages.STATE}/{reglages.A_PART}/apercus-seuls.json"  # {commit: {t, pr}} : ceux qui sont déjà partis seuls
GARDEES = 300
RELEVE = 900  # s : plus vieux, le relevé des PR ne dit plus si l'agent a fini
EN_COURS = ("preparation", "pret")


def notes():
    return commun.lire_json(NOTES)


def _noter(sha, pr):
    with commun.verrou(reglages.STATE):
        dites = {**notes(), sha: {"t": int(time.time()), "pr": pr}}
        commun.ecrire_json(NOTES, dict(sorted(dites.items(), key=lambda kv: kv[1]["t"])[-GARDEES:]))


def _oublier(sha):
    with commun.verrou(reglages.STATE):
        commun.ecrire_json(NOTES, {k: v for k, v in notes().items() if k != sha})


def jamais():
    """Pourquoi, dans ce projet, aucun ne part seul ; None : rien ne s'y oppose."""
    if "apercu" not in modules.capacites():
        return commande.SANS
    if not modules.gratuite("apercu"):
        return "le module d'aperçu ne déclare pas qu'il ne passe par aucun service payant ou limité (docs/modules.md, `gratuit`)"
    return None if ajustes.valeur("apercu.seul") else "réglé pour attendre qu'on le demande"


def pas_maintenant(vus):
    """Pourquoi aucun ne part à cet instant ; None : la voie est libre."""
    if mesure.machine()["etat"] != "calme":
        return "la machine n'est pas calme"
    if any(lourdes.verrou_pris(verrou) for verrou, _ in lourdes.places()):
        return "un traitement lourd est en route"
    return "un aperçu se prépare déjà" if any(x.get("etat") == "preparation" for x in vus) else None


def ouverts_ici():
    """Les aperçus, dans l'un ou l'autre protocole. `seul` : parti seul, et regardé par personne depuis."""
    if modules.plusieurs_apercus():
        return ouverts.constater()["apercus"]
    x, dites = etat.constater(), notes()
    if not x.get("sha") or x.get("etat") not in EN_COURS:
        return []
    return [{**x, "pr": dites[x["sha"]]["pr"], "seul": x["sha"] not in rendu.ouverts()} if x["sha"] in dites else x]


def attendues():
    """Les numéros des PR dont l'agent a fini et dont l'aperçu est conseillé, la plus ancienne attente d'abord."""
    releve = decider.lire()
    if time.time() - (releve.get("prs") or 0) > RELEVE:
        return []
    return [e["pr"] for e in releve.get("elements") or [] if e.get("conseil") and e.get("pr") and e.get("tache")]


def se_voit(pr, sha):
    """Sûrement : au conseil, un git muet vaut oui ; ici, non."""
    vu = rendu.examiner(pr, sha)
    return bool(vu["site"]) and not vu["invisible"] and rendu.site_change(sha) != rendu.INCONNU


def perimes(vus, prs):
    """Ceux qui sont partis seuls pour une version que sa PR a dépassée, ou pour une PR finie. Une PR que GitHub n'a pas rendue ne dit rien."""
    return [x for x in vus if x.get("seul") and x.get("pr") in prs and (prs[x["pr"]]["state"] != "OPEN" or prs[x["pr"]]["headRefOid"] != x["sha"])]


def _eteindre(x):
    if modules.plusieurs_apercus():
        return ouverts.fermer(x["sha"], seul=True)
    return not commande.cmd_apercu(["stop"])


def _choisir(prs):
    """La première version à préparer, ou None."""
    faites = notes()
    for n in attendues():
        pr = prs.get(n)
        if not pr or pr["state"] != "OPEN" or pr.get("isCrossRepository") or pr["headRefOid"] in faites:
            continue
        try:
            voulu = commande.trouver(str(n))
            if voulu["sha"] not in faites and se_voit(pr, voulu["sha"]):
                return voulu
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:  # elle attendra un tour, pas les autres
            commun.dire(f"aperçu de la PR #{n} : {type(exc).__name__}")
    return None


def tour(vraiment):
    """Les lignes à dire de ce tour ; à blanc, rien ne part ni ne s'éteint."""
    vus, dit = ouverts_ici() if "apercu" in modules.capacites() else [], []
    seuls, raison = [x for x in vus if x.get("seul")], jamais()
    if not seuls and (raison or not attendues()):
        return [f"Rien à préparer : {raison}."] if raison and not vraiment else []
    prs = {pr["number"]: pr for pr in github.prs().values()}
    for x in perimes(vus, prs):  # d'abord : sa place peut servir à la version qui la remplace
        if not vraiment or _eteindre(x):
            vus = [v for v in vus if v is not x]
            dit.append(f"Aperçu de la PR #{x['pr']} {'éteint' if vraiment else 'à éteindre (à blanc)'} : {x['sha'][:8]} n'est plus à essayer, et personne ne l'a ouvert.")
    voulu = None if raison or pas_maintenant(vus) else _choisir(prs)
    ancienne = commande.ancienne()
    if not voulu or ancienne and vus or not ancienne and len(vus) >= ouverts.maximum():  # il n'éteint rien pour se faire une place
        return dit
    ici = f"Aperçu de la PR #{voulu['pr']} ({voulu['sha'][:8]})"
    if not vraiment:
        return [*dit, f"{ici} à préparer (à blanc ; --oui pour le faire)."]
    _noter(voulu["sha"], voulu["pr"])  # avant : interrompu en route, il ne repart pas à chaque tour
    try:
        x = commande.ouvrir(voulu, ancienne, bornes.OUTIL, **({} if ancienne else {"seul": True}))
    except bornes.Refus as exc:  # le module du projet n'en veut pas maintenant : il se préparera à la demande
        return [*dit, f"{ici} : {exc}"]
    except ouverts.PasDePlace:  # prise à l'instant
        _oublier(voulu["sha"])
        return dit
    return [*dit, f"{ici} en préparation, d'avance." if x["etat"] != "echec" else f"{ici} : {x.get('message') or 'échec'}"]


def cmd_apercu_seul(argv):
    for ligne in tour("--oui" in argv):
        print(ligne)
    return 0
