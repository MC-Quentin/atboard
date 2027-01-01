"""Ce qu'une suite de gestes a coûté : une session du Lab, la même qu'à la main, et la trace du navigateur sur la même horloge.

La sonde dit ce que l'app a vécu, moment par moment ; la trace y ajoute ce qu'une page ne sait pas d'elle-même : le temps de la carte graphique et des
workers. Une marque, posée au début et à la fin dans la page, dit à quelle heure de la session correspond chaque instant de la trace."""

import gzip
import json
import resource
import time

from atboard.jumelage import travaux
from atboard.lab import cibles, importer, missions, routes_profil, sessions
from atboard.socle import ajustes

MARQUE = "atboard-horloge"
FINIR = 15  # secondes laissées à l'app pour rendre la fin de sa session
OCCUPES = ("RunTask", "ThreadControllerImpl::RunTask", "ThreadPool_RunTask")


def _borner():
    """La trace vient d'une autre machine : la lire ne doit pas emporter celle-ci. La commande n'a plus rien d'autre à faire ensuite."""
    resource.setrlimit(resource.RLIMIT_AS, (importer.MEMOIRE_MAX, resource.getrlimit(resource.RLIMIT_AS)[1]))


def _evenements(chemin):
    with gzip.open(chemin, "rb") as f:
        brut = f.read(importer.OCTETS_LUS + 1)
    dit = json.loads(brut) if len(brut) <= importer.OCTETS_LUS else None
    return [e for e in (dit["traceEvents"] if isinstance(dit, dict) else dit or []) if isinstance(e, dict)]


def _union(lot):
    """Les intervalles de ce lot, réunis : deux qui s'emboîtent ne comptent qu'une fois."""
    faits = []
    for d, f in sorted(lot):
        if faits and d <= faits[-1][1]:
            faits[-1][1] = max(f, faits[-1][1])
        else:
            faits.append([d, f])
    return faits


def par_moment(evenements, horloge, moments):
    """{numéro du moment: {"carte", "workers"}} en ms ; None : la trace n'en dit rien. `horloge` : {"quand", "depart"} de la première marque, en ms."""
    marque = min((e["ts"] for e in evenements if e.get("name") == MARQUE and type(e.get("ts")) in (int, float)), default=None)
    if marque is None or horloge.get("depart") is None:
        return {}
    relatif = lambda ts: horloge["quand"] - horloge["depart"] + (ts - marque) / 1000  # noqa: E731
    fils = {(e.get("pid"), e.get("tid")): str((e.get("args") or {}).get("name") or "") for e in evenements if e.get("ph") == "M" and e.get("name") == "thread_name"}
    workers = {cle for cle, nom in fils.items() if nom.startswith("DedicatedWorker")}
    lots = {"carte": {}, "workers": {}}
    for e in evenements:
        if e.get("ph") != "X" or type(e.get("ts")) not in (int, float) or type(e.get("dur")) not in (int, float):
            continue
        cle = (e.get("pid"), e.get("tid"))
        sorte = "carte" if e.get("name") == "GPUTask" else "workers" if cle in workers and e.get("name") in OCCUPES else ""
        if sorte:
            lots[sorte].setdefault(cle, []).append((relatif(e["ts"]), relatif(e["ts"] + e["dur"])))
    unis = {sorte: [_union(lot) for lot in fils_.values()] for sorte, fils_ in lots.items()}
    connus = {"carte": bool(unis["carte"]), "workers": bool(workers)}
    dedans = lambda sorte, m: round(sum(max(0, min(f, m["fin"]) - max(d, m["debut"])) for lot in unis[sorte] for d, f in lot), 1) if connus[sorte] else None  # noqa: E731
    return {m["n"]: {sorte: dedans(sorte, m) for sorte in lots} for m in moments}


def _session(ident):
    """La session que cette demande a rendue, une fois finie ; None : l'app n'en a rien rendu."""
    fin = time.monotonic() + FINIR
    while (d := missions.trouver(ident)) and d["etat"] in missions.ACTIFS and time.monotonic() < fin:
        time.sleep(0.3)
    return sessions.trouver(d["sessions"][-1]) if d and d.get("sessions") else None


def mesurer(ident, tache, suite, cible):
    if not ajustes.valeur("lab.actif"):
        raise travaux.Echec("lab", "le Lab est éteint sur ce projet : il s'allume dans la page, « Réglages », « Projets »")
    if missions.actives():
        raise travaux.Echec("occupee", "une autre mesure du Lab attend ou se fait : atboard lab arreter, ou attends-la")
    try:
        c = cibles.choisir(cible)[0]
    except RuntimeError as exc:
        raise travaux.Echec("demande", str(exc)) from None
    demande = missions.demander(c, [{"scenario": sessions.SCENARIO, "protocole": sessions.PROTOCOLE}], (travaux.lire(ident).get("ouverture") or {}).get("vise"), note="navigateur", consignes=[])
    try:
        nom, _, valeur = (missions.consentir(demande["id"]) or "").split(";")[0].partition("=")
        debut = travaux.demander(ident, tache, "tracer", {"etape": "commencer", "lab": {"nom": nom, "valeur": valeur}})
        rate = None
        try:
            travaux.demander(ident, tache, "agir", {"suite": suite, "voir": False})
        except travaux.Echec as exc:
            rate = exc
        fin = travaux.demander(ident, tache, "tracer", {"etape": "finir"})  # même après un geste manqué : rien ne reste à enregistrer là-bas
    finally:
        missions.arreter(demande["id"])
    s = _session(demande["id"])
    if rate:
        raise rate
    return _reunir(s, debut, fin, c)


def _reunir(s, debut, fin, cible):
    avertissements, moments, temps, profil = [], [], {}, None
    if not s:
        avertissements.append("l'app n'a pas rendu sa session du Lab")
    if fin.get("perdue"):
        avertissements.append("la trace était pleine : sa fin manque")
    if fin["fichier"]:
        profil, erreur = routes_profil.lire_a_part(fin["fichier"], "navigateur", cible.nom)
        avertissements += [f"trace non importée au Lab : {erreur}"] if erreur else []
        try:
            _borner()
            temps = par_moment(_evenements(fin["fichier"]), debut["horloge"], s["moments"] if s else [])
        except (MemoryError, OSError, EOFError, ValueError, KeyError, TypeError):
            avertissements.append("trace illisible ou trop grosse : rien sur la carte graphique ni les workers")
    if s:
        for m in s["moments"]:
            f = m["fluidite"] or {}
            moments.append({"n": m["n"], "debut": m["debut"], "fin": m["fin"], "dit": sessions.nommer(m), "pire": f.get("pire"), "attente": round(sessions.cout(m)), "pourquoi": sessions.pourquoi(m), **(temps.get(m["n"]) or {"carte": None, "workers": None})})
    return {"carte": debut["carte"], "session": s["id"] if s else None, "voir": f"{missions.page_du_lab()}=session-{s['id']}" if s else None, "profil": profil, "trace": fin["fichier"], "moments": moments,
            "avertissements": avertissements}  # fmt: skip


def en_clair(vu):
    ms = lambda x: "?" if x is None else f"{x:g} ms"  # noqa: E731
    propre = lambda x: "".join(c if c.isprintable() else " " for c in x)  # noqa: E731
    dits = [f"Carte graphique : {propre(str(vu['carte'].get('moteur') or 'moteur inconnu'))}"]
    for m in vu["moments"]:
        dits.append(f"{sessions.heure(m['debut'])}  │ {propre(m['dit'])} : image la plus longue {ms(m['pire'])}, carte graphique {ms(m['carte'])}, workers {ms(m['workers'])}")
        if m["pourquoi"]:
            dits.append(f"        │ {propre(m['pourquoi'])}")
    dits += [f"Attention : {x}" for x in vu["avertissements"]]
    dits += [f"La session, dans le Lab : {vu['voir']}"] if vu["voir"] else []
    dits += [f"Où part le temps : atboard lab profil voir {vu['profil']}"] if vu["profil"] else []
    return dits
