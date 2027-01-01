"""Le relevé qu'envoie un navigateur, refait clé par clé : des mesures connues, des nombres dans leurs bornes, des mots pris dans une
liste. Ce qui n'est pas attendu est écarté. La page mesurée n'est pas de confiance : elle ne peut mentir que sur ses propres chiffres."""

import re

from atboard.lab import metriques
from atboard.lab.metriques import PAGE

OCTETS_ENVOI = 64 << 10
AJOUTEES_MAX, REFAITS_MAX = 20, 3
SYSTEMES = {"iphone": "iPhone", "ipad": "iPad", "android": "Android", "mac": "Mac", "windows": "Windows", "linux": "Linux", "chromeos": "ChromeOS"}
NAVIGATEURS = {"chrome": "Chrome", "edge": "Edge", "firefox": "Firefox", "safari": "Safari", "samsung": "Samsung Internet", "opera": "Opera"}
SOURCES = {
    **dict.fromkeys(("cadence", "image_p95", "images_longues"), "requestAnimationFrame"), "images_app": "requestAnimationFrame, vu de la sonde", "animations": "document.getAnimations",
    **dict.fromkeys(("fil_bloque", "taches_longues"), "longtask"), "inp": "event", "ttfb": "navigation, responseStart", "fcp": "paint", "lcp": "largest-contentful-paint", "cls": "layout-shift",
    "memoire_js": "performance.memory", "elements": "DOM", "pression": "Compute Pressure, cpu", **dict.fromkeys(("requetes", "octets", *metriques.OCTETS), "resource, transferSize"),
}  # fmt: skip
ABSENCES = {"aucun_geste": "aucun geste pendant les passages", "rapide": "chaque geste a eu sa réponse en moins de 16 ms, ce que le navigateur ne chiffre pas", "rien": "le navigateur n'a rien signalé"}


def _entier(x, haut):
    return x if type(x) is int and 0 <= x <= haut else None


def chemin(dit):
    """Le chemin de la page, sans ce qui peut désigner quelqu'un ou quelque chose : un morceau qui porte un chiffre, trop long ou écrit
    autrement qu'en lettres simples devient « :id »."""
    morceaux = str(dit or "/").split("?")[0].split("#")[0][:400].split("/")[1:8]
    return "/" + "/".join(m if re.fullmatch(r"[A-Za-z_.~-]{0,30}", m) else ":id" for m in morceaux)


def conditions(dit):
    dit = dit if isinstance(dit, dict) else {}
    appareil = dit.get("appareil")
    if not isinstance(appareil, str) or not re.fullmatch(r"[0-9a-f]{16}", appareil):
        raise ValueError("appareil sans numéro")
    choix = lambda cle, liste: dit[cle] if isinstance(dit.get(cle), str) and dit[cle] in liste else "autre"  # noqa: E731
    systeme, navigateur, version = choix("systeme", SYSTEMES), choix("navigateur", NAVIGATEURS), _entier(dit.get("version"), 9999)
    densite = metriques.nombre(dit.get("densite"), 20)
    nom = f"{SYSTEMES.get(systeme, 'Appareil')} · {NAVIGATEURS.get(navigateur, 'navigateur')}{f' {version}' if version else ''}"
    return {"appareil": appareil, "nom": nom, "systeme": systeme, "navigateur": navigateur, "version": version, "largeur": _entier(dit.get("largeur"), 20_000), "hauteur": _entier(dit.get("hauteur"), 20_000),
            "densite": round(densite, 2) if densite else None, "coeurs": _entier(dit.get("coeurs"), 1024), "page": chemin(dit.get("page"))}  # fmt: skip


def ajoutees_de(dit, passages):
    """({nom: mesure}, celles qu'on a dû écarter) de ce que l'app ajoute par `atboardLab.mesure`."""
    faites, ecartees = {}, 0
    for nom, x in (list(dit.items()) if isinstance(dit, dict) else [])[:200]:
        try:
            m = metriques.ajoutee(nom, x.get("unite", ""), x.get("sens", ""))
            valeurs = x.get("valeurs")
            vus = [metriques.nombre(v, 1e12) for v in valeurs[:passages]] if isinstance(valeurs, list) else []
            if len(faites) >= AJOUTEES_MAX or not any(v is not None for v in vus):
                raise ValueError
            faites[m.nom] = metriques.resumer(m, vus, "l'app elle-même")
        except (ValueError, AttributeError):
            ecartees += 1
    return faites, ecartees


def refaire(envoi, scenario, protocole):
    """{conditions, mesures, absents, avertissements, cout} de cet envoi, ou ValueError : il ne vaut pas un relevé."""
    if not isinstance(envoi, dict):
        raise ValueError("illisible")
    passages = envoi.get("passages")
    if not isinstance(passages, list) or len(passages) != protocole["passages"] or not all(isinstance(p, dict) for p in passages):
        raise ValueError("il manque des passages")
    vues = [p.get("mesures") if isinstance(p.get("mesures"), dict) else {} for p in passages]
    dernier = passages[-1].get("absents") if isinstance(passages[-1].get("absents"), dict) else {}
    mesures, absents = {}, {}
    for nom in metriques.attendues(PAGE, scenario.sans_gestes, scenario.recharge):
        m = metriques.de(nom)
        valeurs = [metriques.nombre(v.get(nom), m.maximum) for v in vues]
        if any(v is not None for v in valeurs):
            mesures[nom] = metriques.resumer(m, valeurs, SOURCES[nom])
            continue
        code = dernier.get(nom)
        absents[nom] = ABSENCES[code] if isinstance(code, str) and code in ABSENCES else m.absente or ABSENCES["rien"]
    if not mesures:
        raise ValueError("aucune mesure")
    ajoutees, ecartees = ajoutees_de(envoi.get("ajoutees"), protocole["passages"])
    avertissements = []
    if refaits := _entier(envoi.get("refaits"), REFAITS_MAX):
        avertissements.append(f"{refaits} passage{'s refaits' if refaits > 1 else ' refait'} : l'app avait quitté l'écran, ou l'écran avait été touché")
    if muettes := max((_entier(p.get("muettes"), 100_000) or 0 for p in passages), default=0):
        avertissements.append(f"{muettes} requête{'s' if muettes > 1 else ''} vers un autre site ne {'disent' if muettes > 1 else 'dit'} pas sa taille : les octets sont sous-comptés")
    if ecartees:
        avertissements.append(f"{ecartees} mesure{'s' if ecartees > 1 else ''} de l'app écartée{'s' if ecartees > 1 else ''} : nom, unité ou valeur refusés")
    cout = metriques.nombre(envoi.get("cout"), 100)
    return {"conditions": conditions(envoi.get("conditions")), "mesures": {**mesures, **ajoutees}, "absents": absents, "avertissements": avertissements,
            "cout": None if cout is None else {"valeur": round(cout, 3), "unite": "% du fil principal"}}  # fmt: skip
