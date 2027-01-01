"""`atboard lab` : la même chose que la fenêtre de la page, pour un agent ou un terminal. Sorties courtes, `--json` partout.

`atboard lab session` : lab/commande_session.py. `atboard lab profil` : lab/commande_profil.py.

Codes de sortie : 0 fait (comparer : rien de moins bien) ; 1 échec ; 2 mauvais usage ; 3 il faut le propriétaire, pour ouvrir l'app ;
4 un autre programme se mesure (les pages, elles, font la queue) ; 5 comparer : au moins une mesure est moins bien ; 6 ces deux relevés ne se comparent pas."""

import argparse
import json
import sys

from atboard.lab import cibles, commande_profil, commande_session, comparer, demande, menage, metriques, missions, profils, programme, releves, sessions, visee
from atboard.lab.metriques import PAGE
from atboard.socle import ajustes, commun, reglages

FAIT, ECHEC, OCCUPE, MOINS_BIEN, INCOMPARABLES = 0, 1, 4, 5, 6  # 3 : lab/demande.py
VERDICTS = {comparer.MIEUX: "mieux", comparer.MOINS_BIEN: "moins bien", comparer.PAREIL: "pas de différence nette", comparer.SANS_AVIS: "sans avis"}
ETEINT = "le Lab est éteint : `[lab] actif = true` dans les réglages de l'installation, ou « Réglages », « Projets » dans la page (docs/lab.md)"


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


def cmd_mesurer(a):
    cible, scenario = cibles.choisir(a.cible, a.scenario)
    protocole = cibles.protocole(scenario, a.duree, a.passages)

    def suivre(etat):
        if not a.json and etat["etape"] == "passage" and etat["etat"] == "en_cours":
            commun.dire(f"passage {etat['passage']} sur {protocole['passages']}")

    if cible.genre == PAGE:
        releve = demande.mesurer(a, cible, scenario, protocole)
        if releve is None:
            return demande.PROPRIETAIRE
    elif a.main:
        raise RuntimeError("--main ne vaut que pour une page : un programme se mesure tel qu'il tourne, une commande dans le dossier d'où tu appelles")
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
    """N'importe quel résultat par son numéro : un relevé, un profil ou une session."""
    vus = [(x, module) for idents, module in ((releves.identifiants(), None), (profils.identifiants(), commande_profil), (sessions.identifiants(), commande_session)) for x in idents]
    vus = sorted(vus, key=lambda x: x[0])[-1:] if a.resultat == releves.DERNIER else [x for x in vus if a.resultat and x[0].startswith(a.resultat)]
    if len(vus) != 1:
        raise RuntimeError("rien de mesuré pour l'instant" if a.resultat == releves.DERNIER else f"{'plusieurs résultats commencent ainsi' if vus else 'aucun relevé, profil ni session de ce numéro'} : {a.resultat[:40]!r}")
    [(ident, module)] = vus
    if module:
        b = module.analyser().parse_args(["voir", ident, *(["--json"] if a.json else [])])
        return b.faire(b)
    releve = releves.trouver(ident)
    _sortir(a, {"releve": releve, "synthese": comparer.synthese(releve)}, _montrer(releve))
    return FAIT


def cmd_place(a):
    effaces = menage.vider(a.effacer == "tout", [x for d in missions.actives() for x in d.get("sessions") or ()]) if a.effacer else None
    vue = menage.place()
    dits = [] if effaces is None else [f"Effacés : {effaces}."]
    _sortir(a, {"place": vue, "effaces": effaces}, [*dits, f"Le Lab garde {vue['sessions']} sessions, {vue['profils']} profils et {vue['releves']} relevés, références à part : {vue['dit']}."])


def cmd_reference(a):
    releve = releves.trouver(a.releve)
    releves.poser_reference(releve, retirer=a.retirer)
    _sortir(a, {"reference": None if a.retirer else releve["id"], "pour": releves.cle(releve)}, [f"{'Plus de référence' if a.retirer else 'Référence'} : {releves.en_clair(releve)}"])


def cmd_arreter(a):
    tache = visee.tache_ici()  # un agent n'arrête que ce que sa tâche a demandé ; le reste s'arrête dans la page
    faits = [missions.arreter(tache=tache["nom"] if tache else ""), programme.arreter()]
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
    s.add_argument("--main", action="store_true", help=f"une page, depuis une tâche : mesure {reglages.BRANCHE} au lieu du commit de la tâche")
    s = geste("suite", demande.cmd_suite, "une page : quelques scénarios courts d'affilée, sur le commit de la tâche d'où tu appelles ; trois minutes environ")
    s.add_argument("cible", nargs="?", default=cibles.APP)
    s.add_argument("--main", action="store_true", help=f"sur {reglages.BRANCHE}, pas sur la tâche")
    s.add_argument("--comparer", action="store_true", help=f"sur {reglages.BRANCHE} puis sur la tâche, même appareil, et le verdict (codes 0, 5, 6)")
    s.add_argument("--refaire", action="store_true", help="ne reprend rien de ce qui est déjà mesuré")
    s.add_argument("--etiquette", default="")
    s.add_argument("--attendre", type=int, default=0, help="combien de secondes attendre le bilan ; sans lui, la commande rend la main aussitôt (code 3)")
    s = geste("comparer", cmd_comparer, "deux relevés : un identifiant, « dernier » ou « reference »")
    s.add_argument("avant")
    s.add_argument("apres")
    geste("liste", cmd_liste, "les relevés gardés, le plus récent en tête").add_argument("--cible", default="")
    geste("voir", cmd_voir, "un relevé, un profil ou une session : son numéro (ou son début), ou « dernier »").add_argument("resultat", nargs="?", default=releves.DERNIER)
    geste("place", cmd_place, "ce que le Lab garde, et la place que ça prend").add_argument("--effacer", choices=("vieux", "tout"), help=f"vieux : ce qui a plus de {menage.VIEUX} jours ; les références restent toujours")
    s = geste("reference", cmd_reference, "celui auquel comparer les suivants : même cible, même scénario, même appareil")
    s.add_argument("releve")
    s.add_argument("--retirer", action="store_true")
    sous.add_parser("profil", help="où part le temps : le classement des plus gros postes, et ce qui a grossi", add_help=False)  # lab/commande_profil.py
    sous.add_parser("session", help="le propriétaire se sert de l'app pendant que le Lab enregistre : ce que chaque geste a coûté", add_help=False)  # lab/commande_session.py
    geste("arreter", cmd_arreter, "coupe la mesure en cours")
    return p


def cmd_lab(argv):
    a_part = {"profil": commande_profil, "session": commande_session}.get(argv[0] if argv else "")
    p = (a_part or sys.modules[__name__]).analyser()
    a = p.parse_args(argv[1:] if a_part else argv)
    if not a.geste:
        p.print_help()
        return 0 if ajustes.valeur("lab.actif") else ECHEC
    try:
        if not ajustes.valeur("lab.actif"):
            raise RuntimeError(ETEINT)
        return a.faire(a) or FAIT
    except (programme.Occupee, RuntimeError) as exc:
        print(json.dumps({"etat": "echec", "message": str(exc)}, ensure_ascii=False)) if a.json else commun.dire(f"{reglages.NOM} : {exc}")
        return OCCUPE if isinstance(exc, programme.Occupee) else ECHEC
    except BrokenPipeError:
        sys.stderr.close()
        return FAIT
