"""La ligne de chaque PR dans le salon « taches » : UN message, créé à son ouverture, puis modifié jusqu'à sa fusion.

Modifier ne fait aucun bruit. Quand c'est au tour du propriétaire, un court message part à part, qui le mentionne ; il s'efface une fois
la décision prise, ou la PR repartie au travail. Une même version de la PR ne sonne qu'une fois.

`accorder` reçoit ce que chaque PR doit montrer (pr/annoncer.py) et ne demande à Discord que ce qui a changé. L'état est sur le disque
(`<état de Discord>/fils.json`) : ce que Discord n'a pas pris se rattrape au tour suivant, sans second message (`api.creer`)."""

import json

from atboard.discord import annonces, api
from atboard.socle import commun, reglages

FILS = "fils.json"
GARDES = 1000  # PR closes dont on se souvient : rouverte, l'une d'elles retrouve son message


def _lire():
    return commun.lire_json(f"{reglages.STATE_DISCORD}/{FILS}")


def suivies():
    """Les PR dont la ligne n'est pas encore close : à demander à GitHub même quand elles sont sorties des plus récentes."""
    return [int(n) for n, fil in (_lire().get("prs") or {}).items() if not fil.get("clos") and not fil.get("sans")]


def accorder(prs):
    """[{numero, texte, boutons, clos, attend}] ; `attend` : {sha, texte} si c'est au tour du propriétaire, sinon None ; avec `sans_bruit`, sa
    ligne le dit et cette version-là ne sonne pas. Au tout premier tour, les PR déjà ouvertes n'ont ni ligne ni sonnerie : la mise à jour de
    l'outil n'en annonce pas trente d'un coup."""
    if annonces.ESSAI:
        for pr in prs:
            if not pr["clos"]:
                print(f"[ligne] {pr['texte']}" + (f"\n[sonne] À toi : #{pr['numero']} {pr['attend']['texte']}" if pr["attend"] else ""))
        return
    ident = api.salon("taches")
    if not ident or not api.token():
        return
    etat = _lire()
    premier, etat = "prs" not in etat, {"prs": etat.get("prs") or {}}

    def garder():
        commun.ecrire_json(f"{reglages.STATE_DISCORD}/{FILS}", etat)

    for pr in prs:
        n = str(pr["numero"])
        if n not in etat["prs"]:
            if pr["clos"]:
                continue
            etat["prs"][n] = {"sans": True, **({"sonnerie": {"sha": pr["attend"]["sha"], "dite": True}} if pr["attend"] else {})} if premier else {"salon": ident}
        fil = etat["prs"][n]
        if pr["attend"] and pr["attend"].get("sans_bruit") and not (fil.get("sonnerie") or {}).get("id"):
            fil["sonnerie"] = {"sha": pr["attend"]["sha"], "dite": True}  # avant d'écrire à Discord, qui peut ne pas répondre à ce tour
        try:
            _ligne(fil, pr, garder)
            _sonner(fil, pr, ident, garder)
        except api.Erreur as exc:
            commun.dire(f"Discord (PR #{n}) : {exc}")
            if exc.bouche:
                break  # le tour suivant reprendra où l'on en est
    clos = [n for n, fil in etat["prs"].items() if fil.get("clos")]
    for n in sorted(clos, key=int)[:-GARDES]:
        del etat["prs"][n]
    garder()


def _ligne(fil, pr, garder):
    if fil.get("sans") or fil.get("efface"):  # d'avant cette version, ou effacée à la main
        fil["clos"] = pr["clos"]
        return
    corps = api.message(pr["texte"], boutons=() if pr["clos"] else pr["boutons"])
    voulu = json.dumps([corps["content"], corps["components"]], ensure_ascii=False)
    jamais_dite = not fil.get("id") and not fil.get("essai")
    if not fil.get("id") and not (jamais_dite and pr["clos"]) and api.creer(fil, corps, f"**#{pr['numero']} · ", garder):
        fil["dit"] = voulu
    if fil.get("id") and fil.get("dit") != voulu:  # retrouvée plutôt que créée, elle porte peut-être le texte d'avant
        fil["efface"], fil["dit"] = not api.modifier(fil, corps), voulu
    fil["clos"] = pr["clos"]
    garder()


def _sonner(fil, pr, ident, garder):
    marque, sonnerie = f"À toi : #{pr['numero']} ", fil.setdefault("sonnerie", {})
    if pr["attend"] and reglages.DISCORD["niveaux"]["decision"] == "maintenant":
        if sonnerie.get("sha") == pr["attend"]["sha"] and (sonnerie.get("dite") or sonnerie.get("id")):  # `id` seul : coupé juste après l'envoi
            return
        if sonnerie.get("sha") != pr["attend"]["sha"]:
            api.effacer(sonnerie, marque)
            sonnerie = fil["sonnerie"] = {"sha": pr["attend"]["sha"], "salon": ident}
        api.creer(sonnerie, api.message(marque + pr["attend"]["texte"], sonne=True, boutons=pr["boutons"]), marque, garder)
        sonnerie["dite"] = True
        garder()
    elif sonnerie.get("id") or sonnerie.get("essai"):
        api.effacer(sonnerie, marque)
        garder()
