"""Un passage, du départ à l'issue : la copie du commit part dans l'enveloppe, ce qu'elle dit va au journal, sa fin est jugée ici.

Tourne dans une unité à lui (`unite`), que la page ou le suivi lance et arrête. L'enveloppe est une seconde unité, liée à la première : arrêter
l'une arrête l'autre. Sur cette machine, elle attend son tour par `atboard lourd`, comme tout traitement lourd."""

import collections
import contextlib
import os
import re
import secrets
import subprocess
import sys
import threading
import time

from atboard.ci import copie, enveloppe, passages
from atboard.ci.passages import DELAI, ECHOUE, EN_COURS, IMPOSSIBLE, REUSSI
from atboard.socle import ajustes, commun, reglages

JOURNAL_MAX = 8 << 20  # octets ; au-delà, la suite du passage n'est plus gardée
LIGNE = 1 << 16
ATTENTE = 6 * 3600  # secondes : le temps qu'un passage peut attendre son tour, en plus de sa durée
RESULTAT = re.compile(r"Finished with result: ([\w-]+)")  # ce que systemd-run dit de l'unité, sur sa sortie d'erreur


def unite(sha):
    return f"{reglages.PREFIXE}-tests-{sha[:12]}"


def unite_enveloppe(sha):
    return f"{reglages.PREFIXE}-tests-env-{sha[:12]}"


def demarrer(sha, *commande):
    """Lance cette commande `atboard`, qui fera le passage, dans son unité. RuntimeError : systemd a refusé."""
    commun.run(["systemd-run", f"--unit={unite(sha)}", f"--description={reglages.NOM} — tests d'une PR", "--collect", "--quiet", f"--slice={reglages.SLICE}",
                f"--setenv=HOME={reglages.DOMICILE}", f"--setenv=PATH={os.environ.get('PATH', os.defpath)}",
                *([f"--setenv=ATBOARD_CONFIG={reglages.CONFIG}"] if reglages.CONFIG else []),
                "-p", "Nice=10", "-p", "MemoryMax=400M", "-p", "TimeoutStopSec=40", "-p", f"RuntimeMaxSec={ajustes.valeur('tests.delai') * 60 + ATTENTE}",
                sys.executable, reglages.COMMANDE, *commande], timeout=30)  # fmt: skip


def couper(sha):
    """Arrête l'unité de ce passage, et son enveloppe avec elle ; rien si elle ne tourne plus."""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(["systemctl", "stop", "--no-block", f"{unite(sha)}.service"], capture_output=True, timeout=20)


def _ici(sha, quoi):
    """La ligne qui fait passer l'enveloppe sur cette machine, à son tour."""
    return [sys.executable, reglages.COMMANDE, "lourd", "--quoi", quoi, "--", *enveloppe.argv(unite_enveloppe(sha), f"{unite(sha)}.service")]


def _juger(code, fin, phase, erreurs):
    """(état, ce qu'on en dit) d'un passage fini. Réussi demande les deux : la commande a rendu 0, et son enveloppe aussi."""
    resultat = next((m[1] for ligne in reversed(erreurs) if (m := RESULTAT.search(ligne))), "")
    if not phase:
        return IMPOSSIBLE, "rien n'a tourné : " + (next((x for x in reversed(erreurs) if x and not RESULTAT.search(x)), "") or f"code {code}")[-300:]
    if resultat == "timeout":
        return DELAI, f"pas finis au bout de {ajustes.valeur('tests.delai')} min, la durée permise"
    if resultat == "oom-kill" or fin == 137:
        return ECHOUE, f"arrêtés : la mémoire permise ne suffit pas ({reglages.TESTS_MEMOIRE})"
    if fin is None:
        return IMPOSSIBLE, "coupés avant la fin"
    if fin == 0 and code == 0:
        return REUSSI, ""
    dit = f"code {fin or code}" + (", un programme introuvable" if fin == 127 else "")
    return ECHOUE, f"la préparation a échoué ({dit})" if phase == "preparation" else dit


def _envoyer(projet, entete, entree):
    """L'enveloppe peut finir sans avoir tout lu : ce n'est pas à cette copie de le dire."""
    with contextlib.suppress(OSError):
        with entree:
            entree.write(entete)
            copie.envoyer(projet, entree)


def _lire(sortie, journal, jeton, dire):
    """Le journal, ligne à ligne ; les mots de l'enveloppe, eux, vont à `dire`."""
    ecrits, marque = 0, jeton.encode()
    while ligne := sortie.readline(LIGNE):
        if ligne.startswith(marque):
            dire(*ligne.decode(errors="replace").split()[1:3])
        elif ecrits < JOURNAL_MAX:
            ecrits += journal.write(ligne)
            journal.flush()
            if ecrits >= JOURNAL_MAX:
                journal.write("\n[la suite n'est pas gardée : journal trop long]\n".encode())


def passer(sha, voulue, ligne, env=None):
    """Fait ce passage et rend {etat, dit, code, risque, risque_par, fin}. `ligne` : la commande qui ouvre l'enveloppe, ici ou ailleurs ; `env` : le sien."""
    jeton, vu, erreurs = secrets.token_hex(16), {"phase": "", "fin": None, "risque": ""}, collections.deque(maxlen=30)

    def dire(mot="", valeur=""):
        if mot == "depart":
            vu["phase"] = "tests"
            passages.noter(sha, etat=EN_COURS, debut=time.time())
        elif mot in ("preparation", "tests"):
            vu["phase"] = mot
            passages.noter(sha, phase=mot)
        elif mot == "risque" and valeur in reglages.RISQUES:
            vu["risque"] = valeur
        elif mot == "fin" and valeur.isdigit():
            vu["fin"] = int(valeur)

    with copie.de(sha) as projet, open(os.open(passages.journal(sha), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as journal:
        enfant = subprocess.Popen(ligne, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env or {**os.environ, "LC_ALL": "C"}, cwd="/")
        fils = [threading.Thread(target=_envoyer, args=(projet, enveloppe.entree(jeton, voulue.commande, voulue.preparer), enfant.stdin), daemon=True),
                threading.Thread(target=lambda: erreurs.extend(x.decode(errors="replace").strip() for x in enfant.stderr), daemon=True)]  # fmt: skip
        for fil in fils:
            fil.start()
        try:
            _lire(enfant.stdout, journal, jeton, dire)
            code = enfant.wait()
        except BaseException:  # l'unité s'arrête : ce qu'elle a lancé aussi
            enfant.terminate()
            raise
        fils[1].join(5)
        enfant.stdout.close()
        enfant.stderr.close()
    etat, dit = _juger(code, vu["fin"], vu["phase"], list(erreurs))
    return {"etat": etat, "dit": dit, "code": vu["fin"] if vu["fin"] is not None else code, "risque": voulue.risque or vu["risque"], "risque_par": "module" if voulue.risque else "commande", "fin": time.time()}


def ici(sha, voulue, quoi):
    return passer(sha, voulue, _ici(sha, quoi))
