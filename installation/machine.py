"""Ce que l'installation fait à la machine : poser un fichier, un lien, un dossier, lancer une commande.

À blanc, chaque geste est DIT et rien n'est fait. Pour de vrai, chaque geste retient comment se défaire : une installation
qui échoue en route remet ce qu'elle a remplacé et retire ce qu'elle a posé (`defaire`), dans l'ordre inverse.

`racine` : un dossier qui tient lieu de « / » (les tests). Les chemins qu'on dit, et ceux qu'on écrit DANS les fichiers,
restent les vrais ; seuls l'endroit où l'on écrit et la cible des liens passent sous ce dossier.
"""

import fnmatch
import glob
import os
import shutil
import subprocess
import tempfile

SYSTEMD = "/etc/systemd/system"  # où systemd lit les unités qu'on lui pose : le dossier du système, le même pour toutes les installations


class Refus(Exception):
    """Ce qui arrête l'installation : la raison, en une phrase."""


def lancer(cmd, env=None, cwd=None, delai=120, muet=False, seul=False):
    """Cette commande, pour de vrai : (code, sortie, erreur). `muet` : ce qu'elle écrit n'est ni lu ni gardé ; `seul` : hors de ce
    terminal, comme dans une unité (ssh y demanderait son mot de passe, quoi qu'on lui donne à lire)."""
    tuyaux = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL} if muet else {"capture_output": True}
    try:
        fait = subprocess.run(cmd, env=env, cwd=cwd, timeout=delai, stdin=subprocess.DEVNULL, text=True, errors="replace", start_new_session=seul, **tuyaux)
    except FileNotFoundError:
        return 127, "", f"{cmd[0]} : introuvable"
    except (OSError, subprocess.SubprocessError) as exc:
        return 126, "", f"{type(exc).__name__} : {exc}"
    return fait.returncode, fait.stdout or "", fait.stderr or ""


def _lu(reel):
    """(contenu, droits) d'un fichier, ou (None, None) s'il n'existe pas."""
    try:
        with open(reel, "rb") as f:
            return f.read(), os.stat(reel).st_mode & 0o7777
    except FileNotFoundError:
        return None, None


def _ecrit(reel, octets, mode):
    """D'un seul geste : un lecteur voit l'ancien fichier ou le nouveau, jamais un fichier à moitié écrit. Le provisoire est créé ici,
    sous un nom imprévisible : un lien posé d'avance à sa place, par le dépôt d'un projet, ferait écrire root ailleurs."""
    ouvert, neuf = tempfile.mkstemp(prefix=f".{os.path.basename(reel)}.", suffix=".neuf", dir=os.path.dirname(reel))
    try:
        with open(ouvert, "wb") as f:
            f.write(octets)
        os.chmod(neuf, mode)
        os.replace(neuf, reel)
    except BaseException:
        os.unlink(neuf)
        raise


def _lie(cible, reel):
    neuf = f"{reel}.neuf"
    if os.path.lexists(neuf):
        os.remove(neuf)
    os.symlink(cible, neuf)
    os.replace(neuf, reel)


def _ote(reel):
    if os.path.islink(reel) or os.path.isfile(reel):
        os.remove(reel)


class Machine:
    def __init__(self, a_blanc=False, racine="", sortie=print, lancer=lancer):
        self.a_blanc, self.racine, self.sortie, self._lancer = a_blanc, racine.rstrip("/"), sortie, lancer
        self.retours = []  # (ce qui a été fait, de quoi le défaire), dans l'ordre où c'est arrivé

    def ici(self, chemin):
        """Où ce chemin de la machine se trouve vraiment (sous la racine des tests)."""
        return self.racine + chemin

    def titre(self, texte):
        self.sortie(f"\n{texte}")

    def dit(self, texte):
        self.sortie(f"  {texte}")

    def geste(self, texte):
        self.sortie(f"  {'·' if self.a_blanc else '+'} {texte}")

    # ── Lire ─────────────────────────────────────────────────────────────────────────────────

    def existe(self, chemin):
        return os.path.lexists(self.ici(chemin))

    def lire(self, chemin):
        """Le texte de ce fichier, ou None."""
        octets = _lu(self.ici(chemin))[0]
        return None if octets is None else octets.decode("utf-8", "replace")

    def sonder(self, cmd, **options):
        """Une commande qui ne change rien (une version, un état) : lancée même à blanc. (code, sortie, erreur)."""
        return self._lancer(list(cmd), **options)

    def instances(self, gabarit):
        """Les unités de ce gabarit (« x@*.service ») qui tournent ou partiront avec la machine, même si plus aucun réglage ne les nomme."""
        tournent = self.sonder(["systemctl", "list-units", "--plain", "--no-legend", "--full", "--state=active,activating", gabarit], delai=20)[1].split()
        partiront = [os.path.basename(lien) for lien in glob.glob(f"{self.ici(SYSTEMD)}/*.wants/{gabarit}")]
        return sorted({*fnmatch.filter([*tournent, *partiront], gabarit)})

    # ── Changer ──────────────────────────────────────────────────────────────────────────────

    def ecrire(self, chemin, texte, mode=0o644):
        """Pose ce fichier s'il diffère de ce qui s'y trouve ; vrai s'il change. L'ancien revient si la suite échoue."""
        reel, octets = self.ici(chemin), texte.encode("utf-8")
        ancien, droits = _lu(reel)
        if ancien == octets and droits == mode:
            return False
        self.geste(f"{chemin}{'' if ancien is None else ' (remplacé)'}")
        if self.a_blanc:
            return True
        os.makedirs(os.path.dirname(reel), exist_ok=True)
        _ecrit(reel, octets, mode)
        self.retours.append((chemin, (lambda: _ote(reel)) if ancien is None else (lambda: _ecrit(reel, ancien, droits))))
        return True

    def lien(self, chemin, cible):
        """Un lien vers `cible`, remplacé sans instant vide ; vrai s'il change. Ce qui n'est pas un lien n'est jamais écrasé."""
        reel, vers = self.ici(chemin), self.ici(cible)
        avant = os.readlink(reel) if os.path.islink(reel) else None
        if avant is None and os.path.lexists(reel):
            raise Refus(f"{chemin} existe et n'est pas un lien : il n'est pas à cette installation")
        if avant == vers:
            return False
        self.geste(f"{chemin} → {cible}")
        if self.a_blanc:
            return True
        os.makedirs(os.path.dirname(reel), exist_ok=True)
        _lie(vers, reel)
        self.retours.append((chemin, (lambda: _ote(reel)) if avant is None else (lambda: _lie(avant, reel))))
        return True

    def dossier(self, chemin, mode=0o755):
        """Ce dossier, avec ces droits ; vrai s'il change. Un dossier qui existe garde ce qu'il contient."""
        reel = self.ici(chemin)
        neuf = not os.path.isdir(reel)
        if not neuf and os.stat(reel).st_mode & 0o7777 == mode:
            return False
        self.geste(f"{chemin}/ ({mode:04o})" if neuf else f"{chemin}/ : droits {mode:04o}")
        if self.a_blanc:
            return True
        os.makedirs(reel, exist_ok=True)
        os.chmod(reel, mode)
        if neuf:  # s'il est encore vide au retour en arrière ; sinon quelqu'un s'en sert déjà
            self.retours.append((chemin, lambda: os.path.isdir(reel) and not os.listdir(reel) and os.rmdir(reel)))
        return True

    def copier(self, source, noms, chemin):
        """Ces fichiers et dossiers de `source`, d'un bloc dans un dossier neuf : sans cache de Python, lisibles de tous."""
        reel = self.ici(chemin)
        self.geste(f"{chemin}/ ({', '.join(noms)})")
        if self.a_blanc:
            return
        os.makedirs(reel, mode=0o755)
        self.retours.append((chemin, lambda: shutil.rmtree(reel, ignore_errors=True)))
        for nom in noms:
            de, vers = os.path.join(source, nom), os.path.join(reel, nom)
            if os.path.isdir(de):
                shutil.copytree(de, vers, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            else:
                shutil.copyfile(de, vers)
        for dossier, _, fichiers in os.walk(reel):  # quels que soient les droits du dépôt d'où l'on installe
            os.chmod(dossier, 0o755)
            for nom in fichiers:
                executable = os.path.dirname(os.path.join(dossier, nom)) == os.path.join(reel, "bin")
                os.chmod(os.path.join(dossier, nom), 0o755 if executable else 0o644)

    def effacer(self, chemin):
        """Un fichier ou un lien ; il revient si la suite échoue. Vrai s'il y était."""
        reel = self.ici(chemin)
        if not os.path.lexists(reel):
            return False
        self.geste(f"retiré : {chemin}")
        if self.a_blanc:
            return True
        if os.path.islink(reel):
            cible = os.readlink(reel)
            self.retours.append((chemin, lambda: _lie(cible, reel)))
        else:
            octets, droits = _lu(reel)
            self.retours.append((chemin, lambda: _ecrit(reel, octets, droits)))
        os.unlink(reel)
        return True

    def retirer(self, chemin):
        """Un dossier dont plus rien ne se sert. Ne se défait pas : à ne faire qu'une fois l'installation réussie."""
        self.geste(f"retiré : {chemin}")
        if not self.a_blanc:
            shutil.rmtree(self.ici(chemin), ignore_errors=True)

    def lancer(self, cmd, quoi, tolere=False, **options):
        """Une commande qui change la machine : dite à blanc, lancée sinon. Son échec arrête tout, sauf `tolere`. (code, sortie, erreur)."""
        self.geste(" ".join(cmd))
        if self.a_blanc:
            return 0, "", ""
        code, sortie, erreur = self._lancer(list(cmd), **options)
        if code != 0 and not tolere:
            detail = (erreur or sortie).strip().splitlines()
            raise Refus(f"{quoi}{' : ' + detail[-1][:300] if detail else ''}")
        return code, sortie, erreur

    # ── Revenir en arrière ───────────────────────────────────────────────────────────────────

    def defaire(self):
        """Remet ce qui a été remplacé, retire ce qui a été posé, du dernier geste au premier. Ce qui résiste est dit ; vrai si rien
        n'a résisté."""
        rates = 0
        for chemin, geste in reversed(self.retours):
            try:
                geste()
            except (OSError, Refus) as exc:
                rates += 1
                self.dit(f"⚠ {chemin} n'a pas pu être remis : {exc}")
        self.retours.clear()
        return not rates
