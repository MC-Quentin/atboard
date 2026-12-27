"""Écrire dans la session vivante : le tmux caché d'`atboard tache` et d'`atboard reprendre`, et sa zone de saisie."""

import collections
import contextlib
import fcntl
import os
import re
import subprocess
import time

from atboard.conversations import dialogue, jointes
from atboard.moteurs import boite
from atboard.socle import reglages

HORS_TMUX = "cette session tourne dans l'app Claude : écris-lui là-bas"
DIALOGUE = "l'agent attend une réponse dans l'app Claude"
BROUILLON = "un brouillon occupe déjà la saisie de l'agent : écris-lui dans l'app Claude"
PAS_PARTI = "le message est resté dans la saisie de l'agent : vérifie dans l'app Claude"
PAS_CONFIRME = "envoi non confirmé, un dialogue s'est ouvert : vérifie dans l'app Claude"
Saisie = collections.namedtuple("Saisie", "texte brouillon")  # tout ce qui s'y voit ; sans le texte d'exemple atténué
SGR = re.compile(r"\x1b\[([0-9;:]*)m")
ECHAPPEMENT = re.compile(r"\x1b(?:\[[0-9;:?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[()][0-9A-B]|.)")


def tmux(*args, entree=None):
    # -u : sans locale UTF-8 (une unité systemd), tmux rendrait « ❯ » et « ─ » en « _ ».
    return subprocess.run(["tmux", "-u", "-S", reglages.SOCK, *args], input=entree, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=15)  # fmt: skip


def joignable(nom):
    """La tâche a une session dans le tmux caché."""
    if not jointes.NOM_RE.match(nom or ""):
        return False
    try:
        return tmux("has-session", "-t", f"={nom}").returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@contextlib.contextmanager
def verrou(nom):
    """Deux messages simultanés (page, commande) se mêleraient dans la saisie ; une fermeture couperait un envoi."""
    with open(f"{os.path.dirname(reglages.SOCK)}/{nom}.saisie", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _styles(ligne):
    """[(caractère, atténué, inversé)] d'une ligne de `capture-pane -e`."""
    out, pos, faible, gris, inverse = [], 0, False, False, False
    while pos < len(ligne):
        if ligne[pos] != "\x1b":
            out.append((ligne[pos], faible or gris, inverse))
            pos += 1
            continue
        m = SGR.match(ligne, pos)
        if not m:
            autre = ECHAPPEMENT.match(ligne, pos)
            pos = autre.end() if autre else pos + 1
            continue
        pos = m.end()
        codes = [int(c) if c.isdigit() else 0 for c in re.split(r"[;:]", m.group(1))]
        while codes:
            c = codes.pop(0)
            if c == 0:
                faible = gris = inverse = False
            elif c == 2:
                faible = True
            elif c == 22:
                faible = False
            elif c in (7, 27):
                inverse = c == 7
            elif c == 90:
                gris = True
            elif 30 <= c <= 37 or c == 39 or 91 <= c <= 97:
                gris = False
            elif c in (38, 48, 58):  # couleur étendue : ses paramètres ne sont pas des attributs (38;5;2 = vert)
                n = 2 if codes[:1] == [5] else 4
                params, codes = codes[:n], codes[n:]
                if c == 38:
                    gris = len(params) == 2 and (232 <= params[1] <= 250 or params[1] == 8)
    return out


def _trait(ligne):
    """Une ligne de ─ (le nom de la session peut y être écrit)."""
    ligne = ligne.strip()
    return ligne.startswith("─") and ligne.count("─") >= 10


def _lire_ecran(ecran):
    """(la zone de saisie, le dialogue ouvert) d'un écran de Claude Code ; un dialogue prend les touches, même si la zone de
    saisie reste dessinée dessous : elle vaut alors None, comme quand il la remplace, ou au démarrage."""
    return _lire_tout(ecran)[:2]


def _lire_tout(ecran):
    """… et les lignes du panneau ouvert à côté de la conversation, avec celles où est la saisie, pour savoir qui a le clavier.

    La saisie est la dernière ligne « ❯ » de l'écran, collée sous une ligne de ─ et fermée par une autre. Le « ❯ 1. Yes »
    d'une demande d'autorisation n'est pas ainsi encadré : y envoyer une touche l'accepterait."""
    styles = [_styles(l) for l in ecran.split("\n")]
    nues = ["".join(c for c, _, _ in l) for l in styles]
    bord = dialogue.bord(nues)
    cote = [l[k + 1 :] for l, k in zip(nues, bord, strict=False)]
    for n, k in enumerate(bord):  # ce que montre le panneau n'est ni la conversation, ni un dialogue
        styles[n], nues[n] = styles[n][:k], nues[n][:k]
    fleches = [i for i, l in enumerate(nues) if l.lstrip().startswith("❯")]
    for i in reversed(fleches):
        if i == 0 or not _trait(nues[i - 1]):
            continue
        bas = next((j for j in range(i + 1, len(nues)) if _trait(nues[j])), None)
        ouvert = dialogue.lire(nues[: i - 1], 3) or dialogue.lire(nues[(bas or i) + 1 :], 6)
        if ouvert or bas is None or fleches[-1] > bas:
            return None, ouvert, cote, None
        zone = styles[i:bas]
        zone[0] = zone[0][next(k for k, c in enumerate(zone[0]) if c[0] == "❯") + 1 :]
        texte = "\n".join("".join(c for c, _, _ in l) for l in zone).strip()
        net = [(c, inv) for l in zone for c, faible, inv in l if not faible and not c.isspace()]
        exemple = len(net) == 1 and net[0][1] and len(texte) > 1  # le curseur, posé sur la 1re lettre de l'exemple
        return Saisie(texte, "" if exemple else "".join(c for c, _ in net)), None, cote, range(i, bas)
    return None, dialogue.lire(nues, 6), cote, None


def _regarder(nom):
    vu = tmux("capture-pane", "-p", "-e", "-t", f"={nom}:")
    if vu.returncode != 0:
        return None, None
    saisie, ouvert, cote, ici = _lire_tout(vu.stdout)
    if saisie and cote:  # deux endroits où écrire : la touche va là où est le curseur du terminal
        visible, _, y = tmux("display-message", "-p", "-t", f"={nom}:", "#{cursor_flag} #{cursor_y}").stdout.strip().partition(" ")
        if visible != "1" or not y.isdigit() or int(y) not in ici:
            return None, dialogue.panneau(cote)
    return saisie, ouvert


def voir_saisie(nom):
    return _regarder(nom)[0]


def attendre(essai, delai, pas=0.1):
    """Le premier résultat vrai d'`essai` avant `delai` secondes, sinon le dernier."""
    fin = time.monotonic() + delai
    while True:
        vu = essai()
        if vu or time.monotonic() >= fin:
            return vu
        time.sleep(pas)


def _refermer(nom, conseil):
    """Échap sur un conseil de Claude Code, une fois prouvé que c'est bien lui qui reçoit les touches : la flèche y déplace le
    curseur. Sur un texte qui lui ressemble, Échap couperait l'agent en plein travail."""
    tmux("send-keys", "-t", f"={nom}:", "Down")
    if not attendre(lambda: (d := _regarder(nom)[1]) and d.titre == conseil.titre and d.ici != conseil.ici, 1.5):
        return False
    tmux("send-keys", "-t", f"={nom}:", "Escape")
    return attendre(lambda: (d := _regarder(nom)) and (d[0] or d[1] and d[1].titre != conseil.titre), 2)


def _reprendre_le_clavier(nom):
    """Échap, dans le panneau qui l'a pris : il reste ouvert, et la preuve est le curseur revenu dans la saisie."""
    if not attendre(lambda: (p := _regarder(nom)[1]) and isinstance(p, dialogue.Panneau) and p.rend, 0.5):  # l'écran se redessinait
        return bool(voir_saisie(nom))
    tmux("send-keys", "-t", f"={nom}:", "Escape")
    return bool(attendre(lambda: voir_saisie(nom), 2))


def degager(nom):
    """(la saisie, None) si la session peut recevoir des touches, sinon (None, le dialogue ouvert s'il se reconnaît). Les
    conseils connus sont refermés au passage, et un panneau rend le clavier ; tout le reste attend le propriétaire."""
    for _ in range(3):  # un conseil peut en cacher un autre
        saisie, ouvert = attendre(lambda: vu if any(vu := _regarder(nom)) else None, 1.5) or (None, None)
        if isinstance(ouvert, dialogue.Panneau):
            suite = _reprendre_le_clavier(nom)
        else:
            suite = bool(ouvert) and dialogue.est_conseil(ouvert) and _refermer(nom, ouvert)
        if not suite:
            break
    return saisie, ouvert


def prete(nom):
    """None si la session attend un message, sinon pourquoi on ne peut rien y écrire."""
    saisie, ouvert = degager(nom)  # l'écran se redessine : un cadre absent un instant n'est pas un dialogue
    if ouvert:
        return dialogue.dire(ouvert)
    if not saisie:
        return DIALOGUE if joignable(nom) else HORS_TMUX
    return BROUILLON if saisie.brouillon else None


def libre(nom):
    """La session prendrait-elle un message maintenant ?"""
    if boite.tenue(nom):  # un autre programme que Claude Code : ni dialogue, ni brouillon
        return True
    try:
        with verrou(nom):
            return prete(nom) is None
    except (OSError, subprocess.SubprocessError):
        return False


def propre(texte):
    """Sans caractère de commande : Échap fermerait un collage et taperait la suite, un octet nul arrêterait un lancement."""
    texte = texte.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "  ")
    return re.sub(r"[\x00-\x09\x0b-\x1f\x7f-\x9f]", "", texte).strip()


def en_message(texte):
    """Un texte que Claude Code prend tel quel : au début, « / », « ! », « # » ou « & » en feraient une commande, « - »
    une option au lancement. Un mot devant, plutôt qu'une espace que certaines versions retirent avant de regarder."""
    texte = propre(texte)
    return f"Consigne :\n{texte}" if texte and not re.match(r"[\w«“\"'(]", texte) else texte


def _serre(texte):
    return re.sub(r"\s+", "", texte)


def _est_a_nous(saisie, texte):
    """La saisie montre bien ce message (replié sur l'écran, ou résumé en « [Pasted text #1 +12 lines] »)."""
    if not saisie:
        return False
    lignes, tout = [l for l in map(_serre, saisie.texte.split("\n")) if l], _serre(texte)
    dedans = sum(l in tout or "[Pastedtext#" in l for l in lignes)
    return dedans > 0 and len(lignes) - dedans <= 1  # une ligne d'indication du CLI au plus


def envoyer(nom, message):
    """Écrit ce message à l'agent dont la session tourne. None s'il est parti, sinon pourquoi il ne l'est pas."""
    texte = en_message(message or "")
    if not texte:
        return "message vide"
    if not joignable(nom):
        return HORS_TMUX
    if boite.tenue(nom):
        return boite.ecrire(nom, propre(message))
    if re.search(r"(?:^|\s)[@/#]\S*$", texte):
        texte += " "  # la liste de complétions ouverte sur ce dernier mot prendrait la touche Entrée
    try:
        with verrou(nom):
            return _ecrire(nom, texte)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"session injoignable ({exc.__class__.__name__})"


def _ecrire(nom, texte, a_nous=None):
    a_nous = a_nous or _est_a_nous
    if refus := prete(nom):
        return refus
    tampon, cible = f"atboard-{os.getpid()}-{time.monotonic_ns()}", f"={nom}:"
    coller = ("paste-buffer", "-p", "-d", "-b", tampon, "-t", cible)
    for args, entree in ((("load-buffer", "-b", tampon, "-"), texte), (coller, None)):
        fait = tmux(*args, entree=entree)
        if fait.returncode != 0:
            return f"session injoignable ({fait.stderr.strip()[-200:]})"

    def collee():
        """Le message est affiché en entier (deux captures égales) : Entrée pendant le collage serait perdue."""
        avant = voir_saisie(nom)
        time.sleep(0.15)
        return a_nous(avant, texte) and voir_saisie(nom) == avant

    def constat():
        """Le message n'est pas parti, ou rien ne le prouve : la raison."""
        saisie, ouvert = degager(nom)
        if ouvert:
            return f"envoi non confirmé, {dialogue.dire(ouvert)}"
        if not saisie:
            return PAS_CONFIRME if joignable(nom) else HORS_TMUX
        return PAS_PARTI if saisie.brouillon else None

    if not attendre(collee, 6):
        return constat() or PAS_PARTI
    for _ in range(2):  # une complétion ouverte mange la première Entrée
        if not a_nous(degager(nom)[0], texte):  # un dialogue s'est ouvert : Entrée y choisirait « Yes »
            break
        tmux("send-keys", "-t", cible, "Enter")
        if attendre(lambda: (s := voir_saisie(nom)) and not s.brouillon, 2.5):
            return None
    return constat()


def _est_la_commande(saisie, texte):
    """La saisie tient cette commande. À sa suite, le CLI écrit en gris ce qu'elle attend (« <optional…> ») : seul compte ce
    qui est tapé."""
    return _est_a_nous(saisie, texte) or (bool(saisie) and _serre(saisie.brouillon or "") == _serre(texte))


def commander(nom, commande):
    """Lance « /nom la suite » (voir commande_de) dans la session qui tourne. None, ou pourquoi elle n'est pas partie."""
    if not joignable(nom):
        return HORS_TMUX
    try:
        with verrou(nom):
            # Sans suite, la liste de complétions reste ouverte sur le nom et prendrait la touche Entrée : une espace la ferme.
            return _ecrire(nom, commande if " " in commande else commande + " ", _est_la_commande)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"session injoignable ({exc.__class__.__name__})"
