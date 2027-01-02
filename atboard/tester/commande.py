"""`atboard tester` : l'agent se sert de l'app dans l'onglet que le propriétaire ouvre d'un toucher, et lit tout ce que cela a donné, d'un coup.

La commande attend l'accord elle-même : l'agent la lance en tâche de fond et ne relit rien. Si une machine est jumelée et accordée, elle passe par elle."""

import argparse
import contextlib
import json
import os
import shutil
import time

from atboard.jumelage import gestes, travaux
from atboard.lab import classer, releves, visee
from atboard.navigateur import commande as navigateur
from atboard.navigateur import contre_main as contre_main_machine
from atboard.socle import ajustes, commun, reglages
from atboard.tester import contre_main, essais, machine, resume

FAIT, ECHEC, USAGE, PAS_ACCORDE, ARRETE, MOINS_BIEN, INCOMPARABLES = range(7)
ACCORD, REDIRE = 1800, 5  # s qu'attend la commande ; entre deux rappels de sa demande (essais.DEMANDE la dit partie)
MARGE, PAR_GESTE, ARRIVER = 110, 7000, 75  # s : l'onglet remis à l'écran, l'image, le rendu ; ms d'un geste, sélecteur compris ; s pour qu'une page se charge
SUJETS = ("voir", "detail", "etat", "arreter")
ONGLET = "onglet du propriétaire, gestes simulés"


class PasAccorde(RuntimeError):
    pass


def _dire(message):
    commun.dire(f"{reglages.NOM} : {message}")


def _ouvert():
    if not ajustes.valeur("lab.actif"):
        raise RuntimeError("le Lab est éteint sur ce projet : il s'allume dans la page, « Réglages », « Projets »")
    if not reglages.APP_MAIN:
        raise RuntimeError("Atboard ne sert pas l'app de ce projet : il lui faut `[apercu] main` (docs/reglages.md)")


# ── L'accord ───────────────────────────────────────────────────────────────────────────────────


def _convient(e, vise):
    return bool(e) and e["vise"] == {"vue": vise["vue"], "commit": vise["commit"]}


def _visee(tache, e, sur_main):
    """(la version à tester, ce qu'il faut en savoir). Des changements pas commités n'empêchent pas de se servir d'un accord déjà donné."""
    if sur_main or not tache:
        return visee.de_main(), []
    ici = releves.commit_de(tache["chemin"])
    if e and e["vise"]["commit"] and e["vise"]["commit"] == ici["commit"]:
        return e["vise"], ["des changements ne sont pas commités : l'onglet montre le dernier commit, sans eux"] if ici["modifie"] else []
    return visee.de_la_tache(tache), []


def obtenir(nom, vise, secondes, pas=1.0):
    """Le test en cours sur cette version, après l'avoir attendu s'il le faut. PasAccorde : personne n'a touché « Tester » à temps."""
    debut, quand, annonce, dits = time.time(), 0, False, set()
    try:
        while True:
            e = essais.de(nom)
            if _convient(e, vise) and e["etat"] == essais.ACTIF:
                return e
            if not annonce:
                annonce = True
                ou = f"la fiche de « {nom} », « Détails »" if nom and vise["vue"] != visee.MAIN else "l'accueil"
                _dire(f"j'attends l'accord, {secondes // 60} min au plus. Dis au propriétaire d'ouvrir {reglages.ORIGIN}, {ou}, d'y toucher « Tester », et de laisser l'onglet à l'écran")
            if not _convient(e, vise) and time.time() - quand > REDIRE:
                essais.demander(nom, vise)
                quand = time.time()
            for x in essais.publics()["essais"]:
                if x["tache"] == nom and x["fin"] and x["maj"] > debut and x["id"] not in dits:
                    dits.add(x["id"])
                    _dire(f"un test s'est ouvert, puis a fini : {x['fin']}. J'attends encore")
            if time.time() - debut > secondes:
                raise PasAccorde("le propriétaire n'a pas touché « Tester ». Dis-le-lui, et continue sans : ne relance pas en boucle")
            time.sleep(pas)
    finally:
        essais.oublier(nom)


# ── Avec l'onglet ──────────────────────────────────────────────────────────────────────────────


def _delai(suite):
    attente = sum(g["quoi"] if g["sorte"] == "attendre" and not isinstance(g["quoi"], str) else 30_000 if g["sorte"] == "attendre" else g.get("duree", 0) + PAR_GESTE * (1 + ("vers" in g)) for g in suite)
    return MARGE + attente / 1000


def _bilan(e, rendu, suite, avertissements, chargement=None):
    image = essais.image(e["id"], rendu["n"])
    vu = rendu["vu"]
    fiable = bool(vu and vu["image"] and vu["image"]["fait"] and os.path.exists(image))
    return {"source": ONGLET, "version": reglages.BRANCHE if rendu["cote"] == essais.MAIN else e["version"], "conditions": rendu["conditions"], "avertissements": avertissements,
            "suite": [{**g, "texte": ""} if "texte" in g else g for g in suite], "chargement": rendu["chargement"] or chargement, "mesure": rendu["mesure"], "vu": vu, "image": image if fiable else "", "erreur": rendu["erreur"], "coupe": rendu["coupe"]}  # fmt: skip


def _aller(e, cote, page, voir, image):
    """Charge cette page, de ce côté de l'accord. Sans page, celle où l'onglet se trouve."""
    demande = {"voir": voir, "image": image, **({"page": page} if page else {}), **({"cote": cote} if essais.trouver(e["id"])["cote"] != cote else {})}
    return essais.faire(e["id"], "aller", demande, MARGE + ARRIVER)


def _dans_l_onglet(a, nom, tache, suite):
    _ouvert()
    vise, avertis = _visee(tache, essais.de(nom), a.main and not a.comparer)
    if a.comparer and vise["vue"] == visee.MAIN:
        raise RuntimeError(f"rien à comparer : lance-la depuis le dossier d'une tâche qui a au moins un commit de plus que {reglages.BRANCHE}")
    en_cours = essais.de(nom)
    if a.main and en_cours and en_cours["etat"] == essais.ACTIF:
        vise = en_cours["vise"]  # un accord vaut aussi pour la branche principale
    e = obtenir(nom, vise, a.attendre)
    cote = essais.MAIN if a.main or vise["vue"] == visee.MAIN else essais.VERSION
    if a.comparer:
        return _comparer(a, e, suite, avertis)
    chargement = None
    if a.page or e["cote"] != cote:
        rendu = _aller(e, cote, a.page, not suite, not a.sans_image)
        if not suite or rendu["erreur"]:
            return _bilan(e, rendu, suite, avertis)
        chargement = rendu["chargement"]
    sorte, demande = ("jouer", {"suite": suite}) if suite else ("voir", {})
    return _bilan(e, essais.faire(e["id"], sorte, {**demande, "voir": True, "image": not a.sans_image}, _delai(suite)), suite, avertis, chargement)


def _comparer(a, e, suite, avertis):
    def passer(cote, joues, garder):
        rendu = _aller(e, cote, a.page or "/", garder and not joues, garder and not a.sans_image)
        if joues and not rendu["erreur"]:
            rendu = {**essais.faire(e["id"], "jouer", {"suite": joues, "voir": garder, "image": garder and not a.sans_image}, _delai(joues)), "chargement": rendu["chargement"]}
        if rendu["erreur"]:
            raise RuntimeError(f"un passage a manqué, rien n'est comparé : {rendu['erreur']}")
        b = _bilan(e, rendu, joues or [], avertis)
        if not garder and b["mesure"]:
            b["mesure"]["profil"] = None
        return b

    avant, apres = contre_main.jouer(passer, suite, _dire)
    return {"comparaison": contre_main.comparaison(avant, apres, suite), "avant": avant, "apres": apres, "suite": apres[-1]["suite"]}


# ── Rendre ─────────────────────────────────────────────────────────────────────────────────────


def _court(b):
    """Le même bilan pour `--json` : d'un profil, ce qu'il classe, pas ses arbres."""
    if "comparaison" in b:
        return {**b, "avant": [_court(x) for x in b["avant"]], "apres": [_court(x) for x in b["apres"]]}
    m = b["mesure"]
    if not m or not m.get("profil"):
        return b
    pistes = [{"piste": p["id"], "titre": p["titre"], "unite": p["unite"], "postes": classer.postes(m["profil"], p)[:20]} for p in m["profil"]["pistes"]]
    return {**b, "mesure": {**m, "profil": None, "pistes": pistes, "absents_du_profil": m["profil"]["absents"]}}


def _lignes(b):
    if "comparaison" in b:
        return contre_main.en_clair(b["comparaison"], b["avant"], b["apres"], b["suite"])
    return resume.en_clair(b)


def _rendre(a, nom, b):
    """Montre le bilan, le garde pour le détail, et rend le code."""
    dernier = b["apres"][-1] if "comparaison" in b else b
    if a.image and dernier["image"]:
        shutil.copyfile(dernier["image"], a.image)
        dernier["image"] = a.image
    essais.retenir(nom, b)
    if a.json:
        print(json.dumps(_court(b), ensure_ascii=False))
    else:
        suite = f"Détail : {commun.commande()} tester detail {'|'.join(resume.DETAILS)}" if "comparaison" in b or b["mesure"] else ""
        print("\n".join([*_lignes(b), *([suite] if suite else [])]))
    if "comparaison" in b:
        dit = b["comparaison"]
        return INCOMPARABLES if not dit["comparable"] else MOINS_BIEN if any(x["verdict"] == "moins_bien" for x in dit["lignes"]) else FAIT
    return ECHEC if b["erreur"] or b["coupe"] is not None or b["mesure"] and any(x["etat"] != "fait" for x in b["mesure"]["gestes"]) else FAIT


def _source(nom):
    """La machine par où passer, ou « » : l'onglet. Un test que le propriétaire vient d'ouvrir passe devant : il l'a voulu là."""
    e = essais.de(nom)
    return "" if e and e["etat"] != essais.PREPARE else machine.prete()


def cmd_jouer(a, nom, tache, mots):
    suite = gestes.geste_refait("agir", {"suite": navigateur.suite(mots), "voir": True}, [])["suite"] if mots else []
    if a.page and (not a.page.startswith("/") or a.page.startswith(("//", "/__"))):
        raise navigateur.Usage("--page : un chemin de l'app, « /carte »")
    if ident := _source(nom):
        if a.comparer:
            _dire("par la machine jumelée, profil complet")
            dit, lignes = contre_main_machine.mesurer(nom, suite or [{"sorte": "attendre", "quoi": 1000}], navigateur.scenario(suite), a.page or "/", ident)
            print(json.dumps({"source": "machine", **dit}, ensure_ascii=False) if a.json else "\n".join(["Navigateur d'une machine jumelée, profil complet", *lignes]))
            return FAIT
        return _rendre(a, nom, {"suite": [{**g, "texte": ""} if "texte" in g else g for g in suite], **machine.jouer(ident, nom, suite, a.page, a.main, dire=lambda etape: _dire(f"l'aperçu se prépare ({etape or '…'})"))})
    return _rendre(a, nom, _dans_l_onglet(a, nom, tache, suite))


def cmd_detail(a, nom, _tache, mots):
    if set(mots) - set(resume.DETAILS):
        raise navigateur.Usage(f"detail : {', '.join(resume.DETAILS)}")
    b = essais.dernier(nom)
    if a.json:
        print(json.dumps(_court(b), ensure_ascii=False))
    elif "comparaison" in b and not mots:
        print("\n".join(contre_main.en_clair(b["comparaison"], b["avant"], b["apres"], b["suite"], details=True)))
    else:
        b = b["apres"][-1] if "comparaison" in b else b
        print("\n".join(ligne for quoi in mots or resume.DETAILS for ligne in resume.detail(b, quoi)))
    return FAIT


def cmd_etat(a, nom, _tache, _mots):
    e = next((x for x in reversed(essais.publics()["essais"]) if x["tache"] == nom), None)
    if a.json:
        print(json.dumps({"essai": e, "machine": bool(machine.prete())}, ensure_ascii=False))
    elif not e:
        print("Aucun test : lance-en un, le propriétaire le touchera.")
    else:
        print(f"Fini : {e['fin']}." if e["fin"] else f"{'En cours' if e['etat'] == essais.ACTIF else 'En route'}, version {e['version']}, jusqu'à {time.strftime('%H:%M', time.localtime(e['jusqu']))}.")
    return FAIT


def cmd_arreter(a, nom, _tache, _mots):
    fait = essais.arreter(tache=nom, raison="l'agent a fini")
    print(json.dumps({"arrete": fait}) if a.json else "Arrêté : l'onglet le dit au propriétaire." if fait else "Aucun test en cours.")
    return FAIT


EPILOGUE = """sans geste : regarde. « voir » : l'image, le texte, ce qui se touche, les erreurs.
  detail [""" + "|".join(resume.DETAILS) + """]   tout ce qui est gardé du dernier test
  etat, arreter                                          où en est l'onglet ; lui rendre la main

""" + navigateur.AIDE_GESTES + """

codes : 0 fait, 1 échec ou geste manqué, 2 usage, 3 le propriétaire n'a pas touché « Tester », 4 test arrêté, 5 moins bien que la branche principale, 6 pas comparable"""  # fmt: skip


def analyser():
    p = argparse.ArgumentParser(prog=commun.nommer("atboard tester"), formatter_class=argparse.RawDescriptionHelpFormatter, epilog=EPILOGUE,
                                description="Se sert de l'app dans l'onglet que le propriétaire ouvre en touchant « Tester », et rend tout ce que cela a donné (docs/tester.md). Attend l'accord : à lancer en tâche de fond.")  # fmt: skip
    p.add_argument("--main", action="store_true", help=f"{reglages.BRANCHE}, pas la version de la tâche")
    p.add_argument("--page", default="", help="charge d'abord cette page de l'app, et mesure son chargement ; sans elle, là où l'onglet se trouve")
    p.add_argument("--comparer", action="store_true", help=f"{reglages.BRANCHE} puis ta version, mêmes gestes, même onglet, {contre_main.PASSAGES} passages : l'écart qui dépasse le bruit (codes 0, 5, 6)")
    p.add_argument("--attendre", type=int, default=ACCORD, metavar="S", help=f"secondes laissées au propriétaire pour toucher « Tester » ({ACCORD})")
    p.add_argument("--image", default="", help="où copier l'image")
    p.add_argument("--sans-image", action="store_true")
    p.add_argument("--json", action="store_true")
    p.add_argument("gestes", nargs=argparse.REMAINDER, metavar="geste…")
    return p


def cmd_tester(argv):
    p = analyser()
    a = p.parse_args(argv)
    mots = a.gestes
    sujet = mots[0] if mots and mots[0] in SUJETS else ""
    if not mots and not a.page and not a.comparer:
        p.print_help()
        return USAGE
    if sujet:  # ses options se donnent aussi après lui
        p.parse_args([x for x in mots[1:] if x.startswith("--")], a)
        a.gestes = mots = [x for x in mots[1:] if not x.startswith("--")] if sujet == "detail" else []
    try:
        travaux.brancher()
        tache = visee.tache_ici()
        nom = tache["nom"] if tache else ""
        return {"detail": cmd_detail, "etat": cmd_etat, "arreter": cmd_arreter}.get(sujet, cmd_jouer)(a, nom, tache, mots)
    except (RuntimeError, ValueError) as exc:
        code = USAGE if isinstance(exc, ValueError) else PAS_ACCORDE if isinstance(exc, PasAccorde) else ARRETE if isinstance(exc, essais.Arrete) or getattr(exc, "raison", "") == "arretee" else ECHEC
        dit = f"le test a fini : {exc}" + (". Le propriétaire l'a voulu : ne le redemande pas" if exc.voulu else "") if isinstance(exc, essais.Arrete) else str(exc)
        print(json.dumps({"etat": "echec", "message": dit}, ensure_ascii=False)) if a.json else _dire(dit)
        return code
    except KeyboardInterrupt:
        with contextlib.suppress(OSError):
            essais.oublier(nom)
        return ECHEC
