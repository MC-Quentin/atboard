"""`atboard lab` : la même chose que la fenêtre de la page, pour un agent ou un terminal. Sorties courtes, `--json` partout.

Codes de sortie : 0 fait (comparer : rien de moins bien) ; 1 échec ; 2 mauvais usage ; 3 il faut le propriétaire, pour ouvrir l'app ;
4 une autre mesure est en cours ; 5 comparer : au moins une mesure est moins bien ; 6 ces deux relevés ne se comparent pas."""

import argparse
import json
import sys
import time

from atboard.lab import cibles, comparer, metriques, missions, programme, releves
from atboard.lab.metriques import PAGE
from atboard.socle import commun, reglages

FAIT, ECHEC, PROPRIETAIRE, OCCUPE, MOINS_BIEN, INCOMPARABLES = 0, 1, 3, 4, 5, 6
VERDICTS = {comparer.MIEUX: "mieux", comparer.MOINS_BIEN: "moins bien", comparer.PAREIL: "pas de différence nette", comparer.SANS_AVIS: "sans avis"}
ETEINT = "le Lab est éteint : `[lab] actif = true` dans les réglages de l'installation (docs/lab.md)"


def _sortir(a, donnees, lignes):
    print(json.dumps(donnees, ensure_ascii=False) if a.json else "\n".join(lignes))


def _valeur(ligne, m, x):
    return metriques.dire(x, ligne["unite"], m.decimales)


def _mesures(releve):
    """Une ligne par mesure : sa médiane, son étendue."""
    for nom, ligne in releve["mesures"].items():
        m = metriques.du_releve(nom, ligne)
        etendue = f"   ({_valeur(ligne, m, ligne['min'])} à {_valeur(ligne, m, ligne['max'])})" if ligne["min"] != ligne["max"] else ""
        yield f"  {ligne['titre']:<44}{_valeur(ligne, m, ligne['valeur']):>14}{etendue}"


def _montrer(releve):
    dit = comparer.synthese(releve)
    lignes = [releves.en_clair(releve), *_mesures(releve)]
    for titre, vus in (("À surveiller", dit["surveiller"]), ("Ce qui va", dit["va"])):
        lignes += [f"{titre} :", *(f"  {x['texte']}" for x in vus)] if vus else []
    lignes += dit["pese"]
    if releve["absents"]:
        lignes += ["Absent :", *(f"  {(m.titre if (m := metriques.de(nom)) else nom)} : {raison}" for nom, raison in releve["absents"].items())]
    lignes += [f"Attention : {x}." for x in releve["avertissements"]]
    if releve["cout"]:
        lignes.append(f"Mesurer a coûté {metriques.dire(releve['cout']['valeur'], '', 2)} {releve['cout']['unite']}.")
    return [*lignes, f"Relevé {releve['id']}"]


def cmd_cibles(a):
    vues = cibles.toutes()
    dits = [{"nom": c.nom, "genre": c.genre, "titre": c.titre, "scenarios": list(cibles.scenarios(c.genre))} for c in vues.values()]
    _sortir(a, {"cibles": dits}, [f"{c['nom']:<16}{c['genre']:<11}{c['titre']:<24}{', '.join(c['scenarios'])}" for c in dits] or ["Aucune cible : déclare-les dans les réglages, `[lab.cibles.<nom>]` (docs/lab.md)."])


def _attendre(mission, secondes):
    """La demande une fois finie, ou telle qu'elle est au bout de ce temps."""
    fin = time.monotonic() + secondes
    while mission.get("etat") in (missions.ATTEND, missions.EN_COURS) and time.monotonic() < fin:
        time.sleep(1)
        vue = missions.constater()
        if vue.get("id") != mission["id"]:
            raise RuntimeError("cette demande a été remplacée par une autre")
        mission = vue
    return mission


def _page(a, cible, scenario, protocole):
    """La mesure d'une page : le propriétaire l'ouvre, son navigateur mesure."""
    mission = _attendre(missions.demander(cible, scenario, protocole, a.etiquette), a.attendre)
    if mission["etat"] == missions.FINIE:
        return releves.trouver(mission["releve"])
    if mission["etat"] not in (missions.ATTEND, missions.EN_COURS):
        raise RuntimeError(f"mesure {mission['etat']} : {mission['erreur']}")
    quoi = "en cours sur son appareil" if mission["etat"] == missions.EN_COURS else "attend son appareil"
    message = (f"Mesure demandée ({quoi}). Dis au propriétaire : « Ouvre {missions.adresse(cible)} sur l'appareil à mesurer, puis touche « Commencer ». {scenario.consigne} »"
               if mission["etat"] == missions.ATTEND else f"Mesure {quoi}.")  # fmt: skip
    _sortir(a, {"etat": mission["etat"], "ouvrir": missions.adresse(cible), "message": message, "mission": missions.publique(mission)},
            [message, f"Relance la même commande avec `--attendre 600` pour attendre le relevé, ou `{reglages.NOM} lab liste` plus tard."])  # fmt: skip
    return None


def cmd_mesurer(a):
    cible, scenario = cibles.choisir(a.cible, a.scenario)
    protocole = cibles.protocole(scenario, a.duree, a.passages)

    def suivre(etat):
        if not a.json and etat["etape"] == "passage" and etat["etat"] == "en_cours":
            commun.dire(f"passage {etat['passage']} sur {protocole['passages']}")

    if cible.genre == PAGE:
        releve = _page(a, cible, scenario, protocole)
        if releve is None:
            return PROPRIETAIRE
    else:
        try:
            with commun.sortie_reservee():  # ce qu'un module du projet écrirait ne se mêle pas à la réponse
                releve = programme.mesurer(cible, scenario, protocole, a.etiquette, suivre)
        except programme.Arretee as exc:
            raise RuntimeError(str(exc)) from None
    _sortir(a, {"releve": releve, "synthese": comparer.synthese(releve)}, _montrer(releve))
    return FAIT


def cmd_comparer(a):
    if a.avant == releves.REFERENCE:
        apres = releves.trouver(a.apres)
        avant = releves.trouver(a.avant, contre=apres)
    else:
        avant = releves.trouver(a.avant)
        apres = releves.trouver(a.apres, contre=avant)
    dit = comparer.comparer(avant, apres)
    lignes = [f"avant : {releves.en_clair(avant)}", f"après : {releves.en_clair(apres)}"]
    if not dit["comparable"]:
        _sortir(a, dit, [*lignes, f"Ces deux relevés ne se comparent pas : {', '.join(dit['obstacles'])}."])
        return INCOMPARABLES
    for x in dit["lignes"]:
        m = metriques.du_releve(x["mesure"], x)
        pourcent = f" ({x['pourcent']:+.0f} %)" if x["pourcent"] else ""
        pourquoi = f" : {x['raison']}" if x["verdict"] == comparer.SANS_AVIS else ""
        lignes.append(f"  {x['titre']:<44}{_valeur(x, m, x['avant']):>12} → {_valeur(x, m, x['apres']):<12}{VERDICTS[x['verdict']]}{pourcent if x['verdict'] in (comparer.MIEUX, comparer.MOINS_BIEN) else ''}{pourquoi}")
    lignes += [f"  {x['titre']} : absent {'après' if x['manque'] == 'apres' else 'avant'}" for x in dit["absents"]]
    lignes += [f"À garder en tête : {x}." for x in dit["reserves"]]
    _sortir(a, dit, lignes)
    return MOINS_BIEN if any(x["verdict"] == comparer.MOINS_BIEN for x in dit["lignes"]) else FAIT


def cmd_liste(a):
    vus, gardees = releves.liste(a.cible, 200), set(releves.references().values())
    _sortir(a, {"releves": [{**{k: r[k] for k in ("id", "t", "cible", "scenario", "etiquette", "version")}, "reference": r["id"] in gardees} for r in vus]},
            [f"{r['id']}  {releves.en_clair(r)}{'  (référence)' if r['id'] in gardees else ''}" for r in vus] or ["Aucun relevé."])  # fmt: skip


def cmd_voir(a):
    releve = releves.trouver(a.releve)
    _sortir(a, {"releve": releve, "synthese": comparer.synthese(releve)}, _montrer(releve))


def cmd_reference(a):
    releve = releves.trouver(a.releve)
    releves.poser_reference(releve, retirer=a.retirer)
    _sortir(a, {"reference": None if a.retirer else releve["id"], "pour": releves.cle(releve)}, [f"{'Plus de référence' if a.retirer else 'Référence'} : {releves.en_clair(releve)}"])


def cmd_arreter(a):
    faits = [missions.arreter(), programme.arreter()]
    _sortir(a, {"arretee": any(faits)}, ["Mesure arrêtée." if any(faits) else "Aucune mesure en cours."])


def analyser():
    p = argparse.ArgumentParser(prog=commun.nommer("atboard lab"), description="Mesurer ce que consomme le logiciel du projet (docs/lab.md).")
    sous = p.add_subparsers(dest="geste", metavar="<geste>")

    def geste(nom, fonction, aide):
        s = sous.add_parser(nom, help=aide, description=aide)
        s.add_argument("--json", action="store_true")
        s.set_defaults(faire=fonction)
        return s

    geste("cibles", cmd_cibles, "ce qui se mesure, et avec quels scénarios")
    s = geste("mesurer", cmd_mesurer, "mesure une cible ; celle d'une page attend que le propriétaire ouvre l'app (code 3)")
    s.add_argument("cible")
    s.add_argument("--scenario", default="", help="sans lui, le premier qui vaut pour la cible")
    s.add_argument("--duree", type=int, default=0, help=f"secondes par passage, de {cibles.DUREE_MIN} à {cibles.DUREE_MAX}")
    s.add_argument("--passages", type=int, default=0, help=f"au plus {cibles.PASSAGES_MAX}")
    s.add_argument("--etiquette", default="", help="ce que tu veux retrouver : « avant », « sans le cache »")
    s.add_argument("--attendre", type=int, default=0, help="une page : combien de secondes attendre le relevé")
    s = geste("comparer", cmd_comparer, "deux relevés : un identifiant, « dernier » ou « reference »")
    s.add_argument("avant")
    s.add_argument("apres")
    geste("liste", cmd_liste, "les relevés gardés, le plus récent en tête").add_argument("--cible", default="")
    geste("voir", cmd_voir, "un relevé").add_argument("releve")
    s = geste("reference", cmd_reference, "celui auquel comparer les suivants : même cible, même scénario, même appareil")
    s.add_argument("releve")
    s.add_argument("--retirer", action="store_true")
    geste("arreter", cmd_arreter, "coupe la mesure en cours")
    return p


def cmd_lab(argv):
    p = analyser()
    a = p.parse_args(argv)
    if not a.geste:
        p.print_help()
        return 0 if reglages.LAB else ECHEC
    try:
        if not reglages.LAB:
            raise RuntimeError(ETEINT)
        return a.faire(a) or FAIT
    except (programme.Occupee, RuntimeError) as exc:
        print(json.dumps({"etat": "echec", "message": str(exc)}, ensure_ascii=False)) if a.json else commun.dire(f"{reglages.NOM} : {exc}")
        return OCCUPE if isinstance(exc, programme.Occupee) else ECHEC
    except BrokenPipeError:
        sys.stderr.close()
        return FAIT
