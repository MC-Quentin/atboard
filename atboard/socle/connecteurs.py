"""Les connecteurs : les programmes d'agents que l'outil sait faire travailler, et les comptes qu'une installation leur donne.

Quatre connecteurs, un programme officiel chacun. Un compte = un DOSSIER de ce programme, que son propriétaire a connecté
lui-même : le premier compte d'un connecteur prend le dossier du programme, chaque autre a le sien. L'outil dit au programme
lequel prendre (`variable`) ; il n'en lit, n'en copie et n'y écrit jamais un identifiant.

Ce module ne lit rien de la machine : `lire` rend les comptes de réglages déjà lus. Les réglages du processus sont dans
reglages.py, ce qui se demande d'un compte dans comptes.py."""

import re
from typing import NamedTuple


class Connecteur(NamedTuple):
    nom: str  # celui qui s'affiche
    programme: str  # sa commande
    agent: str  # le nom que l'éditeur donne à ce programme
    variable: str  # ce qui lui dit quel dossier prendre
    natif: str  # celui qu'il prend de lui-même, sous le dossier personnel
    habituels: tuple  # où il se pose d'habitude, sous le dossier personnel : le PATH d'un service ne connaît pas ces endroits
    installer: str  # la page de son éditeur qui dit comment l'installer


CLAUDE, CHATGPT, MISTRAL, GEMINI = "claude", "chatgpt", "mistral", "gemini"
CONNECTEURS = {
    CLAUDE: Connecteur("Claude", "claude", "Claude Code", "CLAUDE_CONFIG_DIR", ".claude", (".local/bin/claude",), "https://code.claude.com/docs"),
    CHATGPT: Connecteur("ChatGPT", "codex", "Codex", "CODEX_HOME", ".codex",
                        (".nvm/versions/node/*/bin/codex", ".local/bin/codex", ".npm-global/bin/codex", ".volta/bin/codex", ".bun/bin/codex"), "https://developers.openai.com/codex"),
    MISTRAL: Connecteur("Mistral", "vibe", "Vibe", "VIBE_HOME", ".vibe", (".local/bin/vibe",), "https://docs.mistral.ai/mistral-vibe"),
    # Antigravity n'a pas de variable pour son dossier : un second compte a son propre dossier personnel (comptes.py, `env`).
    GEMINI: Connecteur("Gemini", "agy", "Antigravity", "HOME", ".gemini", (".local/bin/agy",), "https://antigravity.google/docs"),
}  # fmt: skip

NOM_RE = re.compile(r"[a-z][a-z0-9]{0,20}")  # l'identifiant d'un compte
SIGLE_RE = re.compile(r"[^\W_]{1,3}")  # trois lettres ou chiffres au plus : « Cp1 »
CODEX, GITHUB = "codex", "github"  # le compte ChatGPT de `[codex]` ; GitHub, qui n'est pas un agent
PRUDENTE, TOTALE = "prudente", "totale"
AUTONOMIES = (PRUDENTE, TOTALE)
FAMILLES_CLAUDE = ("opus", "sonnet", "haiku")  # des alias : chacun suit la dernière version de sa famille
EFFORTS = ("low", "medium", "high", "xhigh", "max")


class Compte(NamedTuple):
    connecteur: str
    dossier: str
    nom: str
    sigle: str
    abonnement: str
    modeles: tuple
    defaut: dict
    capacite: int
    autonomie: str
    source: str  # « fichier », ou « page » : celui-là, la page peut le retirer


def _texte(valeur, long=40):
    return " ".join(str(valeur).split())[:long] if isinstance(valeur, str) else ""


def sigle_valide(texte):
    return isinstance(texte, str) and bool(SIGLE_RE.fullmatch(texte))


def sigle_de(nom, pris=()):
    """Trois caractères tirés du nom, que n'a aucun autre compte : « Principal » → « Pri », « Compte perso 2 » → « Cp2 »."""
    mots = re.findall(r"[^\W_]+", nom) or ["C"]
    base = ("".join(m[0] for m in mots) if len(mots) > 1 else mots[0])[:3]
    pris = {p.casefold() for p in pris}
    if base.casefold() not in pris:
        return base
    return next(s for n in range(2, 1000) if (s := base[: 3 - len(str(n))] + str(n)).casefold() not in pris)


def dossier_de(connecteur, ident, domicile, premier):
    """Le dossier d'un compte dont personne n'a dit où il est : celui du programme pour le `premier`, sinon à côté."""
    natif = f"{domicile}/{CONNECTEURS[connecteur].natif}"
    return natif if premier else f"{natif}-{ident}"


def _defaut(ecrit, retouche, connecteur, modeles):
    """{modele, effort} : ce qu'une tâche prend sans choix. Celui de la page passe devant celui du fichier ; ce que le compte n'accepte pas
    (deux projets n'ont pas forcément les mêmes modèles) ne compte pas. Hors de Claude, « » : le programme prend le sien, que l'outil n'a
    pas à connaître."""
    claude = connecteur == CLAUDE
    out = {"modele": modeles[0], "effort": "high"} if claude else {"modele": "", "effort": ""}
    for dit in (ecrit.get("defaut"), retouche.get("defaut")):
        defaut = dit if isinstance(dit, dict) else {}
        modele, effort = defaut.get("modele"), defaut.get("effort")
        if isinstance(modele, str) and (modele in modeles or (modele.startswith("claude-") if claude else not (modele and modeles))):
            out["modele"] = modele
        if effort in EFFORTS or effort == "" and not claude:
            out["effort"] = effort
    return out


def _compte(ident, ecrit, connecteur, dossier, source, retouche, pris):
    modeles = tuple(m for m in ecrit.get("modeles") or () if isinstance(m, str)) or (FAMILLES_CLAUDE if connecteur == CLAUDE else ())
    nom = _texte(retouche.get("nom")) or str(ecrit.get("nom") or ident.capitalize())
    sigle = next((s for s in (retouche.get("sigle"), ecrit.get("sigle")) if sigle_valide(s)), None) or sigle_de(nom, pris)
    capacite = ecrit.get("capacite")
    capacite = capacite if type(capacite) is int and 0 <= capacite <= 32 else 2 if source == "fichier" else 0
    return Compte(connecteur, dossier, nom, sigle, str(ecrit.get("abonnement") or CONNECTEURS[connecteur].nom), modeles,
                  _defaut(ecrit, retouche, connecteur, modeles),
                  capacite if connecteur == CLAUDE else 0, ecrit.get("autonomie") if ecrit.get("autonomie") in AUTONOMIES else PRUDENTE, source)  # fmt: skip


def lire(ecrits, codex, poses, domicile):
    """{identifiant: Compte}, ceux de Claude d'abord. `ecrits` : `[comptes.<nom>]` ; `codex` : la section `[codex]` si elle sert,
    sinon None ; `poses` : ce que la page a ajouté ({"comptes": {identifiant: …}, "retouches": {dossier: {nom, sigle, defaut}}}).

    Le fichier passe devant la page : un compte ajouté qui prendrait son identifiant ou son dossier est ignoré. Un nom, un sigle ou
    un défaut changé dans la page passe devant celui du fichier : c'est le dernier que le propriétaire a dit. Il est rangé par DOSSIER, car
    deux projets d'une même page peuvent nommer autrement le même compte."""
    retouches = poses.get("retouches") if isinstance(poses.get("retouches"), dict) else {}
    ajoutes = poses.get("comptes") if isinstance(poses.get("comptes"), dict) else {}
    lus = [(ident, x, "fichier") for ident, x in ecrits.items() if isinstance(x, dict) and NOM_RE.fullmatch(ident) and ident not in (CODEX, GITHUB) and x.get("connecteur", CLAUDE) in CONNECTEURS]
    if not any(x.get("connecteur", CLAUDE) == CLAUDE for _, x, _ in lus):  # l'outil en veut un ; il ne prend le nom d'aucun autre
        pris = {*(ident for ident, _, _ in lus), *map(str, ajoutes)}
        lus.insert(0, (next(i for i in ("principal", "claude", *(f"claude{n}" for n in range(2, 100))) if i not in pris), {}, "fichier"))
    if codex is not None:
        lus.append((CODEX, {"nom": "ChatGPT", "sigle": "GPT", **codex, "connecteur": CHATGPT, "dossier": f"{domicile}/{CONNECTEURS[CHATGPT].natif}"}, "fichier"))
    lus += [(ident, x, "page") for ident, x in ajoutes.items() if isinstance(x, dict) and NOM_RE.fullmatch(str(ident)) and ident not in (CODEX, GITHUB) and x.get("connecteur") in CONNECTEURS]
    out, dossiers = {}, {}  # {connecteur: ses dossiers}
    # Les sigles que quelqu'un a choisis d'abord : ceux qu'on déduit d'un nom se rangent autour.
    pris = [s for s in (*(r.get("sigle") for r in retouches.values() if isinstance(r, dict)), *(x.get("sigle") for _, x, _ in lus)) if sigle_valide(s)]
    for ident, x, source in lus:
        connecteur = x.get("connecteur", CLAUDE)
        siens = dossiers.setdefault(connecteur, [])
        # Au rang, jamais à ce que les autres occupent : un dossier écrit pour l'un ne déplace pas le compte d'un autre.
        dossier = str(x.get("dossier") or dossier_de(connecteur, ident, domicile, not siens)).rstrip("/")
        if ident in out or dossier in siens and (source == "page" or ident == CODEX):
            continue
        siens.append(dossier)
        retouche = retouches.get(dossier) if isinstance(retouches.get(dossier), dict) else {}
        out[ident] = _compte(ident, x, connecteur, dossier, source, retouche, pris)
        pris.append(out[ident].sigle)
    return dict(sorted(out.items(), key=lambda c: c[1].connecteur != CLAUDE))
