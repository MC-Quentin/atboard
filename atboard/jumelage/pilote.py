"""Le navigateur d'un agent, tenu dans ses bornes : il ne va qu'aux adresses accordées sur cette machine, et n'y fait que les gestes de gestes.py.

Chaque requête de chaque page, cadre ou worker s'arrête ici avant de partir (`Fetch`, pris au niveau du navigateur entier), et n'en repart que si son
adresse est dans la liste. Ce qui échappe : docs/navigateur.md, « Ce qui n'est pas tenu »."""

import base64
import contextlib
import math
import re
import threading
import time

from atboard.jumelage.gestes import TOUCHES, origine_de
from atboard.jumelage.regards import SCRIPTS
from atboard.jumelage.tuyau import Coupe, Enfant, Rate, Tuyau, drapeaux

PAGES_MAX, DITS_MAX = 5, 20  # fenêtres ; erreurs, adresses refusées et boîtes retenues entre deux regards
CHARGER, DUREE_GESTE = 30, 50  # secondes : une page ; une suite de gestes, sous les 60 que le serveur attend
TEXTE_LU, A_TOUCHER = 4000, 60
IMAGE_MAX, TRACE_MAX, TRACER = 2 << 20, 24 << 20, 60  # octets, octets, secondes
LOGICIEL = re.compile(r"swiftshader|llvmpipe|softpipe|lavapipe|basic render|microsoft basic|software|\bwarp\b", re.I)
TAMPON = 1_200_000  # Ko : ce que l'onglet Performances demande à Chrome. Plein, la fin manque, et il le dit
TRACES = ("devtools.timeline", "disabled-by-default-devtools.timeline", "v8.execute", "blink.user_timing", "disabled-by-default-v8.cpu_profiler")
# Un profil entier : ce que demande l'onglet Performances, et les tâches de tous les processus (`toplevel`). V8 prend lui-même une pile toutes les 100 µs, sur
# chaque fil qui a du JavaScript ; cela ne se règle pas d'ici. Ni `netlog`, qui écrirait les cookies, ni le texte des scripts.
COMPLET = (*TRACES, "toplevel", "v8", "v8.wasm", "cppgc", "disabled-by-default-v8.gc", "loading", "navigation", "rail", "blink.console", "disabled-by-default-v8.cpu_profiler.hires",
           "disabled-by-default-devtools.timeline.frame", "disabled-by-default-devtools.timeline.stack", "disabled-by-default-devtools.v8-source-rundown")  # fmt: skip


class Empeche(RuntimeError):
    """Ce geste ne s'est pas fait : un mot pour le programme, une phrase pour l'agent."""

    def __init__(self, raison, phrase):
        super().__init__(phrase)
        self.raison = raison


def moteur_logiciel(carte, etat):
    """Ce rendu se fait-il sans carte graphique ? `etat` : ce que le navigateur dit de ses fonctions (`featureStatus`)."""
    if carte.get("moteur"):
        return bool(LOGICIEL.search(carte["moteur"])) or bool(carte.get("secours") and not carte.get("webgl"))
    return not str(etat.get("gpu_compositing") or "").startswith("enabled")


class Navigateur:
    def __init__(self, programme, profil, adresses, atboard, fini):
        """`adresses` : celles de l'accord, aucune autre ne se résout ; `atboard` : la page, toujours refusée ; `fini(pourquoi, sur_place)` : il s'est fermé sans qu'on le lui demande."""
        self.accordees, self.adresses, self.atboard, self.fini = tuple(adresses), (), origine_de(atboard), fini
        self.pages, self.verrou = {}, threading.RLock()  # session → {cible, adresse, charge} ; la dernière est celle qu'on voit
        self.erreurs, self.refusees, self.boites = [], [], []
        self.vers_connexion, self.pourquoi, self.carte, self.systeme = False, "", None, None
        self.position, self.trace, self.trace_prete = None, None, threading.Event()
        self.enfant = Enfant([programme, *drapeaux(profil, adresses), "about:blank"])
        self.tuyau = Tuyau(self.enfant, self._evenement)
        try:
            self.tuyau.appeler("Browser.getVersion", delai=30)
            self.tuyau.appeler("Fetch.enable", {"patterns": [{"urlPattern": "*"}]})  # d'abord : rien ne part avant
            self.tuyau.appeler("Browser.setDownloadBehavior", {"behavior": "deny"})
            self.tuyau.appeler("Browser.grantPermissions", {"permissions": []})  # aucune, pour aucune adresse
            self.tuyau.appeler("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True})
            self._attendre(lambda: self.pages, 15, "aucune fenêtre ne s'est ouverte")
        except BaseException:
            self.fermer("pas ouvert")
            raise

    # ── Ce que dit le navigateur (dans le fil du tuyau : rien ne s'y attend) ───────────────────

    def _evenement(self, methode, p, session):
        faire = {"Fetch.requestPaused": self._juger, "Target.attachedToTarget": self._attacher, "Target.detachedFromTarget": self._detacher, "Page.frameNavigated": self._arrivee,
                 "Page.loadEventFired": self._chargee, "Page.javascriptDialogOpening": self._boite, "Runtime.exceptionThrown": self._exception, "Runtime.consoleAPICalled": self._console,
                 "Log.entryAdded": self._journal, "Network.webSocketCreated": self._prise, "Tracing.tracingComplete": self._tracee}.get(methode)  # fmt: skip
        if faire:
            with contextlib.suppress(KeyError, TypeError, AttributeError):  # un message d'une forme inattendue ne fait pas tomber le fil
                faire(p, session)

    def permise(self, adresse):
        return adresse.startswith(("data:", "blob:", "about:")) or origine_de(adresse) in self.adresses

    def _juger(self, p, _session):
        adresse = str(p["request"]["url"])
        if self.permise(adresse):
            return self.tuyau.envoyer("Fetch.continueRequest", {"requestId": p["requestId"]})
        self.tuyau.envoyer("Fetch.failRequest", {"requestId": p["requestId"], "errorReason": "BlockedByClient"})
        origine = origine_de(adresse) or adresse.split(":")[0][:30] + ":"
        if p.get("resourceType") == "Document" and origine == self.atboard:
            self.vers_connexion = True
        return self._noter(self.refusees, origine)

    def _noter(self, lot, dit):
        if dit not in lot and len(lot) < DITS_MAX:
            lot.append(dit)

    def _attacher(self, p, _session):
        session, info = p["sessionId"], p["targetInfo"]
        sorte, dire = info["type"], lambda methode, demande=None: self.tuyau.envoyer(methode, demande, session)
        if sorte == "page":
            with self.verrou:
                trop = len(self.pages) >= PAGES_MAX
                if not trop:
                    self.pages[session] = {"cible": info["targetId"], "adresse": "", "charge": False}
            if trop:
                self._noter(self.refusees, "une fenêtre de trop")
                return self.tuyau.envoyer("Target.closeTarget", {"targetId": info["targetId"]})
            dire("Page.enable")
            dire("Page.setInterceptFileChooserDialog", {"enabled": True, "cancel": True})
            if self.position:
                dire("Emulation.setGeolocationOverride", self.position)
        dire("Runtime.enable")
        dire("Log.enable")
        dire("Network.enable", {"maxTotalBufferSize": 0, "maxResourceBufferSize": 0})
        dire("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True})
        return dire("Runtime.runIfWaitingForDebugger")

    def _detacher(self, p, _session):
        with self.verrou:
            restait = self.pages.pop(p["sessionId"], None)
            vide = restait and not self.pages
        if vide:
            self._couper("sa fenêtre a été fermée", sur_place=True)

    def _arrivee(self, p, session):
        cadre = p["frame"]
        if session in self.pages and not cadre.get("parentId"):
            adresse = str(cadre["url"])
            self.pages[session]["adresse"] = adresse
            if not self.permise(adresse) and not adresse.startswith("chrome-error:"):
                self._couper("il est sorti des adresses accordées")

    def _chargee(self, _p, session):
        if session in self.pages:
            self.pages[session]["charge"] = True

    def _boite(self, p, session):
        quitter = p.get("type") == "beforeunload"
        self.tuyau.envoyer("Page.handleJavaScriptDialog", {"accept": quitter}, session)
        if not quitter:
            self._noter(self.boites, f"{p.get('type')} : {str(p.get('message'))[:200]}")

    def _exception(self, p, _session):
        d = p["exceptionDetails"]
        self._noter(self.erreurs, str((d.get("exception") or {}).get("description") or d.get("text"))[:300])

    def _console(self, p, _session):
        if p["type"] in ("error", "assert"):
            self._noter(self.erreurs, " ".join(str(a.get("value", a.get("description", ""))) for a in p.get("args") or [])[:300])

    def _journal(self, p, _session):
        e = p["entry"]
        if e.get("level") == "error":
            self._noter(self.erreurs, f"{str(e.get('text'))[:200]} {str(e.get('url') or '').split('?')[0][:100]}".strip())

    def _prise(self, p, _session):
        if not self.permise(str(p["url"])):  # le navigateur ne laisse pas la retenir avant : on le coupe
            self._couper(f"une WebSocket est partie vers {origine_de(str(p['url']))}, qui n'est pas accordée")

    def _tracee(self, p, _session):
        self.trace = p
        self.trace_prete.set()

    # ── Sa fin ─────────────────────────────────────────────────────────────────────────────────

    def _couper(self, pourquoi, sur_place=False):
        """Depuis le fil du tuyau, qui ne peut pas s'attendre lui-même. `sur_place` : quelqu'un l'a fermé là-bas."""
        with self.verrou:
            if self.pourquoi:
                return
            self.fini(pourquoi, sur_place)  # d'abord : qui voit `pourquoi` sait déjà si c'était sur place
            self.pourquoi = pourquoi
        threading.Thread(target=self.fermer, args=(pourquoi,), daemon=True).start()

    def vivant(self):
        """Faux : il n'est plus là. `fini` est appelé si personne ne l'avait demandé."""
        if not self.pourquoi and (self.tuyau.coupe or not self.enfant.vivant()):
            self._couper("il s'est fermé", sur_place=True)
        return not self.pourquoi

    def fermer(self, pourquoi):
        self.pourquoi = self.pourquoi or pourquoi
        self.tuyau.envoyer("Browser.close")
        fin = time.monotonic() + 1.5
        while self.enfant.vivant() and time.monotonic() < fin:
            time.sleep(0.05)
        self.enfant.finir()
        self.tuyau.fermer()

    # ── Les pages ──────────────────────────────────────────────────────────────────────────────

    def _attendre(self, vrai, delai, sinon):
        fin = time.monotonic() + delai
        while not (vu := vrai()):
            if self.pourquoi or self.tuyau.coupe:
                raise Coupe(self.pourquoi or "le navigateur n'est plus là")
            if time.monotonic() > fin:
                if not sinon:
                    return None
                raise Empeche("page", sinon)
            time.sleep(0.05)
        return vu

    def _ici(self):
        """La session de la fenêtre ouverte en dernier."""
        with self.verrou:
            if not self.pages:
                raise Coupe(self.pourquoi or "le navigateur n'est plus là")
            return list(self.pages)[-1]

    def _jouer(self, script, *donnees):
        """Un script de regards.py, à part du code de la page. Une page qui change à cet instant se redemande."""
        for _ in range(3):
            try:
                return self._jouer_ici(script, donnees, self._ici())
            except Rate as exc:
                rate = exc
                time.sleep(0.3)
        raise rate

    def _jouer_ici(self, script, donnees, ici):
        cadre = self.tuyau.appeler("Page.getFrameTree", session=ici)["frameTree"]["frame"]["id"]
        monde = self.tuyau.appeler("Page.createIsolatedWorld", {"frameId": cadre, "worldName": "atboard"}, ici)["executionContextId"]
        rendu = self.tuyau.appeler("Runtime.callFunctionOn", {"functionDeclaration": SCRIPTS[script], "arguments": [{"value": x} for x in donnees], "executionContextId": monde,
                                                              "returnByValue": True, "awaitPromise": True}, ici)  # fmt: skip
        if "exceptionDetails" in rendu:
            raise Empeche("page", "la page ne se laisse pas lire à l'instant")
        return rendu["result"].get("value")

    def _temoin(self, temoin, origine):
        if temoin:
            self.tuyau.appeler("Storage.setCookies", {"cookies": [{"name": temoin["nom"], "value": temoin["valeur"], "url": f"{origine}/", "path": "/", "secure": True, "httpOnly": True, "sameSite": "Lax"}]})

    def _arriver(self, partir):
        """Fait partir une navigation, puis l'attend. Empeche si elle est refusée, ou si l'app renvoie à la connexion."""
        ici = self._ici()
        self.pages[ici]["charge"] = self.vers_connexion = False
        erreur = partir(ici).get("errorText")
        self._connectee()
        if erreur:
            raise Empeche("page", f"la page ne s'ouvre pas ({str(erreur)[:100]})")
        chargee = self._attendre(lambda: self.vers_connexion or self.pages.get(ici, {}).get("charge"), CHARGER, "")
        self._connectee()
        return bool(chargee)

    def _connectee(self):
        if self.vers_connexion:
            raise Empeche("connexion", "l'app demande une connexion : le propriétaire se connecte lui-même dans ce navigateur, sur la machine (compagnon.py connexion)")

    # ── Les gestes ─────────────────────────────────────────────────────────────────────────────

    def ouvrir(self, demande):
        self.adresses = tuple(a for a in demande["adresses"] if a in self.accordees and a != self.atboard)
        if origine_de(demande["adresse"]) not in self.adresses:
            raise Empeche("adresse", "cette adresse n'est pas accordée sur cette machine")
        self._temoin(demande["vue"], origine_de(demande["adresse"]))
        self.position = {"latitude": demande["position"][0], "longitude": demande["position"][1], "accuracy": 20} if demande["position"] else None
        self.tuyau.appeler("Browser.grantPermissions", {"permissions": ["geolocation"] if self.position else []})
        if self.position:
            self.tuyau.appeler("Emulation.setGeolocationOverride", self.position, self._ici())
        chargee = self._arriver(lambda ici: self.tuyau.appeler("Page.navigate", {"url": demande["adresse"]}, ici, delai=CHARGER))
        self._prouver()
        return {**self.voir({})[0], "chargee": chargee}, self._image()

    def _prouver(self):
        """Quelle carte rend cette page : ce que l'app en verrait, et ce que le navigateur en dit."""
        if not self.systeme:
            try:
                self.systeme = self.tuyau.appeler("SystemInfo.getInfo", delai=30)["gpu"]
            except (Rate, KeyError):
                self.systeme = {}
        vu, etat = self._jouer("carte") or {}, self.systeme.get("featureStatus") or {}
        cartes = [str(c.get("deviceString") or "")[:100] for c in self.systeme.get("devices") or [] if c.get("deviceString")]
        vu["moteur"] = vu.get("moteur") or str((self.systeme.get("auxAttributes") or {}).get("glRenderer") or "")[:200]
        self.carte = {**vu, "cartes": cartes[:4], "logiciel": moteur_logiciel(vu, etat)}

    def _image(self):
        for qualite in (75, 50, 25):
            brut = base64.b64decode(self.tuyau.appeler("Page.captureScreenshot", {"format": "jpeg", "quality": qualite}, self._ici(), delai=20)["data"])
            if len(brut) <= IMAGE_MAX:
                return brut
        return b""

    def voir(self, _demande):
        self._connectee()
        vu = self._jouer("lire", TEXTE_LU, A_TOUCHER) or {}
        vu.update(carte=self.carte, erreurs=self.erreurs[:], refusees=self.refusees[:], boites=self.boites[:], fenetres=len(self.pages))
        self.erreurs.clear()
        self.refusees.clear()
        self.boites.clear()
        return vu, b""

    def agir(self, demande):
        fin = time.monotonic() + DUREE_GESTE
        for n, geste in enumerate(demande["suite"], 1):
            if time.monotonic() > fin:
                raise Empeche("duree", f"trop long : {n - 1} gestes faits sur {len(demande['suite'])}")
            try:
                FAIRE[geste["sorte"]](self, geste, fin)
            except Empeche as exc:
                raise Empeche(exc.raison, f"geste {n}, {geste['sorte']} : {exc}") from None
        time.sleep(0.15)  # le temps d'une image ou deux
        return (self.voir({})[0], self._image()) if demande["voir"] else ({}, b"")

    def _lieu(self, ou, fin, attendre=3.0):
        """La position de ce lieu ; un sélecteur a quelques secondes pour paraître."""
        if isinstance(ou, list):
            return ou
        limite, vu = min(fin, time.monotonic() + attendre), {}
        while True:
            vu = self._jouer("ou", ou, True) or {}
            if vu.get("erreur"):
                raise Empeche("selecteur", vu["erreur"])
            if "x" in vu:
                return [vu["x"], vu["y"]]
            if time.monotonic() > limite:
                raise Empeche("selecteur", f"« {ou} » n'est pas visible dans la page" if vu.get("nombre") else f"rien ne répond à « {ou} »")
            time.sleep(0.1)

    def _souris(self, sorte, x, y, attendre=True, **plus):
        (self.tuyau.appeler if attendre else self.tuyau.envoyer)("Input.dispatchMouseEvent", {"type": sorte, "x": x, "y": y, **plus}, self._ici())

    def _toucher(self, geste, fin):
        x, y = self._lieu(geste["ou"], fin)
        self._souris("mouseMoved", x, y)
        self._souris("mousePressed", x, y, button="left", buttons=1, clickCount=1)
        time.sleep(0.05)
        self._souris("mouseReleased", x, y, button="left", buttons=0, clickCount=1)

    def _glisser(self, geste, fin):
        (x, y), (a, b) = self._lieu(geste["ou"], fin), self._lieu(geste["vers"], fin)
        pas = max(2, round(geste["duree"] / 16))
        self._souris("mouseMoved", x, y)
        self._souris("mousePressed", x, y, button="left", buttons=1, clickCount=1)
        try:
            for k in range(1, pas + 1):
                self._souris("mouseMoved", x + (a - x) * k / pas, y + (b - y) * k / pas, attendre=False, button="left", buttons=1)
                time.sleep(geste["duree"] / pas / 1000)
        finally:
            self._souris("mouseReleased", a, b, button="left", buttons=0, clickCount=1)

    def _roue(self, x, y, dy, cran=100, **plus):
        pas = max(1, math.ceil(abs(dy) / cran))
        for _ in range(pas):
            self._souris("mouseWheel", x, y, deltaX=0, deltaY=dy / pas, **plus)
            time.sleep(0.016)

    def _molette(self, geste, fin):
        vu = None if geste["ou"] else self._jouer("lire", 0, 0)
        x, y = self._lieu(geste["ou"], fin) if geste["ou"] else (vu["largeur"] / 2, vu["hauteur"] / 2)
        self._roue(x, y, geste["dy"])

    def _pincer(self, geste, fin):
        """Comme un pavé tactile le dit à une page : la molette, avec Ctrl."""
        x, y = self._lieu(geste["ou"], fin)
        self._roue(x, y, -100 * math.log(geste["facteur"]), cran=8, modifiers=2)

    def _saisir(self, geste, fin):
        self._toucher(geste, fin)
        if not self._jouer("champ", geste["remplacer"]):
            raise Empeche("selecteur", "ce n'est pas un champ où l'on écrit")
        self.tuyau.appeler("Input.insertText", {"text": geste["texte"]}, self._ici())

    def _touche(self, geste, _fin):
        nom, code, texte = TOUCHES[geste["touche"]]
        touche = {"key": nom, "code": {" ": "Space"}.get(nom, nom), "windowsVirtualKeyCode": code}
        self.tuyau.appeler("Input.dispatchKeyEvent", {"type": "keyDown" if texte else "rawKeyDown", **touche, **({"text": texte} if texte else {})}, self._ici())
        self.tuyau.appeler("Input.dispatchKeyEvent", {"type": "keyUp", **touche}, self._ici())

    def _attendre_geste(self, geste, fin):
        quoi = geste["quoi"]
        if isinstance(quoi, str):
            return self._lieu(quoi, fin, attendre=30)
        return self._attendre(lambda: False, min(quoi / 1000, max(0, fin - time.monotonic())), "")

    # ── Tracer ─────────────────────────────────────────────────────────────────────────────────

    def tracer(self, demande):
        if demande["etape"] == "finir":
            return self._finir()
        return self._enregistrer(COMPLET, TAMPON) if demande.get("complet") else self._commencer(demande["lab"])

    def _materiel(self):
        self._prouver()
        if self.carte["logiciel"]:
            raise Empeche("logiciel", f"le rendu se fait sans carte graphique ({self.carte['moteur'] or 'moteur inconnu'}) : une mesure n'y vaudrait rien")
        self.tuyau.appeler("Page.bringToFront", session=self._ici())

    def _commencer(self, lab):
        self._materiel()
        self._temoin(lab, origine_de(self.pages[self._ici()]["adresse"]) or self.adresses[0])
        self._arriver(lambda ici: self.tuyau.appeler("Page.reload", session=ici))
        vue = {}

        def partie():
            vue.update(self._jouer("horloge") or {})
            time.sleep(0.2)
            return vue.get("depart")

        if lab and not self._attendre(partie, 20, ""):
            raise Empeche("lab", "la session du Lab n'a pas commencé : l'app charge-t-elle la sonde (docs/lab.md) ?")
        return self._enregistrer(TRACES, prouvee=True)

    def _enregistrer(self, categories, tampon=0, prouvee=False):
        if not prouvee:
            self._materiel()
        self.trace = None
        self.trace_prete.clear()
        self.tuyau.appeler("Tracing.start", {"transferMode": "ReturnAsStream", "streamCompression": "gzip",
                                             "traceConfig": {"recordMode": "recordUntilFull", "includedCategories": list(categories), "excludedCategories": ["*"], **({"traceBufferSizeInKb": tampon} if tampon else {})}})  # fmt: skip
        vue = self._jouer("horloge")
        if not vue.get("visible"):
            self._jeter()
            raise Empeche("cachee", "la fenêtre est cachée ou réduite : une mesure n'y vaudrait rien")
        return {"horloge": vue, "carte": self.carte}, b""

    def _jeter(self):
        with contextlib.suppress(Rate):
            self.tuyau.appeler("Tracing.end")
            self.trace_prete.wait(5)
            if self.trace and self.trace.get("stream"):
                self.tuyau.appeler("IO.close", {"handle": self.trace["stream"]})

    def _finir(self):
        vue = self._jouer("horloge")
        self.tuyau.appeler("Tracing.end")
        self._attendre(self.trace_prete.is_set, 60, "la trace ne vient pas")
        flux, lots, poids = self.trace["stream"], [], 0
        while True:
            dit = self.tuyau.appeler("IO.read", {"handle": flux, "size": 1 << 20}, delai=30)
            lots.append(base64.b64decode(dit["data"]) if dit.get("base64Encoded") else dit["data"].encode())
            poids += len(lots[-1])
            if dit.get("eof") or poids > TRACE_MAX:
                break
        self.tuyau.appeler("IO.close", {"handle": flux})
        if poids > TRACE_MAX:
            raise Empeche("trace", f"trace de plus de {TRACE_MAX >> 20} Mo compressée, rien n'en est gardé : fais moins de gestes, ou plus courts")
        return {"horloge": vue, "perdue": self.trace.get("dataLossOccurred") is True}, b"".join(lots)


FAIRE = {"toucher": Navigateur._toucher, "glisser": Navigateur._glisser, "pincer": Navigateur._pincer, "molette": Navigateur._molette, "saisir": Navigateur._saisir,
         "touche": Navigateur._touche, "attendre": Navigateur._attendre_geste}  # fmt: skip
