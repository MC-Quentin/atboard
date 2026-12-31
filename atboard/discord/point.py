"""Ce qui se dit d'une traite, deux fois par jour : la tête du point du matin (brief.py) et du bilan du soir (pr/bilan.py).

    **Ce qui t'attend**           les questions de ses agents et depuis quand, les PR à décider, ce que les modules du projet y mettent
    **À savoir**                  les autres lignes des modules (`modules.brancher("brief", …)`)
    **Depuis le dernier point**   ce qui est arrivé aux genres de niveau « point » (niveaux.py), regroupé par sorte

Ces lignes s'écrivent telles quelles : aucun modèle de langage ne les lit ni ne les reformule. Une ligne n'est retirée de la file qu'une
fois le point publié (`compte_rendu`) : un Discord muet ne fait rien perdre, la suivante part au point d'après."""

import json
import os
import re
import time

from atboard.discord import api
from atboard.socle import commun, modules, reglages

FILE, DERNIER = "point.jsonl", "point.json"  # ce qui attend le prochain point, une ligne par événement ; quand le dernier est parti
SORTES = {"question": "Seuils d'alerte passés", "fusion": "PR fusionnées ou fermées", "relecture": "Relectures rendues", "livraison": "Livraisons", "echec": "Livraisons manquées", "tache": "Tâches lancées ou reprises", "pr": "PR ouvertes ou prêtes", "ci": "CI"}
PAR_SORTE, PAR_MODULE, DES_MODULES, MOTS = 12, 10, 20, 300  # lignes d'une sorte ; d'une fonction ; de toutes ; caractères d'une ligne
OCTETS = 256 * 1024  # la file ne grandit pas sans fin si aucun point ne part
JOUR = 86400


def _verrou():
    os.makedirs(reglages.STATE_DISCORD, exist_ok=True)
    return commun.verrou(reglages.STATE_DISCORD, ".point")


def _lire(fichier):
    try:
        with open(fichier, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return b""


def ajouter(genre, texte):
    """Une ligne de plus au prochain point ; aucune si l'installation n'en publie pas."""
    if not (api.pret("brief") or api.pret("taches")):
        return
    ligne = json.dumps({"t": int(time.time()), "genre": genre, "texte": _une_ligne(texte)}, ensure_ascii=False) + "\n"
    fichier = f"{reglages.STATE_DISCORD}/{FILE}"
    with _verrou():
        if os.path.exists(fichier) and os.path.getsize(fichier) > OCTETS:
            commun.ecrire(fichier, b"".join(_lire(fichier).splitlines(True)[-200:]).decode(errors="replace"))
        with open(fichier, "a", encoding="utf-8") as f:
            f.write(ligne)


def _une_ligne(texte):
    return commun.court(" ".join(str(texte).split()), MOTS)


def duree(secondes):
    minutes = max(0, int(secondes)) // 60
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h" if minutes < 48 * 60 else f"{minutes // 1440} jours"


def _avec_lien(texte, adresse):
    """« texte ([ouvrir](<adresse>)) » ; une adresse qui n'est pas du web, ou qui sortirait de ses chevrons, ne fait pas un lien."""
    bonne = isinstance(adresse, str) and len(adresse) <= 500 and re.fullmatch(r"https?://[^\s<>]+", adresse)
    return f"{texte} ([ouvrir](<{adresse}>))" if bonne else texte


def des_modules(moment, depuis):
    """(ce qui attend le propriétaire, le reste) : les lignes des modules du projet, bornées. Ce qui n'a pas la forme demandée est
    laissé de côté, et dit."""
    attend, reste, ecartees = [], [], 0
    for rendu in modules.rassembler("brief", moment, depuis):
        lignes = rendu if isinstance(rendu, (list, tuple)) else [] if rendu is None else [rendu]
        for x in lignes[:PAR_MODULE]:
            if not isinstance(x, dict) or not isinstance(x.get("texte"), str) or not x["texte"].strip() or len(attend) + len(reste) >= DES_MODULES:
                ecartees += 1
                continue
            texte = _une_ligne(re.sub(r"^\s*[-*]\s+", "", x["texte"]))
            (attend if x.get("attend") else reste).append(_avec_lien(texte, x.get("lien")))
        ecartees += len(lignes[PAR_MODULE:])
    if ecartees:
        commun.dire(f"module (brief) : {ecartees} ligne(s) de trop, ou pas de la forme {{texte, lien, attend}}, laissée(s) de côté")
    return attend, reste


def ce_qui_attend(attend, maintenant):
    """Les lignes de ce que rend `pr/decider.py` (`attentes`), au niveau de chaque genre : « jamais » n'en dit rien ici non plus."""
    voulu = lambda genre: reglages.DISCORD["niveaux"][genre] != "jamais"  # noqa: E731
    if attend is None:
        return ["Ce qui t'attend n'a pas pu être relevé : ouvre la page."]
    out, manque = [], lambda x: f" ; réserves : {', '.join(x['reserves'])}" if x.get("reserves") else ""
    for q in attend["questions"] if voulu("question") else ():
        quoi = {"question": "demande", "seuil": "arrêtée à son seuil de dépense", "livraison": "attend ton accord"}.get(q["genre"], "attend ton autorisation")
        out.append(_avec_lien(f"**{q['titre']}** {quoi}, depuis {duree(maintenant - q['depuis'])} : {commun.court(' '.join(q['texte'].split()), 200) or 'à lire dans la conversation'}{manque(q)}", q["lien"]))
    for p in attend["prs"] if voulu("decision") else ():
        out.append(_avec_lien(f"#{p['numero']} **{p['titre']}** {'à essayer' if p.get('essai') else 'prête à décider'}, depuis {duree(maintenant - p['depuis'])}" + "".join(f", {x}" for x in p["a_faire"]) + manque(p), p["lien"]))
    return out


def _evenements(lignes):
    par_sorte = {}
    for x in lignes:
        if x.get("genre") in SORTES and isinstance(x.get("texte"), str):
            par_sorte.setdefault(x["genre"], []).append(x["texte"])
    out = []
    for genre, titre in SORTES.items():
        dits = list(dict.fromkeys(par_sorte.get(genre, ())))
        if dits:
            out += [f"{titre} :", *(f"- {t}" for t in dits[:PAR_SORTE]), *([f"- et {len(dits) - PAR_SORTE} de plus"] if len(dits) > PAR_SORTE else [])]
    return out


def tete(moment, attend):
    """(le texte, compte_rendu) : la tête du point de ce `moment` (« matin », « soir »). `compte_rendu()` se dit une fois le point publié,
    et pas avant."""
    maintenant, fichier, dernier = time.time(), f"{reglages.STATE_DISCORD}/{FILE}", f"{reglages.STATE_DISCORD}/{DERNIER}"
    depuis = commun.lire_json(dernier).get("t") or maintenant - JOUR
    miennes, reste = des_modules(moment, depuis)
    miennes = ce_qui_attend(attend, maintenant) + miennes
    with _verrou():
        octets = _lire(fichier)
    evenements = []
    for ligne in octets.decode(errors="replace").splitlines():
        try:
            evenements.append(json.loads(ligne))
        except ValueError:  # une ligne coupée net ne retient pas les autres
            continue
    blocs = [["**Ce qui t'attend**", *(f"- {x}" for x in miennes)] if miennes else [], ["**À savoir**", *(f"- {x}" for x in reste)] if reste else []]
    dits = _evenements([x for x in evenements if isinstance(x, dict)])
    blocs.append(["**Depuis le dernier point**", *dits] if dits else [])

    def compte_rendu():
        with _verrou():
            lus = _lire(fichier)
            if octets and lus.startswith(octets):  # ce qui s'est ajouté pendant qu'il se rédigeait reste pour le suivant
                commun.ecrire(fichier, lus[len(octets):].decode(errors="replace"))
            commun.ecrire_json(dernier, {"t": int(maintenant)})

    return "\n".join(ligne for bloc in blocs for ligne in bloc), compte_rendu
