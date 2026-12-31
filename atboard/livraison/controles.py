"""Ce qui a été vérifié d'une livraison, avant l'accord et après la bascule : une seule liste, chaque contrôle avec son état (pr/controles.py).

Rien ne s'écrit ici. Les contrôles notés viennent du registre (registre.py) ; ceux de ce qui part, de chaque PR qu'elle porte, telle que la
fiche de sa tâche les a gardés, ou telle qu'elle est encore. Ce qu'un agent note de sa propre livraison est déclaré ; ce qu'un module du
projet note, un programme l'a constaté. Rien ne bloque : l'accord reste au propriétaire."""

from atboard.contexte import archives, constats
from atboard.livraison import etats
from atboard.pr import a_la_main, github
from atboard.pr import controles as de_pr

MOTS = {de_pr.REUSSI: "réussi", de_pr.ECHOUE: "échoué", de_pr.DECLARE: "déclaré", de_pr.NON_FAIT: "pas fait", de_pr.A_REFAIRE: "à refaire", de_pr.EN_COURS: "en cours"}
# Ce qui manque à plusieurs PR d'un coup ; « Corrections relues » le dirait une seconde fois.
MANQUES = {de_pr.CI: "sans CI réussie", de_pr.RELECTURE: "sans relecture à jour", de_pr.CORRECTIONS: "aux corrections non vérifiées", de_pr.ESSAI: "sans essai de ta part", "tests": "aux tests en échec ou à refaire"}
CITEES = 6  # PR nommées par ligne


def _declarant(op):
    """Qui note cette livraison sans qu'un programme du projet l'ait constaté ; « » : un module du projet la mène."""
    return "" if (op.get("suite") or {}).get("module") else "l'agent" if etats.tache_de(op) else "qui l'a livrée"


def _notes(op):
    out, qui = [], _declarant(op)
    for i, x in enumerate(op["controles"]):
        livres = {op["composants"][n].get("livre") or op["commit"] for n in x.get("composants") or () if n in op["composants"]}
        if livres and op["commit"] not in livres:
            etat, dit, reserve = de_pr.A_REFAIRE, "fait sur le commit préparé, un autre est parti", f"« {x['nom']} » à refaire"
        elif not x["ok"]:
            etat, dit, reserve = de_pr.ECHOUE, x.get("detail") or "en échec", f"« {x['nom']} » en échec"
        else:
            etat, dit, reserve = de_pr.DECLARE if qui else de_pr.REUSSI, x.get("detail") or (f"{qui} le dit réussi" if qui else "constaté par le projet"), ""
        out.append(de_pr.controle(f"note-{i}", etat, dit, reserve, x["nom"]))
    return out


def _liste(numeros):
    return ", ".join(f"#{n}" for n in numeros[:CITEES]) + (f" et {len(numeros) - CITEES} de plus" if len(numeros) > CITEES else "")


def _nom(cle, noms):
    """Des tests passés chez GitHub pour l'une, ailleurs pour l'autre, ne portent pas le nom d'un seul des deux."""
    return next(iter(noms)) if len(noms) == 1 else "CI, ou tests hors de GitHub" if cle == de_pr.CI else de_pr.NOMS.get(cle, cle)


def _des_prs(numeros, prs):
    """Une ligne par contrôle, toutes PR ensemble : son pire état, et lesquelles n'y sont pas."""
    connues = {pr["number"]: pr for pr in prs or [] if pr["number"] in numeros}
    siens = {n: archives.controles(pr) for n, pr in connues.items()}
    if any(not c and "statusCheckRollup" not in connues[n] for n, c in siens.items()):
        connues = {pr["number"]: pr for pr in github.avec_leur_ci(connues.values())}
    listes = {n: siens[n] or constats.controles(pr) for n, pr in connues.items()}
    cles, out = dict.fromkeys([*de_pr.NOMS, "tests", *(c["cle"] for liste in listes.values() for c in liste if c["cle"].startswith(a_la_main.CLE))]), []
    for cle in cles:
        vus = {n: c for n, liste in listes.items() for c in liste if c["cle"] == cle}
        if not vus:
            continue
        if len(numeros) == 1:
            out += vus.values()
            continue
        par_etat = {etat: [n for n, c in vus.items() if c["etat"] == etat] for etat in de_pr.PIRES}
        manquent = [n for n, c in vus.items() if c.get("reserve")]
        dit = " ; ".join(f"{MOTS[etat]} : {_liste(ns) if etat != de_pr.REUSSI else de_pr.nombre(len(ns), 'PR').removesuffix('s')}" for etat, ns in par_etat.items() if ns)
        out.append(de_pr.controle(cle, next(etat for etat, ns in par_etat.items() if ns), dit, f"{len(manquent)} PR sur {len(numeros)} {MANQUES[cle]}" if manquent and cle in MANQUES else "",
                                  _nom(cle, {c["nom"] for c in vus.values()})))  # fmt: skip
    a_faire = [c for c in out if c["cle"].startswith(a_la_main.CLE) and c["etat"] != de_pr.REUSSI]
    if a_faire and not any(c.get("reserve") for c in a_faire):  # comme pour une seule PR : leur nombre, une fois
        a_faire[0]["reserve"] = f"{de_pr.nombre(len(a_faire), 'contrôle')} à la main"
    return out


def _accord(op, etat):
    donne = op.get("accord")
    if donne and donne.get("temoin") == etats.PAGE:
        return de_pr.controle("accord", de_pr.REUSSI, "donné dans la page", nom="Ton accord")
    if donne:
        return de_pr.controle("accord", de_pr.DECLARE, f"noté par {_declarant(op) or 'le module du projet'} : {donne['par']}", nom="Ton accord")
    attendu = etat in (etats.PREPARATION, etats.ACCORD)
    return de_pr.controle("accord", de_pr.NON_FAIT, "elle l'attend" if etat == etats.ACCORD else "pas encore demandé" if attendu else "aucun accord noté", "" if attendu else "aucun accord noté", "Ton accord")


def _production(op, etat):
    """Ce qu'on sait de la bascule ; rien tant qu'elle n'a pas commencé."""
    nom, dits = "En production", [c.get("message") for c in op["composants"].values() if c["etat"] in (etats.ECHOUEE, etats.RETOUR) and c.get("message")]
    if etat == etats.EN_COURS:
        return [de_pr.controle("production", de_pr.EN_COURS, "le retour est en route" if etats.est_un_retour(op) else "la bascule est en route", nom=nom)]
    if etat in (etats.ECHOUEE, etats.RETOUR, etats.PARTIELLE):
        quoi = "le retour a échoué" if etats.est_un_retour(op) else {etats.ECHOUEE: "la bascule a échoué", etats.RETOUR: "revenue en arrière", etats.PARTIELLE: "une partie des composants seulement"}[etat]
        return [de_pr.controle("production", de_pr.ECHOUE, quoi + (f" : {dits[0]}" if dits else ""), nom=nom)]
    if etat != etats.REUSSIE:
        return []
    constatee = any(f["etat"] == etats.REUSSIE and f.get("temoin") == etats.PRODUCTION for f in op["faits"])
    qui = _declarant(op)
    if constatee or not qui:
        return [de_pr.controle("production", de_pr.REUSSI, "le projet dit que ce commit tourne" if constatee else "le module du projet l'a constaté", nom=nom)]
    return [de_pr.controle("production", de_pr.DECLARE, f"{qui} dit que ce commit tourne", "production seulement déclarée", nom)]


def de(op, prs, etat=None, depassee=None):
    """[{cle, nom, etat, dit, reserve?}] de cette livraison. `prs` : celles que la page connaît ; `etat` : le sien tel qu'il se montre
    (operations.etat_vu) ; `depassee` : pourquoi elle ne vaut plus."""
    if etats.est_un_retour(op):  # il ne porte aucune PR : ce qu'il remet a déjà tourné
        return [*_notes(op), _accord(op, etat or etats.etat_de(op)), *_production(op, etat or etats.etat_de(op))]
    etat, numeros, sans_pr = etat or etats.etat_de(op), [x["numero"] for x in op["part"] if x["numero"]], sum(not x["numero"] for x in op["part"])
    out = [de_pr.controle("preparation", de_pr.A_REFAIRE, f"{depassee} depuis", "préparation à refaire", "Préparation")] if depassee else []
    out += _notes(op) or ([de_pr.controle("notes", de_pr.NON_FAIT, "aucun n'est noté", "aucun contrôle noté", "Contrôles de la livraison")])
    out += _des_prs(numeros, prs)
    if sans_pr or not op["part"]:
        out.append(de_pr.controle("sans_pr", de_pr.NON_FAIT, "des commits partent sans PR : ni relecture, ni essai suivis" if sans_pr else "on ne sait pas quelles PR elle porte",
                                  "des commits sans PR" if sans_pr else "contenu inconnu", "Le reste"))  # fmt: skip
    return [*out, _accord(op, etat), *_production(op, etat)]
