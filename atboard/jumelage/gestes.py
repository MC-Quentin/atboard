"""Ce qu'un agent peut demander à un navigateur, et rien d'autre : cinq gestes, refaits clé par clé. Ni script, ni commande, ni fichier.

Le même code des deux côtés : Atboard refait la demande avant de l'envoyer (jumelage/travaux.py), la machine la refait avant de la faire. Un serveur
détourné ne peut donc rien demander de plus que ce qui est écrit dans le fichier que tu as lu et lancé."""

import math
import re
import urllib.parse

GESTES = ("ouvrir", "agir", "voir", "tracer", "fermer")
ADRESSES_MAX = 10
ORIGINE = re.compile(r"https://[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?(?::\d{1,5})?|http://127\.0\.0\.1:\d{1,5}")  # en clair : la machine elle-même, pour les essais
# Les deux seuls cookies qu'Atboard peut poser : la version que ce navigateur regarde, et l'accord d'UNE session du Lab. Jamais une session de la page.
TEMOINS = {"vue": (re.compile(r"__Host-[a-z0-9-]+_vue"), re.compile(r"main|apercu(?:\.\d{1,3}){3}")),
           "lab": (re.compile(r"__Host-[a-z0-9-]+_lab_session"), re.compile(r"[A-Za-z0-9_-]{20,64}"))}  # fmt: skip
TOUCHES = {"Entree": ("Enter", 13, "\r"), "Tab": ("Tab", 9, ""), "Echap": ("Escape", 27, ""), "Espace": (" ", 32, " "), "Effacer": ("Backspace", 8, ""),
           "Haut": ("ArrowUp", 38, ""), "Bas": ("ArrowDown", 40, ""), "Gauche": ("ArrowLeft", 37, ""), "Droite": ("ArrowRight", 39, "")}  # fmt: skip
SORTES = ("toucher", "glisser", "pincer", "molette", "saisir", "touche", "attendre")
SELECTEUR, TEXTE, CHEMIN = 300, 2000, 2000  # caractères
SUITE = 20  # gestes d'affilée
ATTENTE, GLISSE = 30_000, 5000  # ms


def origine_de(adresse):
    """« https://hote[:port] » de cette adresse, ou None si elle n'en a pas une qu'on puisse comparer. Les ws: se lisent comme les http: d'où ils partent."""
    try:
        vue = urllib.parse.urlsplit(adresse)
        port = vue.port
    except ValueError:
        return None
    sorte = {"ws": "http", "wss": "https"}.get(vue.scheme, vue.scheme)
    if sorte not in ("http", "https") or not vue.hostname or "@" in vue.netloc:
        return None
    hote = f"[{vue.hostname}]" if ":" in vue.hostname else vue.hostname
    return f"{sorte}://{hote}" + (f":{port}" if port and port != {"http": 80, "https": 443}[sorte] else "")


def adresses_refaites(dites, jamais=""):
    """Les origines de cette liste, une fois chacune. ValueError si l'une ne va pas, ou si c'est celle de la page d'Atboard (`jamais`) : connecté, ce
    navigateur y agirait comme toi."""
    faites = []
    for dite in dites if isinstance(dites, (list, tuple)) else ():
        origine = origine_de(dite) if isinstance(dite, str) else None
        if not origine or not ORIGINE.fullmatch(origine) or dite.rstrip("/") not in (origine, origine + ":443"):
            raise ValueError(f"« {str(dite)[:80]} » n'est pas une adresse : https://, un nom, et un port s'il le faut")
        if jamais and origine == origine_de(jamais):
            raise ValueError("l'adresse de la page d'Atboard ne se donne pas à un agent")
        if origine not in faites:
            faites.append(origine)
    if len(faites) > ADRESSES_MAX:
        raise ValueError(f"{ADRESSES_MAX} adresses au plus")
    return faites


def _nombre(dit, bas, haut, quoi):
    if type(dit) not in (int, float) or not math.isfinite(dit) or not bas <= dit <= haut:
        raise ValueError(f"{quoi} : de {bas} à {haut}")
    return dit


def _texte(dit, long, quoi):
    if not isinstance(dit, str) or not dit or len(dit) > long:
        raise ValueError(f"{quoi} : de 1 à {long} caractères")
    return dit


def _lieu(dit):
    """Où agir : un sélecteur CSS, ou une position dans la fenêtre, en pixels CSS."""
    if isinstance(dit, (list, tuple)) and len(dit) == 2:
        return [_nombre(x, 0, 20_000, "position") for x in dit]
    return _texte(dit, SELECTEUR, "sélecteur")


def temoin_refait(sorte, dit):
    nom, valeur = (dit.get("nom"), dit.get("valeur")) if isinstance(dit, dict) else (None, None)
    formes = TEMOINS[sorte]
    if not isinstance(nom, str) or not isinstance(valeur, str) or not formes[0].fullmatch(nom) or not formes[1].fullmatch(valeur):
        raise ValueError("ce cookie ne se pose pas d'ici")
    return {"nom": nom, "valeur": valeur}


def _ouvrir(dit, adresses):
    adresse, siennes = _texte(dit.get("adresse"), CHEMIN, "adresse"), adresses_refaites(dit.get("adresses"))
    if set(siennes) - set(adresses):
        raise ValueError(f"adresse pas accordée sur cette machine : {', '.join(sorted(set(siennes) - set(adresses)))}")
    if not re.fullmatch(r"[\x21-\x7e]+", adresse) or "\\" in adresse or origine_de(adresse) not in siennes:
        raise ValueError("cette adresse n'est pas celle du projet")
    position = dit.get("position")
    if position is not None:
        if not isinstance(position, (list, tuple)) or len(position) != 2:
            raise ValueError("position : une latitude et une longitude")
        position = [_nombre(position[0], -90, 90, "latitude"), _nombre(position[1], -180, 180, "longitude")]
    return {"adresse": adresse, "adresses": siennes, "vue": temoin_refait("vue", dit["vue"]) if dit.get("vue") else None, "position": position}


def _un(dit):
    sorte = dit.get("sorte") if isinstance(dit, dict) else None
    if sorte not in SORTES:
        raise ValueError(f"geste inconnu : {', '.join(SORTES)}")
    fait = {"sorte": sorte}
    if sorte in ("toucher", "glisser", "pincer", "saisir"):
        fait["ou"] = _lieu(dit.get("ou"))
    if sorte == "glisser":
        fait.update(vers=_lieu(dit.get("vers")), duree=_nombre(dit.get("duree", 400), 50, GLISSE, "durée en ms"))
    elif sorte == "pincer":
        fait["facteur"] = _nombre(dit.get("facteur"), 0.1, 10, "facteur")
    elif sorte == "molette":
        fait.update(ou=None if dit.get("ou") is None else _lieu(dit["ou"]), dy=_nombre(dit.get("dy"), -20_000, 20_000, "défilement en pixels"))
    elif sorte == "saisir":
        fait.update(texte=_texte(dit.get("texte"), TEXTE, "texte"), remplacer=dit.get("remplacer") is True)
    elif sorte == "touche":
        if dit.get("touche") not in TOUCHES:
            raise ValueError(f"touche : {', '.join(TOUCHES)}")
        fait["touche"] = dit["touche"]
    elif sorte == "attendre":
        quoi = dit.get("quoi")
        fait["quoi"] = _nombre(quoi, 0, ATTENTE, "attente en ms") if type(quoi) in (int, float) else _texte(quoi, SELECTEUR, "sélecteur")
    return fait


def _agir(dit, _adresses):
    suite = dit.get("suite")
    if not isinstance(suite, (list, tuple)) or not 1 <= len(suite) <= SUITE:
        raise ValueError(f"de 1 à {SUITE} gestes à la fois")
    return {"suite": [_un(x) for x in suite], "voir": dit.get("voir") is not False}


def _tracer(dit, _adresses):
    if dit.get("etape") not in ("commencer", "finir"):
        raise ValueError("tracer : commencer ou finir")
    if dit["etape"] == "commencer" and dit.get("complet") is True:  # tout ce que le navigateur sait enregistrer de lui-même ; aucune session du Lab
        return {"etape": "commencer", "complet": True, "lab": None}
    return {"etape": dit["etape"], "lab": temoin_refait("lab", dit["lab"]) if dit["etape"] == "commencer" and dit.get("lab") else None}


_REFAIRE = {"ouvrir": _ouvrir, "agir": _agir, "voir": lambda _dit, _: {}, "tracer": _tracer, "fermer": lambda _dit, _: {}}


def geste_refait(geste, demande, adresses):
    """La demande, refaite avec ce que ce geste connaît, et rien de plus. ValueError : ce qui ne va pas. `adresses` : celles où l'on a le droit d'aller."""
    if geste not in _REFAIRE or not isinstance(demande, dict):
        raise ValueError("ce geste n'existe pas")
    return _REFAIRE[geste](demande, adresses)
