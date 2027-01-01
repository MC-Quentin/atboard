"""La mesure d'une page, demandée au terminal ou par un agent : la version visée, son rang, ce qu'il faut dire au propriétaire, le bilan.

`atboard lab suite` se relance telle quelle : ce qui attend garde sa place, ce qui est déjà mesuré se reprend."""

import json
import time

from atboard.lab import accord, cibles, missions, profils, releves, sessions, suite, visee
from atboard.socle import commun, reglages

FAIT, PROPRIETAIRE, MOINS_BIEN, INCOMPARABLES = 0, 3, 5, 6
PAS = 2  # s entre deux regards sur la file


def _visee(a, sans_tache=None):
    """La version visée. Dans une tâche, la sienne ; `--main`, main ; ailleurs, `sans_tache`."""
    tache = visee.tache_ici()
    if a.main:
        return visee.de_main(tache)
    return visee.de_la_tache(tache) if tache else sans_tache


def _preparer(a, d):
    """L'aperçu de cette demande, si son tour approche. Sans place libre, il se prépare quand le propriétaire l'ouvre."""
    if not d["vise"] or d["vise"]["vue"] == visee.MAIN or not visee.proche(missions.rang(d["id"])) or visee.apercu(d["vise"]["commit"])["etat"] in ("pret", "preparation"):
        return
    try:
        x = visee.preparer(d["vise"]["commit"], refaire=True)
    except RuntimeError as exc:
        _dire(a, f"aperçu pas encore préparé : {exc}")
        return
    if x["etat"] == "echec":
        missions.arreter(d["id"])
        raise RuntimeError(f"l'aperçu n'a pas pu se préparer : {x.get('message') or 'sans raison'}")


def _suivre(a, demandes, cible, fin):
    """Attend jusqu'à `fin` que l'une de ces demandes finisse. Les rend telles qu'elles sont alors."""
    rangs, avance = {}, None
    while True:
        file = missions.toutes()
        vues = [missions.trouver(d["id"], file) for d in demandes]
        if not all(vues):
            raise RuntimeError("cette demande n'existe plus")
        if any(d["etat"] not in missions.ACTIFS for d in vues):
            return vues
        if (neufs := {d["id"]: missions.rang(d["id"]) for d in vues}) != rangs:
            for d in vues:
                if neufs[d["id"]] != rangs.get(d["id"]):
                    _preparer(a, d)
            if a.attendre:  # elle garde la main : ce qu'il faut dire au propriétaire se dit maintenant
                _dire(a, _message(vues, cible))
            rangs = neufs
        for d in vues:
            if a.attendre and d.get("session") and d["etat"] == missions.EN_COURS and (ici := (d["session"]["etape"], bool(d["sessions"]))) != avance:
                avance = ici
                _dire(a, _avancement(d))
        if time.monotonic() >= fin:
            return vues
        time.sleep(min(PAS, max(0.05, fin - time.monotonic())))


def _dire(a, texte):
    if not a.json:
        commun.dire(texte)


def _minutes(secondes):
    return f"{max(1, round(secondes / 60))} min environ"


def _premiere(demandes):
    return next((x for x in demandes if x["etat"] == missions.EN_COURS), demandes[0])


def _avancement(d):
    s, n = d["session"], len(d["session"]["consignes"])
    ou = f"étape {s['etape'] + 1} sur {n} : {s['consignes'][s['etape']]}" if s["etape"] < n else "toutes les étapes sont faites" if n else "usage libre"
    return f"Session en cours sur son appareil, {ou} ({sessions.heure(s['duree'])}, {s['moments']} moments)."


def _message(demandes, cible):
    """Où elles en sont, et ce que l'agent dit au propriétaire."""
    d, total = _premiere(demandes), len(missions.actives())
    if d.get("session"):
        if d["etat"] == missions.EN_COURS:
            return _avancement(d)
        n = len(d["session"]["consignes"])
        return (f"Session demandée, rang {missions.rang(d['id'])} sur {total}. Dis au propriétaire : « Ouvre {missions.page_du_lab()} sur l'appareil à essayer et touche « Ouvrir ». "
                + (f"L'app affiche {n} étape{'s' if n > 1 else ''}, une à la fois : touche « Fait » après chacune. »" if n else "Sers-toi de l'app comme d'habitude, puis touche « Terminer ». »"))
    rang = f"rang {missions.rang(d['id'])} sur {total}"
    if d["etat"] == missions.EN_COURS:
        return "Mesure en cours sur son appareil."
    if not d["vise"]:
        consigne = cibles.choisir(d["cible"], d["etapes"][0]["scenario"])[1].consigne
        return f"Mesure demandée (attend son appareil), {rang}. Dis au propriétaire : « Ouvre {missions.adresse(cible)} sur l'appareil à mesurer, puis touche « Commencer ». {consigne} »"
    quoi = f"Mesure demandée, {rang} : {', puis '.join(visee.en_clair(x['vise']) for x in demandes)}, {_minutes(sum(x['secondes'] for x in demandes))}. "
    if accord.constater():
        return quoi + "Un appareil est prêt : elle s'y enchaîne sans rien demander, tant que l'app y reste à l'écran."
    ou = f"sur le même appareil que l'autre version ({d['avec']})" if d["avec"] else "sur l'appareil à mesurer"
    return quoi + f"Dis au propriétaire : « Ouvre {missions.page_du_lab()} {ou}, touche « Ouvrir » devant « {visee.en_clair(d['vise'])} », puis « Commencer », et ne touche plus à l'écran. »"


def _attend(a, demandes, cible):
    """Rien n'est fini : la réponse dit où elles en sont. Code 3."""
    d, message = _premiere(demandes), _message(demandes, cible)
    if a.json:
        print(json.dumps({"etat": d["etat"], "rang": missions.rang(d["id"]), "ouvrir": missions.page_du_lab() if d["vise"] or d.get("session") else missions.adresse(cible), "message": message,
                          "mission": missions.publique(d), "demandes": [missions.publique(x) for x in demandes]}, ensure_ascii=False))  # fmt: skip
    else:
        print(message)
        print("Relance la même commande avec `--attendre 1800`, en tâche de fond : elle rend la main dès que c'est mesuré." if d["vise"] or d.get("session") else
              f"Relance la même commande avec `--attendre 600` pour attendre le relevé, ou `{reglages.NOM} lab liste` plus tard.")  # fmt: skip
    return PROPRIETAIRE


def _exiger(d):
    if d["etat"] != missions.FINIE:
        raise RuntimeError(f"pas de {'session' if d.get('session') else 'profil' if d.get('profil') else 'relevé'} : {d['erreur']}")


def mesurer(a, cible, scenario, protocole, profil=False):
    """Le relevé d'un scénario, ou son profil ; None s'il faut le propriétaire : la réponse est alors déjà écrite."""
    d = missions.demander(cible, [{"scenario": scenario.nom, "protocole": protocole}], vise=_visee(a), note=a.etiquette, profil=profil)
    [d] = _suivre(a, [d], cible, time.monotonic() + a.attendre)
    if d["etat"] in missions.ACTIFS:
        _attend(a, [d], cible)
        return None
    _exiger(d)
    return profils.trouver(d["profils"][-1]) if profil else releves.trouver(d["releves"][-1])


def session(a, cible, consignes):
    """La session demandée, une fois finie ; None s'il faut encore le propriétaire : la réponse est alors déjà écrite."""
    d = missions.demander(cible, [{"scenario": sessions.SCENARIO, "protocole": sessions.PROTOCOLE}], vise=_visee(a), note=a.etiquette, consignes=consignes)
    [d] = _suivre(a, [d], cible, time.monotonic() + a.attendre)
    if d["etat"] in missions.ACTIFS:
        _attend(a, [d], cible)
        return None
    _exiger(d)
    return sessions.trouver(d["sessions"][-1])


def confronter(a, cible, scenario, protocole):
    """(profil de main, profil de la tâche) du même appareil ; None s'il faut le propriétaire. Ce qui est déjà profilé se reprend."""
    vise = _visee(a)
    if not vise or vise["vue"] == visee.MAIN:
        raise RuntimeError("rien à comparer : --comparer se lance depuis le worktree d'une tâche qui a au moins un commit à elle, sans --main")
    versions, fin, etapes = [visee.de_main(visee.tache_ici()), vise], time.monotonic() + a.attendre, [{"scenario": scenario.nom, "protocole": protocole}]
    while True:
        deja = [_profils_de(cible, scenario, protocole, v) for v in versions]
        if tous := sorted([*deja[0], *deja[1]], key=lambda p: p["id"]):  # l'appareil du dernier : c'est celui que le propriétaire a en main
            ici = [next((p for p in d if p["cle"] == tous[-1]["cle"]), None) for d in deja]
            if all(ici):
                return tuple(profils.trouver(p["id"]) for p in ici)
            manque = [v for v, p in zip(versions, ici, strict=True) if not p]
        else:
            manque = versions
        demandes = [missions.demander(cible, etapes, vise=v, note=a.etiquette, avec=tous[-1]["nom"] or "" if tous else "", profil=True) for v in manque]
        finies = [d for d in _suivre(a, demandes, cible, fin) if d["etat"] not in missions.ACTIFS]
        if not finies:
            _attend(a, demandes, cible)
            return None
        for d in finies:
            _exiger(d)


def _profils_de(cible, scenario, protocole, vise):
    commit = vise["commit"] or releves.commit_de(reglages.MAIN)["commit"]
    return [p for p in profils.liste(cible.nom, scenario.nom) if commit and p["version"]["commit"] == commit and p["protocole"] == protocole and p["origine"] == "mesure" and time.time() - p["t"] < suite.RECENT]


def _rendre(a, donnees, lignes):
    print(json.dumps(donnees, ensure_ascii=False) if a.json else "\n".join(lignes))


def cmd_suite(a):
    """La suite sur une version ; avec `--comparer`, sur main puis sur la tâche, et le verdict."""
    cible = cibles.choisir(a.cible)[0]
    etapes, laisses = suite.composer(cible)
    vise, depuis = _visee(a, sans_tache=visee.de_main()), time.time() if a.refaire else 0
    if a.comparer and vise["vue"] == visee.MAIN:
        raise RuntimeError("rien à comparer : --comparer se lance depuis le worktree d'une tâche qui a au moins un commit à elle, sans --main")
    versions = [visee.de_main(visee.tache_ici()), vise] if a.comparer else [vise]
    fin = time.monotonic() + a.attendre
    while True:
        deja = [suite.faites(cible, etapes, v, depuis) for v in versions]
        if a.comparer:
            deux, sur = suite.paire(*deja)
            if deux:
                donnees, lignes, verdict = suite.confronter(*deux, laisses)
                _rendre(a, donnees, lignes)
                return {suite.MOINS_BIEN: MOINS_BIEN, suite.INCOMPARABLE: INCOMPARABLES}.get(verdict, FAIT)
            manque = [v for v, faites in zip(versions, deja, strict=True) if not sur or not any(f["appareil"] == sur["appareil"] for f in faites)]
        elif deja[0]:
            _rendre(a, *suite.bilan(deja[0][0], laisses))
            return FAIT
        else:
            manque, sur = versions, None
        demandes = [missions.demander(cible, etapes, vise=v, note=a.etiquette, suite=True, avec=sur["nom"] if sur else "") for v in manque]
        demandes = _suivre(a, demandes, cible, fin)
        finies = [d for d in demandes if d["etat"] not in missions.ACTIFS]
        if not finies:
            return _attend(a, demandes, cible)
        for d in finies:
            try:
                _exiger(d)
            except RuntimeError:  # l'autre moitié de la comparaison ne servirait plus à rien
                for x in demandes:
                    if x["etat"] in missions.ACTIFS:
                        missions.arreter(x["id"])
                raise
