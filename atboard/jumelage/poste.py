"""Le navigateur d'une machine, vu du compagnon : un seul à la fois, un travail à la fois, et sa fin si plus personne ne s'en occupe.

Il se ferme quand Atboard le dit, quand Atboard ne répond plus, quand rien ne s'y passe, et au bout d'une heure : comptés ici aussi, le serveur n'y
change rien. Fermé sur place, il ne se rouvre pour aucun agent avant qu'on relance le compagnon."""

import contextlib
import os
import threading
import time

from atboard.jumelage.gestes import geste_refait
from atboard.jumelage.pilote import Empeche, Navigateur
from atboard.jumelage.tuyau import Coupe, Rate, Verrou, preparer_profil

SANS_GESTE, EN_TOUT, SANS_NOUVELLES = 600, 3600, 90  # secondes


def profil_de(dossier):
    return os.path.join(dossier, "navigateur")


def verrou_de(dossier):
    return Verrou(os.path.join(dossier, "navigateur.verrou"))


class Poste:
    def __init__(self, atboard, dossier, programme, rendre, annoncer):
        """`programme()` : le chemin du navigateur ; `rendre(id, dit, octets)` : au serveur ; `annoncer(phrase)` : à qui regarde cette fenêtre."""
        self.atboard, self.dossier, self.programme, self.rendre, self.annoncer = atboard, dossier, programme, rendre, annoncer
        self.adresses, self.accordees, self.nav, self.ouverture, self.dernier, self.fermee = (), (), None, None, "", False
        self.verrou, self.tenu = threading.RLock(), verrou_de(dossier)
        self.contact = self.geste = self.debut = time.time()
        self.occupe, self.fini = False, threading.Event()
        threading.Thread(target=self._veiller, daemon=True).start()

    def nouvelles(self):
        return {"ouverture": self.ouverture, "fermee": self.fermee}

    def suivre(self, dit, adresses):
        """Ce que répond Atboard : l'ouverture qui vaut encore, et le travail à faire. `adresses` : l'accord d'ici, relu à chaque fois. Faux :
        ce travail attend, celui d'avant n'est pas fini."""
        dit = dit if isinstance(dit, dict) else {}
        travail, self.contact = dit.get("travail") if isinstance(dit.get("travail"), dict) else None, time.time()
        if self.ouverture and (dit.get("ouverture") != self.ouverture or tuple(adresses) != self.accordees):
            self.fermer("arrêté depuis Atboard" if adresses else "accord repris ici")
        self.accordees = tuple(adresses)
        if travail and isinstance(travail.get("id"), str) and travail["id"] != self.dernier:
            if self.occupe:
                return False
            self.dernier, self.occupe = travail["id"], True  # jamais deux fois le même
            if travail.get("geste") == "ouvrir" and not self.fermee:
                self.ouverture = str(travail.get("ouverture"))
            threading.Thread(target=self._faire, args=(travail,), daemon=True).start()
        return True

    def _faire(self, travail):
        dit, octets = {}, b""
        try:
            dit, octets = self._geste(travail)
            dit = {**dit, "ok": True}
        except Empeche as exc:
            dit = {"raison": exc.raison, "erreur": str(exc)}
        except ValueError as exc:
            dit = {"raison": "demande", "erreur": str(exc)}
        except Coupe as exc:
            if self.nav:
                self.nav.vivant()  # fermé par quelqu'un ? à savoir avant de répondre : l'agent ne doit pas pouvoir rouvrir aussitôt
            dit = {"raison": "arretee" if self.fermee else "fermee", "erreur": str(exc)}
        except (Rate, OSError) as exc:
            dit = {"raison": "navigateur", "erreur": str(exc) or type(exc).__name__}
        except Exception as exc:  # noqa: BLE001  une réponse inattendue du navigateur : l'agent doit l'apprendre, le compagnon tenir
            dit = {"raison": "navigateur", "erreur": f"réponse inattendue du navigateur ({type(exc).__name__})"}
        finally:
            self.geste = time.time()
            if not self.nav:
                self.ouverture = None
            self.occupe = False
        self.rendre(travail["id"], {**dit, "ouverte": bool(self.nav)}, octets)

    def _geste(self, travail):
        geste = travail.get("geste")
        demande = geste_refait(geste, travail.get("demande"), self.accordees)
        if self.fermee:
            raise Empeche("arretee", "le navigateur a été fermé sur la machine : il ne se rouvre pas tant qu'on n'y relance pas le compagnon")
        if geste == "fermer":
            self.fermer("fermé par l'agent")
            return {}, b""
        if geste == "ouvrir":
            self._lancer(travail)
        elif not self.nav or travail.get("ouverture") != self.ouverture:
            raise Empeche("fermee", "ce navigateur n'est plus ouvert")
        nav = self.nav
        if not nav:
            raise Coupe("arrêté pendant l'ouverture")
        try:
            return getattr(nav, geste)(demande)
        except Empeche:
            if geste == "ouvrir":
                self.fermer("rien à y voir")
            raise

    def _lancer(self, travail):
        """Le navigateur, neuf s'il n'y en a pas."""
        if self.nav and self.nav.vivant():
            return
        programme = self.programme()
        if not programme:
            raise Empeche("navigateur", "ni Chrome, ni Edge, ni Chromium sur cette machine")
        if not self.tenu.prendre():
            raise Empeche("occupee", "ce profil est déjà ouvert sur la machine : quelqu'un s'y connecte peut-être")
        self.debut = self.geste = time.time()
        self.annoncer(f"Un agent ouvre le navigateur : {travail.get('tache') or 'sans nom'}. Fermer sa fenêtre l'arrête, lui et les suivants.")
        try:
            preparer_profil(profil_de(self.dossier))
            nav = Navigateur(programme, profil_de(self.dossier), self.accordees, self.atboard, self._parti)
        except Coupe:
            self.tenu.rendre()
            raise Empeche("navigateur", "le navigateur s'est fermé en s'ouvrant") from None
        except BaseException:
            self.tenu.rendre()
            raise
        with self.verrou:
            self.nav = nav
        if self.fini.is_set() or self.ouverture != travail.get("ouverture"):  # arrêté entre-temps
            self.fermer("arrêté depuis Atboard")

    def _parti(self, pourquoi, sur_place):
        self.fermee = self.fermee or sur_place
        self.annoncer(f"Navigateur fermé : {pourquoi}." + (" Aucun agent ne le rouvrira ; pour les laisser reprendre, arrête ce programme (Ctrl+C) et relance-le." if sur_place else ""))

    def fermer(self, pourquoi):
        with self.verrou:
            nav, self.nav, self.ouverture = self.nav, None, None
            if not nav:
                return
            deja = nav.pourquoi
            nav.fermer(pourquoi)
            self.tenu.rendre()
        if not deja:
            self.annoncer(f"Navigateur fermé : {pourquoi}.")

    def _veiller(self):
        while not self.fini.wait(1):
            nav, t = self.nav, time.time()
            if not nav:
                continue
            with contextlib.suppress(OSError):
                if not nav.vivant():
                    self.fermer(nav.pourquoi)
                elif t - self.contact > SANS_NOUVELLES:
                    self.fermer("Atboard ne répond plus")
                elif t - self.debut > EN_TOUT:
                    self.fermer("une heure est passée")
                elif t - self.geste > SANS_GESTE and not self.occupe:
                    self.fermer("plus aucun geste depuis dix minutes")

    def finir(self):
        self.fini.set()
        self.fermer("compagnon arrêté")
