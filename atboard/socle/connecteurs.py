"""Les connecteurs : les programmes d'agents que l'outil sait faire travailler, et les comptes qu'une installation leur donne.

Quatre sont connus d'avance, un programme officiel chacun ; une installation en déclare d'autres dans ses réglages
(`[connecteurs.<nom>]`, `declarer`). Aucun n'est obligatoire et aucun ne passe devant : une installation a les comptes qu'elle
écrit, d'un seul connecteur ou de plusieurs. Un compte = un DOSSIER de ce programme, que son propriétaire a connecté lui-même : le
premier compte d'un connecteur prend le dossier du programme, chaque autre a le sien. L'outil dit au programme lequel prendre
(`variable`) ; il n'en lit, n'en copie et n'y écrit jamais un identifiant.

`lire` rend les comptes de réglages déjà lus. Les réglages du processus sont dans reglages.py, ce qui se demande d'un compte dans
comptes.py."""

import glob
import re
import shutil
from typing import NamedTuple


class Lignes(NamedTuple):
    """Ce qu'on dit au programme d'un connecteur déclaré : ses arguments, pour chacune des trois choses qu'on lui demande."""

    commencer: tuple  # le premier message d'une tâche
    reprendre: tuple  # les suivants ; vide : ce programme n'a pas de mémoire, chaque message repart de zéro
    relire: tuple  # lire sans rien changer ; vide : ses comptes ne relisent pas
    fil: re.Pattern | None  # ce qui reconnaît, dans ce qu'il écrit, l'identifiant de sa conversation ; None : il s'en passe
    connexion: str  # ce que son propriétaire tape pour s'y connecter


class Connecteur(NamedTuple):
    nom: str  # celui qui s'affiche
    programme: str  # sa commande
    agent: str  # le nom que l'éditeur donne à ce programme
    variable: str  # ce qui lui dit quel dossier prendre
    natif: str  # celui qu'il prend de lui-même, sous le dossier personnel
    habituels: tuple  # où il se pose d'habitude, sous le dossier personnel : le PATH d'un service ne connaît pas ces endroits
    installer: str  # la page de son éditeur qui dit comment l'installer
    lignes: Lignes | None = None  # un connecteur déclaré ; None : l'outil sait lui parler


CLAUDE, CHATGPT, MISTRAL, GEMINI = "claude", "chatgpt", "mistral", "gemini"


def _par_npm(programme):
    """Où se pose un programme que l'on installe avec npm, selon ce qui gère Node sur la machine."""
    return (f".nvm/versions/node/*/bin/{programme}", f".local/bin/{programme}", f".npm-global/bin/{programme}", f".volta/bin/{programme}", f".bun/bin/{programme}")


CONNECTEURS = {
    CLAUDE: Connecteur("Claude", "claude", "Claude Code", "CLAUDE_CONFIG_DIR", ".claude", (".local/bin/claude", *_par_npm("claude")), "https://code.claude.com/docs"),
    CHATGPT: Connecteur("ChatGPT", "codex", "Codex", "CODEX_HOME", ".codex", _par_npm("codex"), "https://developers.openai.com/codex"),
    MISTRAL: Connecteur("Mistral", "vibe", "Vibe", "VIBE_HOME", ".vibe", (".local/bin/vibe",), "https://docs.mistral.ai/mistral-vibe"),
    # Antigravity n'a pas de variable pour son dossier : un second compte a son propre dossier personnel (comptes.py, `env`).
    GEMINI: Connecteur("Gemini", "agy", "Antigravity", "HOME", ".gemini", (".local/bin/agy",), "https://antigravity.google/docs"),
}  # fmt: skip

NOM_RE = re.compile(r"[a-z][a-z0-9]{0,20}")  # l'identifiant d'un compte, ou d'un connecteur déclaré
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


# ── Les programmes ────────────────────────────────────────────────────────────────────────────


def _numeros(chemin):
    """Les nombres d'un chemin : « node/v22.4.0 » se range après « node/v9.11.2 », pas avant."""
    return [int(n) for n in re.findall(r"\d+", chemin)]


def chercher(voulu, regle, domicile, chemin=None):
    """Le programme de ce connecteur, ou None s'il n'est pas sur cette machine : tout ce qui s'en sert doit savoir s'en passer.
    Celui des réglages s'il y en a un ; sinon celui du PATH ; sinon le plus récent des endroits où il se pose d'habitude. `chemin` : un
    autre PATH que celui de ce processus."""
    if regle:
        return shutil.which(regle, path=chemin)  # un nom ou un chemin ; None s'il ne mène à aucun programme
    connu = CONNECTEURS[voulu]
    trouve = shutil.which(connu.programme, path=chemin)
    if trouve:
        return trouve
    for motif in connu.habituels:
        for chemin in sorted(glob.glob(f"{domicile}/{motif}"), key=_numeros, reverse=True):
            if shutil.which(chemin):
                return chemin
    return None


CHAMP = re.compile(r"\{(message|modele|effort|fil|tache|dossier)\}")  # ce que l'outil remplit dans une ligne


def arguments(ligne, **valeurs):
    """Les arguments d'une ligne, remplis. Celui dont la valeur manque s'en va, avec l'option qui l'annonce : sans modèle choisi,
    `"--model", "{modele}"` ne laisse ni l'un ni l'autre."""
    out, annonce = [], False  # `annonce` : le dernier argument mis est une option, qui attend celui-ci
    for arg in ligne:
        champs = CHAMP.findall(arg)
        if all(valeurs.get(champ) for champ in champs):
            out.append(CHAMP.sub(lambda m: str(valeurs[m[1]]), arg))
            annonce = arg.startswith("-") and not champs
        else:
            if annonce and CHAMP.fullmatch(arg):
                out.pop()
            annonce = False
    return out


def _ligne(dits):
    return tuple(x for x in dits if isinstance(x, str)) if isinstance(dits, list) else ()


def _declare(nom, declare):
    """Le connecteur que décrit cette table ; ValueError : ce qui lui manque pour servir."""
    if not NOM_RE.fullmatch(nom) or nom in (*CONNECTEURS, CODEX, GITHUB):
        raise ValueError("ce nom est pris, ou n'est pas une minuscule suivie de minuscules ou de chiffres")
    programme, fil = declare.get("programme"), declare.get("fil") or ""
    if not isinstance(programme, str) or not programme.strip():
        raise ValueError("il lui faut `programme`, la commande à lancer")
    lignes = {"commencer": _ligne(declare.get("commencer")), "reprendre": _ligne(declare.get("reprendre")), "relire": _ligne(declare.get("relire"))}
    if not lignes["commencer"]:
        raise ValueError("il lui faut `commencer`, les arguments du premier message")
    sans = [cle for cle, ligne in lignes.items() if ligne and not any("{message}" in arg for arg in ligne)]
    if sans:
        raise ValueError(f"`{sans[0]}` doit contenir {{message}}, là où va ce qu'on lui dit")
    try:
        motif = re.compile(fil) if isinstance(fil, str) and fil else None
    except re.error as exc:
        raise ValueError(f"`fil` n'est pas une expression régulière : {exc}") from None
    if motif and not motif.groups:
        raise ValueError("`fil` doit avoir un groupe, l'identifiant de la conversation : 'session: (\\S+)'")
    if not motif and any("{fil}" in arg for arg in lignes["reprendre"]):
        raise ValueError("`reprendre` demande {fil} : dis dans `fil` comment le reconnaître dans ce que le programme écrit")
    affiche = _texte(declare.get("nom")) or nom.capitalize()
    dossier = _texte(declare.get("dossier"), 200).strip("/") or f".{nom}"
    installer = _texte(declare.get("installer"), 300)
    return Connecteur(affiche, programme.strip(), _texte(declare.get("agent")) or affiche, _texte(declare.get("variable"), 80) or "HOME", dossier, (f".local/bin/{programme.strip()}",),
                      installer if installer.startswith("https://") else "", Lignes(**lignes, fil=motif, connexion=_texte(declare.get("connexion"), 200)))  # fmt: skip


def declarer(ecrits):
    """Ajoute aux connecteurs ceux des réglages (`[connecteurs.<nom>]`). Rend {nom: pourquoi} de ceux qui ne peuvent pas servir."""
    refus = {}
    for nom, declare in ecrits.items():
        try:
            CONNECTEURS[nom] = _declare(nom, declare if isinstance(declare, dict) else {})
        except ValueError as exc:
            refus[nom] = str(exc)
    return refus


def peut_relire(voulu):
    """Ses comptes savent-ils lire sans rien changer ? Un connecteur déclaré le dit par sa ligne `relire`."""
    lignes = CONNECTEURS[voulu].lignes
    return lignes is None or bool(lignes.relire)


# ── Les comptes ───────────────────────────────────────────────────────────────────────────────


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
    """{identifiant: Compte}, dans l'ordre où ils sont écrits. `ecrits` : `[comptes.<nom>]` ; `codex` : la section `[codex]` si elle
    sert, sinon None ; `poses` : ce que la page a ajouté ({"comptes": {identifiant: …}, "retouches": {dossier: {nom, sigle, defaut}}}).

    Aucun compte n'est ajouté à ceux-là : une installation qui n'a que Gemini n'a que lui. Le fichier passe devant la page : un compte
    ajouté qui prendrait son identifiant ou son dossier est ignoré. Un nom, un sigle ou un défaut changé dans la page passe devant celui
    du fichier : c'est le dernier que le propriétaire a dit. Il est rangé par DOSSIER, car deux projets d'une même page peuvent nommer
    autrement le même compte."""
    retouches = poses.get("retouches") if isinstance(poses.get("retouches"), dict) else {}
    ajoutes = poses.get("comptes") if isinstance(poses.get("comptes"), dict) else {}
    lus = [(ident, x, "fichier") for ident, x in ecrits.items() if isinstance(x, dict) and NOM_RE.fullmatch(ident) and ident not in (CODEX, GITHUB) and x.get("connecteur", CLAUDE) in CONNECTEURS]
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
    return out
