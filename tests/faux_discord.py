"""Un Discord en mémoire : il garde les messages de ses salons, les modifie, les efface, et tombe en panne quand on le lui demande.

Rien ne sort de la machine : il remplace `urllib.request.urlopen` du client (discord/api.py), et l'état s'écrit dans un dossier du test."""

import contextlib
import io
import json
import re
import time
import urllib.error

from atboard.discord import api
from atboard.socle import reglages
from tests.test_pr import regler
from tests.test_suivi import Discord

PROPRIETAIRE = "4242"
PAGE = "https://dev.example.org/__versions/"


class FauxDiscord:
    def __init__(self):
        self.messages, self.appels, self.panne, self.suivant = {}, [], None, 0

    def refus(self, http, code=0):
        return urllib.error.HTTPError("u", http, "x", {}, io.BytesIO(json.dumps({"message": "non", "code": code}).encode()))

    def urlopen(self, requete, timeout=None):
        methode, corps = requete.get_method(), json.loads(requete.data) if requete.data else None
        salon, ident, demande = re.fullmatch(rf"{re.escape(api.API)}/channels/(\d+)/messages(?:/(\d+))?(?:\?(.*))?", requete.full_url).groups()
        self.appels.append((methode, ident, corps))
        if self.panne == "muet":
            raise OSError("réseau coupé")
        rendu = getattr(self, methode)(salon, ident, corps, demande)
        if self.panne == "reponse perdue" and methode == "POST":  # il l'a fait, on ne le saura pas
            raise TimeoutError("délai dépassé")
        return contextlib.closing(io.BytesIO(json.dumps(rendu).encode() if rendu is not None else b""))

    def POST(self, salon, _, corps, __):
        if self.panne in (400, 403):
            raise self.refus(self.panne)
        assert len(corps["content"]) <= api.LIMIT, len(corps["content"])
        self.suivant += 1
        ident = str((int(time.time() * 1000 - api.EPOQUE) << 22) + self.suivant)
        self.messages[ident] = {"id": ident, "salon": salon, "author": {"bot": True}, **corps}
        return self.messages[ident]

    def PATCH(self, _, ident, corps, __):
        if ident not in self.messages:
            raise self.refus(404, 10008)
        self.messages[ident].update(corps)
        return self.messages[ident]

    def DELETE(self, _, ident, __, ___):
        if self.messages.pop(ident, None) is None:
            raise self.refus(404, 10008)

    def GET(self, salon, _, __, demande):
        apres = int(re.search(r"after=(\d+)", demande)[1])
        return [m for m in self.messages.values() if m["salon"] == salon and int(m["id"]) > apres]


class AvecFaux(Discord):
    """Les salons réglés, un propriétaire, un Discord en mémoire."""

    def setUp(self):
        super().setUp()
        self.regler_discord()
        regler(self, DISCORD={**reglages.DISCORD, "proprietaire": PROPRIETAIRE}, ADRESSE_PAGE=PAGE, REGISTRE=f"{self.tmp}/taches", SUIVI=f"{self.tmp}/suivi.json")
        self.faux = FauxDiscord()
        self.reseau.side_effect = self.faux.urlopen

    def niveaux(self, **voulus):
        regler(self, DISCORD={**reglages.DISCORD, "niveaux": {**reglages.DISCORD["niveaux"], **voulus}})

    def textes(self):
        return [m["content"] for m in self.faux.messages.values()]

    def sonnent(self):
        """Les messages qui font sonner un téléphone ; tous les autres partent en silence."""
        out = []
        for m in self.faux.messages.values():
            if m["allowed_mentions"].get("users"):
                self.assertEqual((m["allowed_mentions"], m["flags"], m["content"].startswith(f"<@{PROPRIETAIRE}> ")), ({"parse": [], "users": [PROPRIETAIRE]}, 0, True))
                out.append(m["content"].removeprefix(f"<@{PROPRIETAIRE}> "))
            else:
                self.assertEqual((m["allowed_mentions"], m.get("flags")), ({"parse": []}, api.SILENCE))
        return out

    def verbes(self):
        faits, self.faux.appels = [methode for methode, _, _ in self.faux.appels], []
        return faits
