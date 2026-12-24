"""Deux relevés l'un contre l'autre, et un relevé contre ses repères. Aucune note : un verdict par mesure, ou aucun."""

from atboard.lab import cibles, metriques

MIEUX, MOINS_BIEN, PAREIL, SANS_AVIS = "mieux", "moins_bien", "pas_net", "sans_avis"
BON, A_SURVEILLER, MAUVAIS = "bon", "a_surveiller", "mauvais"
# Ce qui doit être pareil pour que deux relevés parlent de la même chose : (clé des conditions, ce qu'on en dit).
CONDITIONS = (("appareil", "deux appareils différents"), ("systeme", "deux systèmes différents"), ("navigateur", "deux navigateurs différents"), ("version", "deux versions du navigateur"),
              ("largeur", "deux largeurs de fenêtre"), ("densite", "deux densités d'écran, ou deux niveaux de zoom"), ("page", "deux pages différentes"),
              ("coeurs", "deux machines différentes"), ("memoire_mo", "deux machines différentes"))  # fmt: skip


def obstacles(avant, apres):
    """Pourquoi ces deux relevés ne se comparent pas ; [] s'ils se comparent."""
    dits = []
    if avant["cible"] != apres["cible"]:
        dits.append("deux cibles différentes")
    elif avant["empreinte"] != apres["empreinte"]:
        dits.append("la cible a changé de définition entre les deux")
    if avant["scenario"] != apres["scenario"]:
        dits.append("deux scénarios différents")
    if avant["protocole"]["duree"] != apres["protocole"]["duree"]:
        dits.append("des passages de durées différentes")
    a, b = avant["conditions"], apres["conditions"]
    dits += [dit for cle, dit in CONDITIONS if a.get(cle) != b.get(cle) and not (cle == "memoire_mo" and abs((a.get(cle) or 0) - (b.get(cle) or 0)) <= 64)]
    return list(dict.fromkeys(dits))


def reserves(avant, apres):
    """Ce qu'il faut avoir en tête en lisant l'écart."""
    dits = []
    if apres["scenario"] == "usage":
        dits.append("ce que tu as fait n'est pas le même d'une fois à l'autre")
    a, b = avant["avertissements"], apres["avertissements"]
    dits += [f"{'avant et après' if dit in a and dit in b else 'avant' if dit in a else 'après'} : {dit}" for dit in dict.fromkeys([*a, *b])]
    if avant["protocole"]["passages"] != apres["protocole"]["passages"]:
        dits.append("pas le même nombre de passages")
    return dits


def _ligne(nom, a, b):
    m = metriques.du_releve(nom, b)
    ecart, bruit = b["valeur"] - a["valeur"], max(a["max"] - a["min"], b["max"] - b["min"])
    plancher = max(m.plancher, m.relatif * a["valeur"])
    ligne = {"mesure": nom, "titre": b["titre"], "unite": b["unite"], "avant": a["valeur"], "apres": b["valeur"], "ecart": round(ecart, 4),
             "pourcent": round(100 * ecart / a["valeur"], 1) if a["valeur"] else None, "bruit": round(bruit, 4), "plancher": round(plancher, 4), "raison": ""}  # fmt: skip
    if a["source"] != b["source"] or a["unite"] != b["unite"]:
        return {**ligne, "verdict": SANS_AVIS, "raison": "pas la même source d'un relevé à l'autre"}
    if b["sens"] not in (metriques.MOINS, metriques.PLUS):
        return {**ligne, "verdict": SANS_AVIS, "raison": "cette mesure ne dit pas de quel côté c'est mieux"}
    if len(a["passages"]) < 2 or len(b["passages"]) < 2:
        return {**ligne, "verdict": SANS_AVIS, "raison": "un seul passage : son bruit n'est pas connu"}
    if abs(ecart) <= bruit or abs(ecart) < plancher:
        return {**ligne, "verdict": PAREIL, "raison": "l'écart ne dépasse pas le bruit des passages" if abs(ecart) <= bruit else "l'écart est trop petit pour compter"}
    return {**ligne, "verdict": MIEUX if (ecart < 0) == (b["sens"] == metriques.MOINS) else MOINS_BIEN}


def comparer(avant, apres):
    """{comparable, obstacles, reserves, lignes, absents}. Les lignes : ce qui est moins bien, puis mieux, puis le reste."""
    dit = {"avant": avant["id"], "apres": apres["id"], "comparable": True, "obstacles": obstacles(avant, apres), "reserves": reserves(avant, apres), "lignes": [], "absents": []}
    if dit["obstacles"]:
        return {**dit, "comparable": False, "reserves": []}
    a, b = avant["mesures"], apres["mesures"]
    rang = {MOINS_BIEN: 0, MIEUX: 1, PAREIL: 2, SANS_AVIS: 3}
    dit["lignes"] = sorted((_ligne(nom, a[nom], b[nom]) for nom in b if nom in a), key=lambda x: rang[x["verdict"]])
    dit["absents"] = [{"mesure": nom, "titre": (a.get(nom) or b[nom])["titre"], "manque": "apres" if nom in a else "avant"} for nom in [*a, *b] if (nom in a) != (nom in b)]
    return dit


def juger(releve, nom):
    """{etat, borne, d_ou, source} de cette mesure, ou None : ni budget ni repère, son chiffre se montre sans avis."""
    ligne, m = releve["mesures"][nom], metriques.du_releve(nom, releve["mesures"][nom])
    fixe = cibles.budget(releve["cible"], releve["scenario"], nom)
    if fixe is not None:
        tenu = ligne["valeur"] >= fixe if ligne["sens"] == metriques.PLUS else ligne["valeur"] <= fixe
        return {"etat": BON if tenu else MAUVAIS, "borne": fixe, "d_ou": "budget du projet", "source": ""}
    if not m.repere:
        return None
    etat = BON if ligne["valeur"] <= m.repere.bon else MAUVAIS if ligne["valeur"] > m.repere.mauvais else A_SURVEILLER
    return {"etat": etat, "borne": m.repere.bon, "d_ou": m.repere.nom, "source": m.repere.source}


def _dit(releve, nom):
    ligne = releve["mesures"][nom]
    return metriques.dire(ligne["valeur"], ligne["unite"], metriques.du_releve(nom, ligne).decimales)


def _pese(releve):
    """Ce qui pèse le plus, en faits : aucune de ces phrases ne dit si c'est trop."""
    dits, vues = [], releve["mesures"]
    au_repos = releve["scenario"] == "repos"
    if au_repos and vues.get("images_app", {}).get("valeur", 0) >= 1:
        dits.append(f"Sans qu'on y touche, l'app redessine encore {_dit(releve, 'images_app').removesuffix('/s')} fois par seconde.")
    if au_repos and vues.get("requetes", {}).get("valeur", 0) >= 1:
        dits.append(f"Sans qu'on y touche, l'app envoie {_dit(releve, 'requetes')} requête(s) en {releve['protocole']['duree']} s.")
    types = sorted((nom for nom in metriques.OCTETS if vues.get(nom, {}).get("valeur", 0) > 0), key=lambda nom: -vues[nom]["valeur"])
    if types and vues.get("octets", {}).get("valeur", 0) > 0:
        part = min(100, round(100 * vues[types[0]]["valeur"] / vues["octets"]["valeur"]))
        dits.append(f"Le plus lourd à recevoir : {vues[types[0]]['titre'].partition(' : ')[2]}, {_dit(releve, types[0])}, soit {part} % du total.")
    for quoi, mot in (("memoire", "mémoire"), ("processeur", "processeur")):
        premier = next((p for p in releve["poids"] if p["de"] == quoi), None)
        if premier and premier["part"] < 100:
            dits.append(f"Le plus gourmand en {mot} : {premier['nom']}, {metriques.dire(premier['valeur'], premier['unite'], 1)}, soit {premier['part']} % de la cible.")
    return dits


def synthese(releve):
    """Le relevé en clair : ce qui va, ce qui est à surveiller, ce qui pèse le plus, et ce que rien ne permet de juger."""
    va, surveiller, sans_avis, juges = [], [], [], {}
    for nom, ligne in releve["mesures"].items():
        juge = juger(releve, nom)
        if juge is None:
            sans_avis.append(nom)
            continue
        juges[nom] = juge
        borne = metriques.dire(juge["borne"], ligne["unite"], metriques.du_releve(nom, ligne).decimales)
        texte = f"{ligne['titre']} : {_dit(releve, nom)} ({juge['d_ou']} : {borne} {'au moins' if ligne['sens'] == metriques.PLUS else 'au plus'})"
        (va if juge["etat"] == BON else surveiller).append({"mesure": nom, "etat": juge["etat"], "texte": texte})
    return {"va": va, "surveiller": sorted(surveiller, key=lambda x: x["etat"] != MAUVAIS), "pese": _pese(releve), "sans_avis": sans_avis, "juges": juges}
