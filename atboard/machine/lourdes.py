"""Le verrou des traitements lourds : qui le tient, qui l'attend. Un PROTOCOLE ouvert, que tout script du projet peut suivre.

Sur une petite machine d'agents, deux compilations à la fois suffisent à tout étouffer. Ce qui pèse (build, tests, contrôle de
types…) passe donc l'un après l'autre derrière un verrou, ou à autant que la machine en porte (`[charge] lourds`) ; la page montre
qui le tient, qui l'attend et ce qui vient de finir.

Le plus simple : `atboard lourd <commande>` (machine/passage.py) attend son tour, lance la commande et fait tout ce qui suit. Un
projet n'a rien à écrire. L'outil, lui, ne met rien sous ce verrou de lui-même et ne connaît la commande d'aucun projet : il lit
trois fichiers, qu'un script peut aussi tenir lui-même (lisibles du compte qui fait tourner l'outil).

    reglages.VERROU        le verrou : /run/lock/atboard-heavy.lock, le même pour tous les projets de la machine (réglage
                           `[chemins] verrou` ; la variable d'environnement HEAVY_LOCK l'emporte, là où l'outil la reçoit)
    reglages.DETENTEUR     qui le tient : le même chemin, « .holder » à la place de « .lock »
    reglages.TRAITEMENTS   ce qui est fini, une ligne JSON par traitement : traitements.jsonl dans le dossier d'état
                           (/var/lib/<préfixe>-taches, réglage `[chemins] etat`)

Ce que fait un script, dans l'ordre :

1. ATTENDRE SON TOUR. Ouvrir le verrou (le créer s'il manque) et y prendre un `flock` exclusif BLOQUANT :
   `exec 9>>"$VERROU"; flock 9` dans un shell, `fcntl.flock(f, fcntl.LOCK_EX)` en Python. Le noyau dit alors qui attend
   (/proc/locks) ; une boucle de `LOCK_NB` attend aussi bien, mais la page ne la voit pas. Qui le tient pendant ce temps :
   la ligne de DETENTEUR, si le verrou est pris.
2. S'ANNONCER, le verrou obtenu. Écrire UNE ligne dans un fichier voisin, puis le renommer sur DETENTEUR (jamais une moitié) :
       pid<TAB>heure UTC<TAB>libellé            12345<TAB>14:03:22<TAB>tests : site, serveur
   Le pid est celui d'un processus qui vit jusqu'à la fin du traitement ; l'heure (HH:MM:SS) sert à qui lit le fichier à la
   main, la page prend la date du fichier. Il ne s'efface jamais : c'est le noyau qui dit si le verrou est tenu. Sans
   annonce, ou si le processus annoncé n'est plus là, la page dit « Tâche lourde », sans durée ni mémoire.
3. TRAVAILLER dans ce processus ou dans ses fils, le verrou gardé ouvert : leur mémoire et leur temps de calcul sont ceux du
   traitement, le worktree où ils tournent dit sa tâche (hors de ce projet, aucune : la file est aussi celle des autres). Tant
   qu'aucun fils ne travaille (un `sleep` n'est pas un travail) et que lui-même n'a rien calculé, la page dit « mémoire ? » :
   c'est là qu'un script attend de la mémoire, s'il le fait.
4. NOTER SA FIN, puis fermer le verrou. Ajouter une ligne à TRAITEMENTS (ouvert en ajout) :
       {"pid": 12345, "debut": 1893456000.0, "fin": 1893456082.5, "quoi": "tests : site, serveur", "dossier": "/…/ma-tache", "code": 0}
   `pid`, celui de l'annonce, et `debut`, la date de son fichier du détenteur : c'est à eux deux (la date à la seconde) que le service
   de la machine voit que la ligne est écrite. `quoi` : son libellé ; `dossier` : là où il a travaillé ; `code` : comment il a fini
   (0 : réussi ; 137 : tué par son plafond de mémoire ; 75 : rien lancé, faute de mémoire ; 128 et plus : coupé ; tout autre :
   en échec ; 5 pour des tests : aucun n'a tourné). Sans cette ligne, le service note lui-même le traitement, sans résultat,
   quand le processus annoncé finit, et seulement s'il l'a vu : il regarde toutes les 20 s (machine/termines.py).

PLUSIEURS À LA FOIS, si `[charge] lourds` dépasse 1 : une place chacun. La première est le verrou ci-dessus ; la place N est le même
chemin, « -N » devant son extension (`atboard-heavy-2.lock`, et son `.holder`). Deux projets qui n'en disent pas autant : le plus grand nombre
l'emporte. Un script qui ne connaît que la première reste juste : il n'attend qu'elle. `atboard lourd` prend la première place libre, à son
tour : un seul cherche, celui qui tient le verrou de la file (`.queue` à la place de « .lock »), et les autres, même s'ils arrivent quand une
place se libère, attendent derrière lui, dans l'ordre.

LA MÉMOIRE AVANT LA PLACE. La première place se prend dès qu'elle est libre, sans condition : qui attend finit donc toujours par passer.
Les suivantes, `atboard lourd` ne les prend que s'il reste assez de mémoire : la réserve (`[charge] reserve`), ce que la commande dit
qu'il lui faut (`--memoire 1500`, en Mo) et ce que les autres ont annoncé de même sans l'avoir encore pris.

LES COURTES D'ABORD. Une commande courte (`--court`, ou une durée habituelle sous `COURTE`) a sa file à elle (`-court.queue`) et, en plus des places de
tous, une place où aucune longue ne va (`-court.lock` et son `.holder`), toujours si la mémoire la porte. Avec `[charge] lourds = 1`, ni l'une ni
l'autre n'existe, et la mémoire ne se regarde pas : une seule passe à la fois.

LE LIBELLÉ est ce que la page affiche, coupé à 40 caractères. Il se lit sans session (/traitements.json) : jamais un secret,
jamais les mots d'une consigne. Le même d'une fois à l'autre : c'est par libellé que la page apprend la durée habituelle.

    « genre : précision »    un genre de GENRES, seul ou devant : `build : le site` s'affiche « Build · le site »
    une ligne de commande    `env CI=1 npx eslint src` : l'outil s'y reconnaît comme hors du verrou (machine/processus.py),
                             le nom du script qui la lance devant elle ou non (`mon-script npx eslint src`)
    tout autre texte         affiché tel quel, genre « autre »

TANT QU'IL ATTEND son tour, un script n'a encore rien annoncé : la page lit ce que sa ligne de commande dit qu'il lancera,
sinon son nom de programme ; jamais une variable, un argument ni le texte donné à un shell. Un projet peut donner à ses scripts le libellé
à montrer pendant l'attente, par leur nom (réglage `[machine] scripts` : `{ "mes-tests.sh" = "tests : app" }`), dans la même forme que
ci-dessus.

Le genre sert à trois choses : comparer une durée à l'habitude (machine/termines.py), dire qu'aucun test n'a tourné, et
nommer du même mot le travail que la page signale « hors verrou » quand il tourne à côté (build, types, tests, lint).
"""

import os
import re
import shlex
import time
from typing import NamedTuple

from atboard.machine import processus, rattachement
from atboard.socle import commun, reglages

GENRES = processus.GENRES  # ceux qu'un libellé peut annoncer
COMMANDE = "lourd"  # celle de l'outil qui fait passer une commande (atboard/commandes.py)
ENVELOPPES = {"env": processus.LANCEURS["env"], "nice": ("", "n"), "timeout": ("", "ks")}  # devant une commande : `env X=1 nice -n 10 timeout 600 …`
DUREE = re.compile(r"[\d.]+[smhd]?")  # celle de `timeout`
PATIENTS = ("sleep", "awk", "flock")  # ce qu'un script fait tourner pendant qu'il attend : pas son travail
CALCUL = 1  # en secondes de processeur, fils finis compris : en dessous, le détenteur n'a encore rien calculé
LIBELLE = 40
INCONNUE = "Tâche lourde"  # ce qu'on en dit quand rien ne la nomme
COURTE = 120  # en secondes : une commande qui finit d'ordinaire avant n'attend pas derrière les longues
TAILLE = re.compile(r"(\d+)\s*([MG]?)o?", re.IGNORECASE)  # « 1500 » (des Mo), « 1500M », « 2G »


class Demande(NamedTuple):
    """Ce que disent les arguments d'`atboard lourd`."""

    quoi: str  # son libellé
    commande: list
    memoire: int | None = 0  # Mo qu'il lui faut ; None : une taille qui ne se lit pas
    court: bool = False


def places():
    """[(verrou, détenteur)], une par traitement admis à la fois. La première est celle que tout script connaît."""
    base, fin = os.path.splitext(reglages.VERROU)
    return [(reglages.VERROU, reglages.DETENTEUR), *((f"{base}-{n}{fin}", f"{base}-{n}.holder") for n in range(2, reglages.LOURDS + 1))]


def place_courte():
    """Celle, en plus, où ne va aucune commande longue. Avec une seule place à la fois, il n'y en a pas."""
    base, fin = os.path.splitext(reglages.VERROU)
    return [(f"{base}-court{fin}", f"{base}-court.holder")] if reglages.LOURDS > 1 else []


def toutes():
    """Tout ce qui peut être tenu : ce que suivent la page et le service de la machine."""
    return [*places(), *place_courte()]


def file_d_attente(court=False):
    """Le verrou de ceux qui prendront la première place libre : celui qui le tient cherche, les autres attendent derrière lui. Les courtes ont le leur."""
    return os.path.splitext(reglages.VERROU)[0] + ("-court.queue" if court else ".queue")


def _table(chemin):
    """([pid de qui tient ce verrou], [pid de ceux qui l'attendent]), lus dans la table des verrous du noyau : le fichier du détenteur,
    lui, n'est jamais effacé."""
    try:
        inode = str(os.stat(chemin).st_ino)
    except OSError:
        return [], []
    tenu, attendent = [], []
    for line in commun.lire("/proc/locks", 1 << 20).splitlines():
        fields = line.split()
        bloque = "->" in fields  # « 1: -> FLOCK … » : il attend celui de la ligne d'avant
        fields = [f for f in fields if f != "->"]
        if len(fields) > 5 and fields[1] == "FLOCK" and fields[5].rsplit(":", 1)[-1] == inode and fields[4].lstrip("-").isdigit():
            (attendent if bloque else tenu).append(int(fields[4]))
    return tenu, attendent


def verrou_pris(verrou=None):
    """Quelqu'un tient-il ce verrou (sans rien dire : celui de la première place) ?"""
    return bool(_table(verrou or reglages.VERROU)[0])


def detenteur(annonce=None):
    """(pid, prise du verrou, libellé) du dernier preneur de cette place (sans rien dire : la première) ; None s'il ne s'est pas annoncé."""
    fichier = annonce or reglages.DETENTEUR
    parts = commun.lire(fichier).rstrip("\n").split("\t", 2)
    try:
        return int(parts[0]), os.stat(fichier).st_mtime, parts[2]
    except (ValueError, IndexError, OSError):
        return None


def _nue(mots):
    """Cette ligne de commande, sans ce qui l'enveloppe : ni `env -u X CLE=valeur`, ni `nice -n 10`, ni `timeout -k 5 10m`."""
    mots = list(mots)
    while mots and ((enveloppe := os.path.basename(mots[0])) in ENVELOPPES or "=" in mots[0] or DUREE.fullmatch(mots[0])):
        del mots[0]
        if enveloppe in ENVELOPPES and not processus.sans_options(mots, *ENVELOPPES[enveloppe]):
            return []
    return mots


def _nom(nue):
    """Le nom du programme que lance cette ligne de commande, sinon de ce qui le lance (« bash ») : jamais le texte qu'on lui donne."""
    return processus.programme(nue)[0] or (processus.nommer(nue[0]) if nue else None)


def commande(mots):
    """(genre, titre) de l'outil que lance cette ligne de commande, sans ce qui l'enveloppe ; None s'il ne s'y reconnaît pas."""
    return processus.outil(*processus.programme(_nue(mots)))


def lourde(libelle):
    """(genre, titre) d'un libellé du verrou : « genre : précision », une ligne de commande, ou un texte affiché tel quel."""
    libelle = " ".join(libelle.split())
    dit = processus.annonce(libelle)
    if dit:
        return dit[0], dit[1][:LIBELLE]
    mots = libelle.split()
    # `mon-script npx eslint src` : le script du projet qui passe une commande sous le verrou s'est nommé devant elle.
    return commande(mots) or commande(mots[1:]) or ("autre", libelle[:LIBELLE] or INCONNUE)


def _mo(texte):
    """Une taille écrite, en Mo ; None si elle ne se lit pas."""
    lue = TAILLE.fullmatch(texte.strip())
    return lue and int(lue[1]) * (1024 if lue[2].upper() == "G" else 1)


def demande(args):
    """Ce que disent ces arguments d'`atboard lourd` : [--quoi LIBELLÉ] [--memoire Mo] [--court] [--] commande…. Sans `--quoi`, le genre de ce
    qu'elle lance, sinon le nom de son programme : jamais sa ligne entière, qui se lirait sans session et peut porter un secret."""
    args, dits, court = list(args), {"--quoi": "", "--memoire": "0"}, False
    while args and ((mot := args[0].partition("="))[0] in dits or args[0] == "--court"):
        del args[0]
        if mot[0] not in dits:
            court = True
        elif mot[1]:
            dits[mot[0]] = mot[2]
        else:
            dits[mot[0]] = args.pop(0) if args else ""
    args = args[1:] if args[:1] == ["--"] else args
    genre, titre = commande(args) or (None, None)
    quoi = " ".join(dits["--quoi"].split()) or (genre if genre in GENRES else titre) or _nom(_nue(args)) or (INCONNUE if args else "")
    return Demande(quoi, args, _mo(dits["--memoire"]), court)


def dite(args):
    """(libellé, commande) que donnent ces arguments d'`atboard lourd`."""
    return demande(args)[:2]


def promise(places, procs, fils):
    """Les Mo que ceux qui tiennent ces places ont annoncés (`--memoire`) et n'ont pas encore pris : une suite qui commence n'en montre rien."""
    reste = 0
    for verrou, annonce in places:
        vu = detenteur(annonce) if verrou_pris(verrou) else None
        if vu and vu[0] in procs:
            args = processus.programme(_nue(procs[vu[0]].argv))[1]
            voulue = demande(args[1:]).memoire if args[:1] == [COMMANDE] else 0
            reste += max(0, (voulue or 0) - rattachement.mesure(processus.arbre(vu[0], fils), procs)["mo"])
    return reste


def taches_lourdes(procs, fils):
    """([les traitements qui tiennent une place], les processus à eux)."""
    out, pris = [], set()
    for verrou, annonce in toutes():
        tient, siens = tache_lourde(procs, fils, verrou, annonce)
        out += [tient] if tient else []
        pris |= siens
    return out, pris


def tache_lourde(procs, fils, verrou=None, annonce=None):
    """(le traitement qui tient cette place, les processus à lui) ; (None, ∅) si elle est libre."""
    if not verrou_pris(verrou):
        return None, set()
    found = detenteur(annonce)
    if not found or found[0] not in procs:
        # Tenu sans annonce : celle qui reste, s'il y en a une, est d'un autre, déjà fini. Ni son libellé, ni son heure.
        return rattachement.ligne("autre", INCONNUE, None, verrou=True, pids=[], **rattachement.mesure([], procs), **rattachement.appartenance()), set()
    pid, prise, libelle = found
    genre, nom = lourde(libelle)
    pids = processus.arbre(pid, fils)
    # Le verrou est pris mais rien ne calcule encore, ni un fils ni lui-même : il attend que de la mémoire se libère.
    occupes = [p for p in pids if p != pid and p in procs and procs[p].nom not in PATIENTS]
    attend = not occupes and procs[pid].cpu < CALCUL and time.time() - prise > 5
    path = rattachement.dossier(pid, procs, fils)  # None : il travaille ailleurs, pour un autre projet peut-être. Pas pour la branche principale du nôtre
    return rattachement.ligne(genre, nom, prise, etat="attend_memoire" if attend else "tourne", verrou=True, pids=pids, **rattachement.mesure(pids, procs), **rattachement.appartenance(path)), set(pids)


def _demande(pid, procs):
    """(qui attend, la ligne de commande qui dit ce qu'il lancera) pour ce processus bloqué sur le verrou."""
    argv = procs[pid].argv
    if os.path.basename(argv[0] if argv else "") != "flock":
        return pid, argv
    nomme = next((verrou for verrou, _ in toutes() if verrou in argv[1:-1]), None)
    if nomme:  # `flock <verrou> commande…` : ce qu'il lancera suit le verrou
        suite = argv[argv.index(nomme, 1) + 1 :]
        if suite[0] not in ("-c", "--command") or not suite[1:]:
            return pid, suite
        try:
            return pid, shlex.split(suite[1])  # comme un shell : une valeur entre guillemets reste entière
        except ValueError:
            return pid, []
    parent = procs[pid].ppid  # `flock 9` n'est que l'outil d'un script : c'est le script qui attend
    return (parent, procs[parent].argv) if parent in procs else (pid, argv)


def en_attente(procs, fils, pris):
    """Ceux qui attendent leur tour, bloqués sur le verrou d'une place ou dans la file : le noyau les nomme. Leur libellé n'est pas encore
    écrit : c'est celui que les réglages donnent à ce script (`[machine] scripts`), sinon ce que sa ligne de commande dit qu'il lancera
    (`mon-script npx eslint src` : ESLint), sinon son nom."""
    out, vus = [], set()
    files = [pid for court in (False, True) for rang in _table(file_d_attente(court)) for pid in rang]
    for bloque in [*(pid for verrou, _ in toutes() for pid in _table(verrou)[1]), *files]:
        if bloque not in procs:
            continue
        pid, mots = _demande(bloque, procs)
        if pid in pris or pid in vus:
            continue
        vus.add(pid)
        nue = _nue(mots)
        nom, args = processus.programme(nue)
        annonce = dite(args[1:])[0] if args[:1] == [COMMANDE] else reglages.SCRIPTS_LOURDS.get(nom or "", "").strip()
        genre, titre = lourde(annonce) if annonce else processus.outil(nom, args) or commande(args) or ("autre", (_nom(nue) or procs[pid].nom)[:LIBELLE])
        path = rattachement.dossier(pid, procs, fils)
        out.append(rattachement.ligne(genre, titre, procs[pid].debut, etat="attend", pids=[pid], **rattachement.appartenance(path)))
    return sorted(out, key=lambda x: x["depuis"])
