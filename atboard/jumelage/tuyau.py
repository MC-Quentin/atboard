"""Lancer un navigateur déjà installé, et lui parler par un tuyau : aucun port ne s'ouvre, personne d'autre sur la machine ne peut le piloter.

Chrome lit ses ordres sur le descripteur 3 et répond sur le 4, un JSON par message, fini par un octet nul (`--remote-debugging-pipe`). Sous Windows, les
deux bouts lui sont hérités et nommés par leur numéro (`--remote-debugging-io-pipes`), comme le fait chromedriver. Il ne se lance jamais caché.

Il ne part d'ici que les ordres de METHODES, et que les scripts de SCRIPTS : rien de ce que le serveur envoie ne s'y ajoute."""

import contextlib
import json
import os
import signal
import subprocess
import sys
import threading
import time

from atboard.jumelage.regards import SCRIPTS

METHODES = frozenset("""
    Browser.getVersion Browser.close Browser.grantPermissions Browser.setDownloadBehavior SystemInfo.getInfo Storage.setCookies
    Fetch.enable Fetch.continueRequest Fetch.failRequest Network.enable Target.setAutoAttach Target.closeTarget
    Page.enable Page.navigate Page.reload Page.getFrameTree Page.createIsolatedWorld Page.captureScreenshot Page.handleJavaScriptDialog
    Page.setInterceptFileChooserDialog Page.bringToFront Runtime.enable Runtime.runIfWaitingForDebugger Runtime.callFunctionOn Log.enable
    Emulation.setGeolocationOverride Input.dispatchMouseEvent Input.dispatchKeyEvent Input.insertText Tracing.start Tracing.end IO.read IO.close
""".split())
DRAPEAUX = ("--remote-debugging-pipe", "--enable-automation", "--no-first-run", "--no-default-browser-check", "--hide-crash-restore-bubble", "--disable-extensions", "--disable-sync",
            "--disable-background-networking", "--disable-component-update", "--no-proxy-server", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
            "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding")  # fmt: skip
REFUSES = ("notifications", "geolocation", "media_stream_camera", "media_stream_mic", "clipboard", "midi_sysex", "usb_guard", "serial_guard", "bluetooth_guard", "hid_guard")
PATIENCE = 15  # secondes, pour la réponse à un ordre


class Coupe(OSError):
    """Le navigateur n'est plus là : fermé, arrêté, ou tombé."""


class Rate(RuntimeError):
    """Le navigateur a refusé cet ordre."""


class Verrou:
    """Le profil ne sert qu'à un programme à la fois : un agent n'entre pas pendant que tu te connectes."""

    def __init__(self, chemin):
        self.chemin, self.fichier = chemin, None

    def prendre(self):
        os.makedirs(os.path.dirname(self.chemin), mode=0o700, exist_ok=True)
        fichier = open(self.chemin, "a+", encoding="utf-8")  # noqa: SIM115  il reste ouvert tant que le verrou est tenu
        try:
            if sys.platform == "win32":
                import msvcrt

                fichier.seek(0)
                msvcrt.locking(fichier.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fichier, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fichier.close()
            return False
        self.fichier = fichier
        return True

    def rendre(self):
        if self.fichier:
            self.fichier.close()  # le système le lâche avec
            self.fichier = None


def preparer_profil(profil):
    """Un profil à part, vide. Ni mot de passe proposé, ni compte du navigateur, ni caméra, ni micro, ni position."""
    reglages = os.path.join(profil, "Default", "Preferences")
    if os.path.exists(reglages):
        return
    os.makedirs(profil, mode=0o700, exist_ok=True)
    os.makedirs(os.path.dirname(reglages), mode=0o700, exist_ok=True)
    with open(reglages, "w", encoding="utf-8") as f:
        json.dump({"credentials_enable_service": False, "signin": {"allowed": False}, "autofill": {"profile_enabled": False, "credit_card_enabled": False},
                   "profile": {"password_manager_enabled": False, "default_content_setting_values": dict.fromkeys(REFUSES, 2)}}, f)  # fmt: skip


def drapeaux(profil, adresses):
    """Ceux du lancement. Un nom d'hôte qui n'est pas accordé ne se résout pas, une adresse chiffrée non plus."""
    hotes = sorted({a.split("://")[1].rsplit(":", 1)[0] if a.count(":") > 1 else a.split("://")[1] for a in adresses})
    regles = ", ".join(["MAP * ^NOTFOUND", *(f"EXCLUDE {h}" for h in hotes)])
    return [f"--user-data-dir={profil}", *DRAPEAUX, f"--host-resolver-rules={regles}"]


# ── Le programme ───────────────────────────────────────────────────────────────────────────────


class Enfant:
    """Le navigateur lancé. Il a son groupe : le Ctrl+C du terminal est pour le compagnon, qui le ferme lui-même."""

    def __init__(self, argv):
        entree, self.ecrit = os.pipe()
        self.lit, sortie = os.pipe()
        self.pid, self.suite, self.code = None, None, None
        try:
            (self._windows if sys.platform == "win32" else self._posix)(argv, entree, sortie)
        except OSError:
            os.close(self.ecrit)
            os.close(self.lit)
            raise
        finally:
            os.close(entree)
            os.close(sortie)

    def _posix(self, argv, entree, sortie):
        import fcntl

        hauts = []
        try:
            hauts += [fcntl.fcntl(x, fcntl.F_DUPFD_CLOEXEC, 10) for x in (entree, sortie)]  # loin de 3 et 4, que l'on va écraser
            actions = [(os.POSIX_SPAWN_OPEN, n, os.devnull, os.O_RDWR, 0) for n in range(3)] + [(os.POSIX_SPAWN_DUP2, x, n) for n, x in zip((3, 4), hauts)]
            self.pid = os.posix_spawn(argv[0], argv, os.environ, file_actions=actions, setpgroup=0, setsigdef=[signal.SIGPIPE])
        finally:
            for x in hauts:
                os.close(x)

    def _windows(self, argv, entree, sortie):
        import msvcrt

        poignees = [msvcrt.get_osfhandle(x) for x in (entree, sortie)]
        for p in poignees:
            os.set_handle_inheritable(p, True)
        demarrage = subprocess.STARTUPINFO(lpAttributeList={"handle_list": poignees})  # ces deux-là, et aucune autre
        self.suite = subprocess.Popen([argv[0], f"--remote-debugging-io-pipes={poignees[0]},{poignees[1]}", *argv[1:]], startupinfo=demarrage, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)  # fmt: skip

    def vivant(self):
        if self.suite:
            return self.suite.poll() is None
        if self.code is None:
            try:
                fini, statut = os.waitpid(self.pid, os.WNOHANG)
            except ChildProcessError:
                fini, statut = self.pid, 0
            if fini:
                self.code = statut
        return self.code is None

    def _signaler(self, mot):
        with contextlib.suppress(OSError):
            if self.suite:
                self.suite.terminate()
            else:
                os.killpg(self.pid, mot)

    def finir(self, delai=3.0):
        """Il s'en va, de gré puis de force."""
        for mot, attente in (("SIGTERM", delai), ("SIGKILL", 2.0)):
            if not self.vivant():
                return
            self._signaler(getattr(signal, mot, signal.SIGTERM))
            fin = time.monotonic() + attente
            while self.vivant() and time.monotonic() < fin:
                time.sleep(0.05)


# ── Le tuyau ───────────────────────────────────────────────────────────────────────────────────


class Tuyau:
    """Les ordres envoyés, leurs réponses, et ce que le navigateur dit de lui-même (`evenement`, appelé d'un fil à part : il ne doit rien attendre)."""

    def __init__(self, enfant, evenement):
        self.enfant, self.evenement = enfant, evenement
        self.numero, self.attendues, self.coupe = 0, {}, False
        self.ecriture, self.etat = threading.Lock(), threading.Condition()
        threading.Thread(target=self._lire, daemon=True).start()

    def _lire(self):
        morceaux = []
        try:
            while True:
                lu = os.read(self.enfant.lit, 1 << 16)
                if not lu:
                    break
                while (k := lu.find(b"\0")) >= 0:
                    self._recevoir(b"".join([*morceaux, lu[:k]]))
                    morceaux, lu = [], lu[k + 1:]
                morceaux.append(lu)
        except OSError:
            pass
        finally:
            with self.etat:
                self.coupe = True
                self.etat.notify_all()
            with contextlib.suppress(OSError):
                os.close(self.enfant.lit)

    def _recevoir(self, brut):
        try:
            dit = json.loads(brut)
        except ValueError:
            return
        if "id" in dit:
            with self.etat:
                if dit["id"] in self.attendues:
                    self.attendues[dit["id"]] = dit
                    self.etat.notify_all()
        elif isinstance(dit.get("method"), str):
            self.evenement(dit["method"], dit.get("params") or {}, dit.get("sessionId") or "")

    def _envoyer(self, methode, demande, session, attendue):
        if methode not in METHODES or (methode == "Runtime.callFunctionOn" and demande.get("functionDeclaration") not in SCRIPTS.values()):
            raise ValueError(f"{methode} : pas dans la liste du compagnon")
        with self.ecriture:
            self.numero += 1
            numero = self.numero
            if attendue:
                with self.etat:
                    self.attendues[numero] = None
            reste = memoryview(json.dumps({"id": numero, "method": methode, "params": demande, **({"sessionId": session} if session else {})}).encode() + b"\0")
            try:
                while reste:
                    reste = reste[os.write(self.enfant.ecrit, reste):]
            except OSError:
                raise Coupe("le navigateur n'est plus là") from None
        return numero

    def envoyer(self, methode, demande=None, session=""):
        """Sans attendre la réponse : un refus ne change rien."""
        with contextlib.suppress(Coupe):
            self._envoyer(methode, demande or {}, session, False)

    def appeler(self, methode, demande=None, session="", delai=PATIENCE):
        numero, fin = self._envoyer(methode, demande or {}, session, True), time.monotonic() + delai
        with self.etat:
            while self.attendues[numero] is None and not self.coupe and time.monotonic() < fin:
                self.etat.wait(0.5)
            dit = self.attendues.pop(numero)
            if dit is None:
                if self.coupe:
                    raise Coupe("le navigateur n'est plus là")
                raise Rate(f"{methode} : pas de réponse en {delai:.0f} s")
        if "error" in dit:
            raise Rate(f"{methode} : {str(dit['error'].get('message'))[:200]}")
        return dit.get("result") or {}

    def fermer(self):
        with self.ecriture, contextlib.suppress(OSError):
            if self.enfant.ecrit >= 0:
                os.close(self.enfant.ecrit)
                self.enfant.ecrit = -1
