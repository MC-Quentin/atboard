"""atboard-versions — le service de la page : ce qu'elle lit, ce qu'elle fait faire.

La page a SON origine (`reglages.ORIGIN`, https://dev.<domaine>) ; l'app du projet, quand il en sert une (main, ou le commit
d'un aperçu), en a une autre : le même hôte, à un autre port (`reglages.APP_SERVIE`). Le code d'un commit, qui tourne dans le
navigateur du propriétaire, ne peut donc ni lire la page ni déclencher ses actions. nginx (installation/nginx.conf) est seul
à joindre ce service, par une socket Unix réservée à son groupe (`reglages.SOCKET_PAGE`, `reglages.SOCKET_GROUP`), et c'est
lui qui n'ouvre la page qu'aux réseaux de `reglages.PAGE_RESEAUX` : ce service ne sait pas d'où vient une demande, il ne se
fie qu'à ce qui suit.

Trois gardes, dans cet ordre ; aucune écriture ne passe sans elles :
  l'origine         `Origin` est l'adresse de la page, exactement (le cookie de la session vaut aussi pour l'app : même hôte)
  la session        relue à chaque lecture et à chaque action (versions/acces.py) : celle qu'ouvre le mot de passe de
                    l'installation (mode « proprietaire »), ou celle du projet, que son serveur vérifie (mode « delegue ») ;
                    seul l'état de l'aperçu, sondé toutes les 2 s, garde alors un verdict 10 s
  le propriétaire   lancer, écrire, répondre, relire, fusionner, installer : lui seul (`reglages.PROPRIETAIRE` ; absent =
                    refusé). En mode « proprietaire », toute session est la sienne. En mode « delegue », un autre compte
                    admis consulte, sans rien lire de ce que le propriétaire et un agent se disent ; il choisit l'aperçu
                    qu'il regarde, et ne le prépare ou ne l'éteint que si l'installation choisit qui entre (un rôle exigé,
                    `reglages.ACCES_ROLE`) : quand tout compte du projet entre, cela aussi est au propriétaire

Plusieurs projets sur la page (socle/voisins.py) : `?projet=<préfixe>`, sur n'importe laquelle de ces adresses, mène au service de cette
installation-là, qui refait lui-même les trois gardes ; sans session valide, aucun préfixe ne dit s'il existe. D'un projet à sa propre adresse, rien.

Sans session : la page elle-même, qui ne porte aucune donnée, et de quoi ouvrir une session.
  GET  /                          la page (page/index.html)
  GET  /__versions/page/<empreinte>/{js,styles}/<fichier>   ses modules et ses styles (page.py) ; `js/installation.js` dit
                                  ce qu'elle sait de l'installation (socle/declaration.py)
  GET  /__vue/connexion           mode « proprietaire » : le formulaire du mot de passe (déjà connecté : 303 vers la page ;
                                  pas encore de mot de passe : il dit de lancer `atboard acces` sur la machine) ;
                                  mode « delegue » : 302 vers `reglages.ACCES_CONNEXION`, sinon 404
  POST /__vue/connexion           le formulaire (`mot_de_passe`), parti de la page : `Origin` exigé comme pour toute écriture.
                                  Juste : le cookie `reglages.TEMOIN_SESSION` et 303 vers la page ; faux : 401 et le
                                  formulaire ; trop d'échecs : 429 et `Retry-After`, rien n'est comparé avant la fin de l'attente
  POST /__vue/deconnexion         `Origin` exigé ; ferme la session de ce navigateur, efface son cookie, 303 vers
                                  /__vue/connexion
Avec une session :
  GET  /__versions/donnees        branches, PR (closes comprises), CI, relecture, historique complet, quotas des comptes,
                                  conversations des tâches, aperçu ; et ce qu'y ajoutent les modules du projet
  GET  /__versions/commit/<sha>   message entier et fichiers d'un commit
  GET  /traitements.json          (pas ici : machine/service.py) ce qui tourne sur la machine
  GET  /__versions/etat           l'aperçu : quoi, où il en est (« aucun » si aucun module du projet n'en sert) ; si le module en
                                  sert plusieurs : {apercus, construits, max} (apercu/ouverts.py)
  POST /__versions/voir           {"cible": "<sha>"} : prépare l'aperçu de ce commit (`atboard apercu`) ;
                                  au propriétaire seul si aucun rôle n'est exigé pour entrer
  POST /__versions/arreter        éteint l'aperçu, ou {"sha"} : celui-là, s'il y en a plusieurs ; de même
  POST /__versions/choisir        {"sha"} : CE navigateur regarde l'aperçu de ce commit (cookie `reglages.TEMOIN_VUE`) ;
                                  refusé s'il est éteint, ou si un autre l'a remplacé. Seule façon de choisir un aperçu : aucun lien ne
                                  peut y amener un navigateur. Noté comme ouvert si c'est le propriétaire
Le propriétaire seulement :
  POST /__versions/tache          {"consigne", "compte", "titre", "modele", "effort", "fichiers", "cle", "brouillon"} : lance une tâche (`atboard
                                  tache`) et rend son nom ; fichiers = les noms rendus par « joindre/~ » ; cle : le même envoi
                                  refait n'en lance pas une seconde ; brouillon = « <id>:<version> »
  GET  /__versions/conversation/<tache>[/<sous-agent>]   les messages de la conversation d'une tâche (conversations/), ou d'un de ses
                                  sous-agents (sous_agents.py) ; avant le premier, où en est son départ (taches/depart.py)
  GET  /__versions/actions/<tache>/<message|fin>[/<sous-agent>]   ce qu'il a fait juste avant ce message, une ligne par action
  GET  /__versions/image/<tache>/<fichier>   une image avant/après de cette tâche (captures/images.py)
  GET  /__versions/jointe/<place>/<fichier>  un fichier joint (conversations/jointes.py) : une image s'affiche, le reste se
                                  télécharge ; place = une tâche, ou « ~ », le brouillon d'une tâche pas encore lancée
  GET  /__versions/commandes/<tache>         ce que « /nom » lance dans sa session vivante : commandes du CLI et skills
  POST /__versions/joindre/<place>           le corps = un fichier (image de 4 Mo ; PDF, texte, .gz, .zip de 25 Mo), son nom
                                  d'origine dans `X-atboard-Nom` : le range au fil de l'eau, rend le nom qu'il lui donne
  GET  /__versions/brouillons     ce qui s'est écrit pour des tâches pas encore lancées (conversations/brouillons.py)
  POST /__versions/brouillon      {"id", "version", "texte", "titre", "compte", "reglages", "fichiers", "cle"} : le garde, rend sa version ;
                                  409 et celui d'ici s'il a changé sur un autre appareil depuis `version` ;
                                  "partie" et sa tâche si cet envoi (`cle`) est déjà parti
  POST /__versions/brouillon-retirer   {"id", "version"} : 409 et celui d'ici, gardé, s'il a changé depuis
  POST /__versions/ecrire         {"tache", "message", "modele", "effort", "fichiers", "compte"} : écrit dans la session vivante d'une
                                  tâche, ou rouvre sa session arrêtée avec ce message (vide : la rouvrir seulement) ;
                                  modele et effort (facultatifs) la règlent d'abord, pour elle seule ; compte : un autre prend la suite ; fichiers = les noms
                                  rendus par « joindre » ; « /nom … » lance une commande ou un skill de la session.
                                  Refus avec "sans_reglage" : le réglage seul a échoué, le message passerait sans lui
  POST /__versions/continuer      {"tache"} : accorde une tranche de plus à une tâche arrêtée par son seuil ; lui écrire aussi (tranche.py)
  POST /__versions/repondre       {"tache", "id", "empreinte", puis "decision": oui|non et "mot", ou "reponses": [{"choix": [rangs], "autre"}, …]} :
                                  répond à CETTE demande de Claude Code (question à choix, autorisation), telle qu'elle a été vue ;
                                  409 si elle a changé ou a déjà eu sa réponse. Ici et nulle part ailleurs : le crochet qui la
                                  tient n'écoute que ce service (conversations/attentes.py), aucune commande `atboard` ne le fait
  POST /__versions/interrompre    {"tache"} : arrête l'agent, ou ses sous-agents quand eux seuls travaillent (conversations/arret.py) ;
                                  rend « agent », « sous_agents » ou « message » (il n'avait pas commencé : à renvoyer)
  POST /__versions/veille         {"tache", "malgre"} : l'arrête s'il travaille, puis ferme sa session, qu'un message rouvre (conversations/fermeture.py) ;
                                  « reste » et ses programmes s'ils s'arrêtaient avec elle : rien n'est fermé sans `malgre`
  POST /__versions/corriger       {"pr", "points": ["R1", …]} : ces points de la relecture sont en cours de correction
  POST /__versions/relire         {"pr", "relecteur": l'un de `reglages.RELECTEURS`, "corriges"?} : demande une relecture (`atboard relire`)
  POST /__versions/classer        {"pr", "points", "annuler"} : écarte ces points, ni à corriger ni à compter, ou les rouvre
  POST /__versions/poser          {"tache", "tete"} : pose sur main, en un commit, le petit changement d'une tâche sans PR (poser.py) ; refusé si `[pr] toujours`
  POST /__versions/terminer       {"tache"} : retire une tâche qui n'a plus rien à elle (`atboard terminer`)
  POST /__versions/valider        {"pr", "tete"} : passe en prête le brouillon qu'il a essayé, à CETTE tête : sa CI part (valider.py)
  POST /__versions/fusionner      {"pr", "tete", "accord", "installer", "malgre"} : fusion dans main de CETTE tête, CI verte,
                                  et ce qu'elle exige (merge_requirements) ; malgre : avec des points bloquants encore ouverts ; la conversation
                                  de la tâche se ferme ensuite (`atboard clore`) ; une PR qui change l'installation de l'outil
                                  la met en service, si le bouton le disait (`installer`)
  GET  /__versions/connexions[/<compte>]   les comptes de l'installation et GitHub : connectés ou non ; où en est la connexion qu'on y fait
  POST /__versions/connecter      {"compte", puis rien, "code" ou "annuler": true} : lance le programme officiel de ce compte
                                  et rend son lien ; lui passe le code recollé ; ou l'abandonne
  POST /__versions/compte         {"connecteur", "nom", "sigle"} : ajoute un compte ; avec "id", change celui-là, et le "modele" et
                                  l'"effort" qu'une tâche y prend sans choix ; {"retirer": id} : retire un compte ajouté ici (parametres.py)
  POST /__versions/serveur        {"compte", "voulu", "sessions"} : allume ou éteint, pour ce projet, le serveur des sessions de l'app de
                                  ce compte ; 409 s'il en fermerait plus que la page n'en a montré (`sessions`)
  GET  /__versions/usage          ce que chaque compte a consommé, jour par jour (jetons/releve.py)
  GET  /__versions/seuils         les seuils de dépense d'une tâche, et ce qu'ont coûté les tâches récentes
  GET  /__versions/ajustes        tout ce que la page ajuste : la valeur de chacun, et d'où elle vient (socle/ajustes.py)
  POST /__versions/ajuster        {"valeurs": {"section.clé": valeur, ou null pour revenir au fichier de réglages}} (socle/ajustes.py)
  …    /__versions/memoire/…      les notes du projet : les lire, et y poser ce qu'il confirme (memoire/routes.py)
  …    /__versions/{chantiers,tests,contexte}/…   un chantier ; les tests hors de GitHub ; la fiche d'une tâche (ces trois fichiers, ici)
  …    /__versions/{jumelage,navigateur}/… et /__machine/…   les machines jumelées, leur compagnon, un profil pris sur l'une d'elles ; /__{versions,vue}/tester/… : « Tester »
  …    /__versions/impact/…       ce que touche une PR : composants, dépendances, tests, contrôles à la main ; et /__versions/explorateur/… (impact/routes.py)
  GET  /__versions/projets        les projets de la page, et où en est le dernier geste (outil/projets.py)
  POST /__versions/projet         {"github", "nom"} : ajoute ce dépôt aux projets de la page ; {"retirer": préfixe} : en retire un
  GET  /__versions/outil          la version de l'outil, toutes celles qui sont publiées avec leurs nouveautés, ses
                                  services (outil/nouveaute.py), et où en est la dernière mise à jour, ou la PR qui la porte
  POST /__versions/mettre-a-jour  {"version", "commit"} : installe cette version publiée, la dernière (outil/miseajour.py), dans une unité
                                  à part ; fixée par le dépôt du projet, y prépare une PR, ou reprend la sienne (maj_par_pr.py)
  POST /__versions/corriger-mise-a-jour   {"pr"} : confie cette PR, en échec, à un agent ; le même au second toucher
  POST /__versions/publier        {"niveau", "version", "commit"} : publie ce commit de main sous ce numéro, tels que la page les a
                                  montrés dans « donnees » ; refusé si le compte GitHub de la machine ne peut pas pousser dans le dépôt
  GET  /__versions/livraison      ce qui est en production et ce qui reste à livrer, si un module du projet le dit (livrer.py)
  POST /__versions/livraison-essai      {"choix": [clé, …], "marque"} : ce choix s'applique-t-il ? rend le commit exact, ou le conflit
                                  et ce qui le règle ; 409 et l'état neuf si main ou la production ont bougé
  POST /__versions/livraison-preparer   {"choix", "marque", "commit", "t", "accord", "composants"} : relit tout, pousse ce commit (`release/…`) et passe
                                  la main au module du projet, ou à une tâche d'agent ; 409 si rien n'est plus comme montré
  POST /__versions/livraison-accord     {"id", "maj", "t", "accord"} : l'accord de mettre en production ce que le module a préparé ; relit tout aussi
  …    /__versions/livraison/…    revenir à la version d'avant d'un composant, si le module le sait ; le journal d'une livraison (revenir.py)
  POST /__versions/installer      met en service l'installation que décrit main (outil/installer.py), dans une unité à part

Les routes des modules du projet (`modules.route`, socle/modules.py) : cherchées quand aucune de celles-ci ne répond, et gardées
ICI, selon l'origine qu'elles déclarent, avant que leur fonction soit appelée :
  « page »   une lecture : la session ; une écriture : les trois gardes
  « app »    la requête vient de l'app du projet, à son origine à elle : `Origin` est exactement `reglages.APP_SERVIE` et
             `Sec-Fetch-Site` est absent ou « same-origin » ; puis une session. En lecture, où un navigateur n'envoie pas
             `Origin` à sa propre origine, `Sec-Fetch-Site: same-origin` en tient lieu, et doit alors être là. Pas le
             propriétaire : la fonction vérifie ce qui lui est propre (un en-tête que nginx pose, par exemple). Fermée (404)
             si le projet ne sert pas d'app (`reglages.APP_MAIN` vide)
  La fonction, `fonction(handler, chemin)`, trouve qui demande dans `handler.compte` (« » : un compte sans identifiant) et
  `handler.proprietaire` ; elle lit le corps par `handler.read_body(limite)` (entier, ou None : trop long, déjà refusé) ou
  `handler.corps()` (au fil de l'eau), jamais autrement, et répond par `handler.send(code, corps)`. Ce qu'elle laisse sans
  le lire, le service le lit après elle ; ce qui lui échappe devient un 500 qui ne dit rien.
"""

import contextlib
import gzip
import json
import os
import re
import subprocess
import time
import urllib.parse

from atboard import conversations
from atboard.captures import images
from atboard.impact import routes as impact
from atboard.memoire import routes as memoire
from atboard.outil import miseajour, version
from atboard.relecture import points as relectures
from atboard.socle import commun, comptes, modules, reglages, serveur, voisins
from atboard.versions import acces, apercus, automatique, chantiers, connexions, contexte, donnees, echanges, fusion, gardees, historique, installation, jumelage, lab, lancer, livrer, maj_par_pr, navigateur, page, parametres, poser, publication, revenir, tester, tests, tranche, valider

SOCKET = reglages.SOCKET_PAGE
PARAMETRES = {"usage": parametres.usage, "seuils": parametres.seuils, "ajustes": parametres.ajustables, "projets": parametres.les_projets, "outil": parametres.outil}  # ce que lisent les réglages de la page
MAX_BODY = 64 * 1024
TYPES_IMAGE = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}
ACTIONS = ("choisir", "voir", "arreter")  # une session suffit, sauf `au_proprietaire`
FONT_TRAVAILLER = ("voir", "arreter")  # celles-là lancent ou arrêtent quelque chose sur la machine
DU_PROPRIETAIRE = ("tache", "ecrire", "continuer", "ajuster", "repondre", "interrompre", "veille", "poser", "terminer", "valider", "classer", "brouillon", "brouillon-retirer", "corriger", "relire", "fusionner", "installer", "connecter", "compte", "serveur", "projet", "mettre-a-jour", "corriger-mise-a-jour", "publier", "livraison-essai", "livraison-preparer", "livraison-accord")
POINT_RE = re.compile(r"^[A-Za-z]{1,3}\d{1,4}$")  # la référence d'un point de relecture : R12
AU_PROPRIETAIRE, SANS_PROPRIETAIRE = "réservé au compte du propriétaire", "compte du propriétaire non déclaré"
INCONNU = (404, {"erreur": "inconnu"})
# Ce qu'on lit dans l'app du projet quand une de ses routes est refusée, avant même que sa fonction soit appelée.
REFUS_APP = {401: "Session expirée", 403: "Demande refusée", 503: "Demande impossible"}
VUE = voisins.VUE  # ce que ce navigateur regarde, dit par nginx à l'adresse de l'app (installation/nginx.conf), et par lui seul


def est_proprietaire(compte):
    return bool(reglages.PROPRIETAIRE) and compte == reglages.PROPRIETAIRE


def au_proprietaire(route):
    """Cette écriture est-elle au propriétaire seul ? Préparer ou éteindre un aperçu fait travailler la machine : un autre
    compte ne le peut que si l'installation choisit qui entre (un rôle exigé), jamais quand tout compte du projet entre."""
    return route in DU_PROPRIETAIRE or route in FONT_TRAVAILLER and not reglages.ACCES_ROLE


class Handler(serveur.Reponses):
    server_version = "atboard-versions"
    compte, proprietaire = "", False  # qui demande, pour la route d'un module (posés par `module`)
    repondu, recu = False, None  # une réponse est-elle partie ; le corps qu'un module reçoit, ouvert avant lui

    def send_response(self, code, message=None):
        self.repondu = True
        super().send_response(code, message)

    def send(self, status, body=b"", ctype="application/json; charset=utf-8", extra=None):
        """False si l'appareil est parti avant la réponse."""
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        headers = {"Content-Type": ctype, "Cache-Control": "no-store"}
        if len(body) > 2048 and not ctype.startswith("image/") and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            body = gzip.compress(body, 6)
            headers["Content-Encoding"] = "gzip"
            headers["Vary"] = "Accept-Encoding"
        headers["Content-Length"] = str(len(body))
        headers.update(extra or {})
        return self.emettre(status, headers, body)

    def path_only(self):
        return self.path.split("?", 1)[0]

    def gate(self):
        """Le compte qui demande (« » pour l'état, qui n'en a pas besoin), ou None : la réponse est déjà partie."""
        cookie = self.headers.get("Cookie")
        verdict, account = (acces.verdict_etat(cookie), "") if self.path_only() == "/__versions/etat" else acces.verdict_for(cookie)
        if verdict == "ok":
            return account or ""
        self.send({"anonymous": 401, "forbidden": 403}.get(verdict, 503), {"erreur": verdict})
        return None

    def corps(self):
        """Le corps à lire, ou None : la réponse est déjà partie."""
        if self.recu is not None:  # la route d'un module : le même, pour que le service lise après elle ce qu'elle a laissé
            return self.recu
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0:
            self.send(400, {"erreur": "longueur"})
            return None
        return serveur.Corps(self.rfile, length)

    def read_body(self, limit=MAX_BODY):
        """Le corps entier, ou None : la réponse est déjà partie. Trop long, il se refuse : coupé, il dirait autre chose."""
        corps = self.corps()
        if corps is None:
            return None
        if corps.reste <= limit:
            return corps.read(corps.reste)
        corps.vider(8 << 20)
        self.send(413, {"erreur": "message trop long"})
        return None

    def refus(self, du_proprietaire):
        """(code, réponse) si cette action n'est pas permise à qui la demande, et le compte : origine, session, puis propriétaire."""
        # L'origine de la page seulement : le cookie de la session vaut pour tout l'hôte, l'app et ses aperçus compris.
        if self.headers.get("Origin") != reglages.ORIGIN:
            return (403, {"erreur": "origine"}), None
        verdict, account = acces.verdict_for(self.headers.get("Cookie"))
        if verdict != "ok":
            return ({"anonymous": 401, "forbidden": 403}.get(verdict, 503), {"erreur": verdict}), None
        if du_proprietaire and not est_proprietaire(account):
            return (403, {"erreur": AU_PROPRIETAIRE if reglages.PROPRIETAIRE else SANS_PROPRIETAIRE}), None
        return None, account

    def garde_module(self, origine, compte):
        """(code, réponse) si la route d'un module n'est pas permise à qui la demande, et le compte. `origine` : d'où elle
        doit venir (socle/modules.py). `compte` : la session est déjà vérifiée. Un refus se lit là où il arrive : la page
        lit un code (« origine », le verdict de la session) ; l'app du projet affiche ce qu'elle reçoit, donc des mots."""
        ecriture, get = self.command == "POST", self.headers.get
        if origine == "app":
            if not reglages.APP_MAIN:
                return INCONNU, None
            # L'app du projet, à son origine à elle, et aucun autre site. À sa propre origine, un navigateur n'envoie `Origin`
            # qu'en écriture : en lecture, c'est `Sec-Fetch-Site` qui dit d'où vient la demande, et il doit alors le dire.
            vient, site = get("Origin"), get("Sec-Fetch-Site")
            if not (vient == reglages.APP_SERVIE and site in (None, "same-origin") or not ecriture and vient is None and site == "same-origin"):
                return (403, {"erreur": REFUS_APP[403]}), None
            # Et passée par l'adresse de l'app : nginx y dit ce que ce navigateur regarde, et l'efface partout ailleurs.
            if not get(VUE):
                return (403, {"erreur": REFUS_APP[403]}), None
        elif origine == modules.MACHINE:  # aucune session : jamais l'écriture d'un navigateur, et sa fonction vérifie le jeton
            return (403, {"erreur": "origine"}) if ecriture and (get("Origin") or get("Sec-Fetch-Site")) else None, ""
        elif ecriture:
            return self.refus(True)
        if compte is not None:
            return None, compte
        verdict, compte = acces.verdict_for(get("Cookie"))
        if verdict != "ok":
            code = {"anonymous": 401, "forbidden": 403}.get(verdict, 503)
            return (code, {"erreur": REFUS_APP[code] if origine == "app" else verdict}), None
        return None, compte or ""

    def module(self, path, fonction, origine, compte=None):
        """La route d'un module du projet : sa fonction n'est appelée qu'APRÈS la garde de son origine. Ce qui lui échappe ne
        va ni au navigateur ni au journal : son type seulement."""
        corps = self.corps() if self.command == "POST" else None
        if self.command == "POST" and corps is None:
            return None
        refus, compte = self.garde_module(origine, compte)
        if refus:
            if corps is not None:  # avant tout refus : une connexion fermée sur un corps non lu devient un 502 chez nginx
                corps.vider(8 << 20)
            return self.send(*refus)
        self.compte, self.proprietaire, self.repondu, self.recu = compte, est_proprietaire(compte), False, corps
        self.vue = self.headers.get(VUE) or ""  # « main », « apercu.<adresse> » ; vide à l'adresse de la page
        try:
            return fonction(self, path)
        except Exception as exc:  # noqa: BLE001  le module d'un projet ne fait pas tomber la page
            commun.dire(f"module du projet, {path[:80]!r} : {type(exc).__name__}")
            if self.repondu:  # une réponse est déjà en route : on ne peut que couper
                self.close_connection = True
                return None
            return self.send(500, {"erreur": "module du projet"})
        finally:
            self.recu = None
            if corps is not None:  # ce qu'elle n'a pas lu (elle a refusé, elle a cassé) : sinon nginx répond 502 à sa place
                with contextlib.suppress(OSError):
                    corps.vider(8 << 20)

    def do_GET(self):
        if voisins.relayer(self, "versions", acces.verdict_etat):
            return None
        reglages.rafraichir()  # un compte ajouté d'ici ou d'un autre projet de la page
        path = self.path_only()
        if path in ("/", "/__versions", "/__versions/"):
            try:
                return self.send(200, page.accueil(), "text/html; charset=utf-8")
            except OSError:
                return self.send(503, "page absente : install.sh", "text/plain; charset=utf-8")
        if path.startswith(page.ROUTE):
            trouve = page.fichier(path)
            return self.send(200, trouve[0], trouve[1], {"Cache-Control": trouve[2]}) if trouve else self.send(*INCONNU)
        if path == acces.CONNEXION:
            return self.send(*acces.page_connexion(self.headers.get("Cookie")))
        if not path.startswith("/__versions/"):
            trouve = modules.trouver_route("GET", path)
            return self.module(path, *trouve) if trouve else self.send(*INCONNU)
        account = self.gate()
        if account is None:
            return None
        proprietaire = est_proprietaire(account)
        reserve = (403, {"erreur": AU_PROPRIETAIRE if reglages.PROPRIETAIRE else SANS_PROPRIETAIRE})
        route = path[len("/__versions/"):]
        try:
            if route == "donnees":
                body = donnees.data_payload()
                payload = json.loads(body)
                payload["apercu"] = apercus.constater()
                payload["moi"] = {"vue": acces.cookie_value(self.headers.get("Cookie"), apercus.VUE) or None, "proprietaire": proprietaire}
                payload["modeles"] = {compte: comptes.modeles(compte) for compte in comptes.tous()}
                payload["outil"], payload["page"] = version.constater(), page.contenu()[0]
                # Une mise à jour en route : la page va se taire un instant, ce n'est pas une panne. Le numéro dit ensuite à celle qui est ouverte de se recharger.
                payload["mise_a_jour"], payload["version"] = miseajour.GESTE.en_cours(), reglages.VERSION
                if not proprietaire:  # ce que le propriétaire et l'agent se disent n'est qu'à lui, comme ce qui reste à corriger
                    for cle in ("points", "publication", "chantiers", "discussions", "finies", "tests"):
                        payload.pop(cle, None)
                    for branch in payload.get("branches") or []:
                        task = branch.get("tache") or {}
                        for where, keys in ((task, ("titre", "description", "captures", "seuil", "livraison", "finie")), (branch.get("pr") or {}, ("tests", "verifications")),
                                            (task.get("conversation") or {}, ("question", "extrait", "attentes", "nb_sous_agents"))):
                            for key in keys:
                                where.pop(key, None)
                return self.send(200, json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
            if route == "etat":
                return self.send(200, apercus.constater())
            if route.startswith("commit/"):
                detail = historique.commit_detail(route[7:])
                return self.send(200, detail) if detail else self.send(404, {"erreur": "commit inconnu"})
            if route.startswith("conversation/"):
                return self.send_conversation(*route[13:].split("/")[:2]) if proprietaire else self.send(*reserve)
            if route.startswith("actions/"):
                return self.send_lu(echanges.read_actions, *(route[8:].split("/") + [""])[:3]) if proprietaire else self.send(*reserve)
            if route.startswith("image/"):
                return self.send_image(*(route[6:].split("/") + [""])[:2]) if proprietaire else self.send(*reserve)
            if route == "connexions" or route.startswith("connexions/"):
                if not proprietaire:
                    return self.send(*reserve)
                return self.send(200, {"connexion": connexions.suivre(route[11:])} if route[11:] else {"comptes": connexions.tous()})
            if route == "livraison":
                return self.send(200, {"livraison": livrer.constater()}) if proprietaire else self.send(*reserve)
            if route in PARAMETRES:
                return self.send(200, PARAMETRES[route]()) if proprietaire else self.send(*reserve)
            if route == "brouillons" or route.startswith(("jointe/", "commandes/")):
                if not proprietaire:
                    return self.send(*reserve)
                if route == "brouillons":
                    return self.send(200, {"brouillons": echanges.drafts()})
                if route.startswith("commandes/"):
                    return self.send(200, {"commandes": echanges.task_commands(route[10:])})
                return self.send_jointe(*(route[7:].split("/") + [""])[:2])
        except (RuntimeError, subprocess.SubprocessError, OSError) as exc:
            commun.dire(f"{route} : {exc}")
            return self.send(500, {"erreur": str(exc)[:300]})
        trouve = modules.trouver_route("GET", path)
        return self.module(path, *trouve, compte=account) if trouve else self.send(*INCONNU)

    def send_conversation(self, name, sous_agent=None):
        return self.send_lu(echanges.read_subagent, name, sous_agent) if sous_agent else self.send_lu(echanges.read_conversation, name)

    def send_lu(self, lire, name, *reste):
        try:
            found = lire(name, *reste)
        except Exception as exc:  # noqa: BLE001  le motif peut citer la conversation : son type suffit
            commun.dire(f"conversation de {name[:60]!r} : {type(exc).__name__}")
            return self.send(500, {"erreur": "conversation illisible"})
        return self.send(200, found) if found else self.send(404, {"erreur": "aucune conversation"})

    def send_image(self, name, fichier):
        """Une image d'une tâche. Nommée par son contenu : le navigateur la garde, mais la session est revérifiée à chaque fois."""
        image = images.lire_image(name, fichier)
        if image is None:
            return self.send(404, {"erreur": "image absente"})
        garde = {"Cache-Control": "private, no-cache", "ETag": f'"{fichier}"'}
        if self.headers.get("If-None-Match") == garde["ETag"]:
            return self.send(304, b"", "image/webp", garde)
        return self.send(200, image, "image/webp", garde)

    def send_jointe(self, place, fichier):
        """Un fichier joint. Nommé par son contenu, comme une image ; le navigateur n'interprète rien : une image se montre,
        tout le reste se télécharge sous son nom d'origine."""
        trouve = conversations.ouvrir_jointe(place, fichier)
        if trouve is None:
            return self.send(404, {"erreur": "fichier absent"})
        f, sorte, origine = trouve
        with f:
            headers = {"Content-Type": TYPES_IMAGE.get(sorte, "application/octet-stream"), "Cache-Control": "private, no-cache", "ETag": f'"{fichier}"',
                       "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"}  # fmt: skip
            if sorte not in TYPES_IMAGE:
                headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{urllib.parse.quote(origine, safe='')}"
            if self.headers.get("If-None-Match") == headers["ETag"]:
                return self.emettre(304, headers, b"")
            return self.emettre_fichier(200, {**headers, "Content-Length": str(os.fstat(f.fileno()).st_size)}, f)

    def recevoir_jointe(self, place):
        """Range le corps sans jamais le tenir en mémoire. Rien n'est écrit avant les trois gardes ; refusé, il est lu quand même."""
        corps = self.corps()
        if corps is None:
            return None
        refus = self.refus(True)[0]
        nom = None
        if not refus and place != conversations.BROUILLON and not echanges.task_path(place):
            refus = (400, {"erreur": "tâche inconnue"})
        if not refus:
            try:
                nom, err = conversations.joindre(place, corps, corps.reste, urllib.parse.unquote(self.headers.get("X-atboard-Nom") or ""))
                refus = (400, {"erreur": err}) if err else None
            except OSError as exc:
                commun.dire(f"joindre : {exc}")
                refus = (500, {"erreur": "fichier pas rangé"})
        corps.vider(conversations.OCTETS_FICHIER * 2)
        # `image` : le nom qu'attend une page restée ouverte depuis la version d'avant.
        return self.send(*refus) if refus else self.send(200, {"nom": nom, "image": nom})

    def session(self, path):
        """Ouvrir ou fermer la session du propriétaire (mode « proprietaire »). La seule écriture sans session, puisqu'elle
        l'ouvre : l'origine de la page est exigée comme partout, et c'est le mot de passe qui tient lieu du reste."""
        body = self.read_body(acces.OCTETS_FORMULAIRE)
        if body is None:
            return None
        if self.headers.get("Origin") != reglages.ORIGIN:
            return self.send(*acces.refus_origine())
        return self.send(*(acces.connecter(body) if path == acces.CONNEXION else acces.deconnecter(self.headers.get("Cookie"))))

    def do_POST(self):
        if voisins.relayer(self, "versions", acces.verdict_etat):
            return None
        reglages.rafraichir()
        path = self.path_only()
        if path in (acces.CONNEXION, acces.DECONNEXION) and reglages.ACCES_MODE == "proprietaire":
            return self.session(path)
        route = path[len("/__versions/"):] if path.startswith("/__versions/") else ""
        if route.startswith("joindre/") and route not in ("joindre/~lab-trace", "joindre/~machine"):  # au Lab, et aux machines jumelées : la même porte de nginx
            return self.recevoir_jointe(route[8:])
        if route not in ACTIONS + DU_PROPRIETAIRE:
            trouve = modules.trouver_route("POST", path)
            if trouve:
                return self.module(path, *trouve)
        # Avant tout refus : une connexion fermée sur un corps non lu devient un 502 chez nginx.
        body = self.read_body()
        if body is None:
            return None
        refus, account = self.refus(au_proprietaire(route))
        if refus:
            return self.send(*refus)
        try:
            data = json.loads(body or b"{}")
        except ValueError:
            return self.send(400, {"erreur": "json"})
        if not isinstance(data, dict):
            return self.send(400, {"erreur": "json"})
        try:
            if route == "choisir":
                cookie, err = apercus.choose_preview(str(data.get("sha") or ""), est_proprietaire(account))
                return self.send(409, {"erreur": err}) if err else self.send(200, {"etat": "choisi"}, extra={"Set-Cookie": cookie})
            if route == "voir":
                sha, err = apercus.start_preview(str(data.get("cible") or "").strip().lower())
                return self.send(400, {"erreur": err}) if err else self.send(202, {"etat": "preparation", "sha": sha})
            if route == "arreter":
                err = apercus.stop_preview(str(data.get("sha") or ""))
                return self.send(409, {"erreur": err}) if err else self.send(200, {"etat": "aucun"})
            if route in ("tache", "ecrire"):  # `images` : ce qu'envoie une page restée ouverte depuis la version d'avant
                noms = data.get("fichiers") or data.get("images")
                noms = [x for x in noms if isinstance(x, str)] if isinstance(noms, list) else []
            if route == "tache":
                partie, err = echanges.launch_task(*(str(data.get(key) or vide) for key, vide in (("consigne", ""), ("compte", reglages.COMPTE_DEFAUT), ("titre", ""), ("modele", ""), ("effort", ""))),
                                                   fichiers=noms, cle=str(data.get("cle") or "")[:40], brouillon=str(data.get("brouillon") or ""), **echanges.en_plus(data))  # fmt: skip
                return self.send(400, {"erreur": err}) if err else self.send(202, {"etat": "lancee", **partie, "t": round(time.time(), 3)})
            if route == "brouillon":
                garde, err = echanges.save_draft(data)
                if err and garde:
                    return self.send(409, {"erreur": err, "brouillon": garde})
                return self.send(400, {"erreur": err}) if err else self.send(200, {**garde, "t": round(time.time(), 3)})
            if route == "brouillon-retirer":
                garde = conversations.brouillons.retirer(f"{data.get('id')}:{data.get('version')}")
                return self.send(409, {"erreur": "modifié ailleurs", "brouillon": garde}) if garde else self.send(200, {"etat": "retire"})
            if route == "ecrire":
                etat, err = tranche.ecrire(*(str(data.get(key) or "") for key in ("tache", "message", "modele", "effort")), fichiers=noms, compte=str(data.get("compte") or ""))
                # `t` : l'heure d'ici, celle du journal. La page y compare l'heure des réponses, pour savoir si l'une d'elles a pu
                # partir après le réglage qu'elle vient de poser.
                return self.send(400, {"erreur": err, **({"sans_reglage": True} if etat else {})}) if err else self.send(202, {"etat": etat, "t": round(time.time(), 3)})
            if route == "repondre":
                reponse = {"reponses": data["reponses"]} if "reponses" in data else {"decision": data.get("decision"), "mot": str(data.get("mot") or "")}
                fait, err = echanges.answer(*(str(data.get(key) or "") for key in ("tache", "id", "empreinte")), reponse)
                return self.send(409, {"erreur": err}) if err else self.send(200, fait)
            if route in ("interrompre", "continuer"):
                fait, err = (echanges.interrupt if route == "interrompre" else tranche.continuer)(str(data.get("tache") or ""))
                return self.send(409, {"erreur": err}) if err else self.send(200, {"etat": fait})
            if route == "veille":
                fait, err = echanges.put_to_sleep(str(data.get("tache") or ""), data.get("malgre") is True)
                return self.send(409, {"erreur": err}) if err else self.send(200, fait)
            if route == "poser":
                fait, err = poser.poser(str(data.get("tache") or ""), str(data.get("tete") or ""))
                return self.send(400, {"erreur": err}) if err else self.send(200, {"etat": "posee", **fait})
            if route == "terminer":
                nom = str(data.get("tache") or "")
                code, out, err = lancer.run_atboard("terminer", nom, timeout=90) if reglages.NAME_RE.match(nom) else (2, "", "tâche inconnue")
                gardees.expire_payload()
                return self.send(200, {"etat": "terminee"}) if code == 0 else self.send(400, {"erreur": (err or out)[-300:]})
            if route in ("corriger", "classer"):
                number, points = data.get("pr"), data.get("points")
                if type(number) is not int or not isinstance(points, list) or not all(isinstance(x, str) and POINT_RE.match(x) for x in points) or not points:
                    return self.send(400, {"erreur": "demande invalide"})
            if route == "classer":
                err = relectures.classer(number, points, data.get("annuler") is True)
                gardees.expire_payload()
                return self.send(400, {"erreur": err}) if err else self.send(200, {"etat": "classes"})
            if route == "corriger":  # le message est parti par « ecrire » : ces points passent en correction
                code, out, err = lancer.run_atboard("corrige", str(number), *points, "--en-cours", timeout=60)
                return self.send(200, {"etat": "en_cours"}) if code == 0 else self.send(400, {"erreur": (err or out)[-300:]})
            if route == "relire":  # sans choix : le premier relecteur de l'installation
                number, reviewer = data.get("pr"), str(data.get("relecteur") or next(iter(reglages.RELECTEURS), ""))
                if not isinstance(number, int) or isinstance(number, bool) or number <= 0 or reviewer not in reglages.RELECTEURS:
                    return self.send(400, {"erreur": "demande invalide"})
                code, out, err = lancer.run_atboard("relire", str(number), "--avec", reviewer, *(["--corriges"] if data.get("corriges") is True else []), timeout=60)
                return self.send(202, {"etat": "demandee", "message": out[-300:]}) if code == 0 else self.send(400, {"erreur": (err or out)[-300:]})
            if route == "valider":
                err = valider.valider(data.get("pr"), data.get("tete"))
                return self.send(400, {"erreur": err}) if err else self.send(200, {"etat": "validee"})
            if route == "fusionner":
                suite, err = fusion.merge_pr(*(data.get(key) for key in ("pr", "tete", "accord", "installer", "malgre")))
                return self.send(400, {"erreur": err, **(suite or {})}) if err else self.send(200, {"etat": "fusionnee", **suite})
            if route == "connecter":  # le code recollé n'est redit nulle part : ni dans une réponse, ni au journal
                try:
                    fait = connexions.demander(str(data.get("compte") or ""), code=str(data["code"]) if data.get("code") else None, annuler=data.get("annuler") is True)
                except ValueError as exc:
                    return self.send(400, {"erreur": str(exc)})
                return self.send(202, {"connexion": fait})
            if route in ("compte", "ajuster"):
                try:
                    fait = parametres.ajuster(data) if route == "ajuster" else {"compte": parametres.retirer_compte(str(data["retirer"])) if data.get("retirer") else parametres.regler_compte(data)}
                except ValueError as exc:
                    return self.send(400, {"erreur": str(exc)})
                return self.send(200, fait)
            if route == "serveur":
                return self.send(*parametres.regler_serveur(data))
            if route == "projet":
                err = parametres.changer_projet(data)
                return self.send(400, {"erreur": err}) if err else self.send(202, {"etat": "en_cours"})
            if route == "mettre-a-jour":
                err = parametres.mettre_a_jour(data)
                return self.send(400, {"erreur": err}) if err else self.send(202, {"etat": "en_cours"})
            if route == "corriger-mise-a-jour":
                partie, err = maj_par_pr.confier(data)
                return self.send(400, {"erreur": err}) if err else self.send(202, {"etat": "lancee", **partie})
            if route in livrer.GESTES:
                try:
                    return self.send(*livrer.GESTES[route](data))
                except ValueError as exc:
                    return self.send(400, {"erreur": str(exc)})
            if route == "publier":
                numero, err = publication.publier(data)
                return self.send(400, {"erreur": err}) if err else self.send(200, {"version": numero})
            if route == "installer":
                err = installation.demander()
                return self.send(400, {"erreur": err}) if err else self.send(202, {"etat": "lancee"})
        except (RuntimeError, subprocess.SubprocessError, OSError, ValueError) as exc:
            commun.dire(f"{route} : {exc}")
            return self.send(500, {"erreur": str(exc)[:300]})
        return self.send(*INCONNU)


def main():
    modules.charger()  # au démarrage : un module qui ne se charge pas le dit ici, pas à la première demande
    for sujet in (lab, jumelage, navigateur, tester, contexte, tests, chantiers, revenir):
        sujet.brancher()
    memoire.brancher(poser.pousser)
    impact.brancher(gardees.expire_payload)
    for manque in acces.avertissements():
        commun.dire(manque)
    automatique.demarrer()
    commun.dire(f"atboard-versions : {SOCKET}")
    serveur.ServeurUnix(SOCKET, Handler).serve_forever()
