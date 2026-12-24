"""La page publique (site/) : elle ne charge rien d'extérieur, n'a aucun script, et ce qu'elle nomme existe."""

import glob
import os
import re
import struct
import unittest
from html.parser import HTMLParser
from urllib.parse import urlsplit

from tests import OUTIL, lire

ADRESSE = "https://atboard.app"
PAGES = ("index.html", "404.html")
CHARGENT = {"src", "srcset", "poster", "data", "background", "action", "formaction", "ping"}  # `href` : selon la balise


class Balises(HTMLParser):
    def __init__(self, nom):
        super().__init__()
        self.vues = []
        self.feed(lire(f"site/{nom}"))

    def handle_starttag(self, tag, attrs):
        self.vues.append((tag, dict(attrs)))


def dimensions(chemin):
    """Largeur et hauteur d'un PNG ou d'un WebP (simple, ou étendu : « VP8X »)."""
    with open(chemin, "rb") as f:
        tete = f.read(32)
    if tete.startswith(b"\x89PNG"):
        return struct.unpack(">II", tete[16:24])
    if tete[12:16] == b"VP8X":
        return tuple(1 + int.from_bytes(tete[i:i + 3], "little") for i in (24, 27))
    if tete[12:16] != b"VP8 ":
        raise ValueError(f"format inattendu : {chemin}")
    return tuple(n & 0x3FFF for n in struct.unpack("<HH", tete[26:30]))


class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = {nom: Balises(nom).vues for nom in PAGES}

    def fichier(self, adresse):
        chemin = os.path.join(OUTIL, "site", urlsplit(adresse).path.removeprefix("./").lstrip("/") or "index.html")
        self.assertTrue(os.path.isfile(chemin), f"absent de site/ : {adresse}")
        return chemin

    def test_rien_d_exterieur_et_les_fichiers_existent(self):
        for nom, balises in self.pages.items():
            for tag, attrs in balises:
                self.assertNotIn(tag, {"script", "iframe", "form", "object", "embed", "base", "style"}, nom)
                self.assertFalse([a for a in attrs if a.startswith("on") or a == "style"], f"{nom} : <{tag}>")
                charges = [v for a, v in attrs.items() if a in CHARGENT]
                if tag == "link" and attrs["rel"] != "canonical":
                    charges.append(attrs["href"])
                for adresse in charges:
                    self.assertFalse(re.match(r"[a-z]+:|//", adresse, re.I), f"{nom} charge {adresse}")
                    self.fichier(adresse)

    def test_les_liens_menent_au_depot_ou_a_la_page(self):
        for nom, balises in self.pages.items():
            ids = {attrs["id"] for _, attrs in balises if "id" in attrs}
            for cible in (attrs["href"] for tag, attrs in balises if tag == "a"):
                if cible.startswith("#"):
                    self.assertIn(cible[1:], ids, nom)
                elif cible.startswith("https:"):  # aucune installation en service : le dépôt, et lui seul
                    self.assertTrue(cible.startswith("https://github.com/MC-Quentin/atboard"), f"{nom} : {cible}")
                    if "/blob/main/" in cible:
                        self.assertTrue(os.path.isfile(os.path.join(OUTIL, cible.split("/blob/main/")[1])), cible)
                else:
                    self.fichier(cible)

    def test_le_style_ne_charge_rien(self):
        self.assertIsNone(re.search(r"@import|@font-face|url\(|image-set\(", lire("site/style.css")))

    def test_les_images_disent_leurs_dimensions_et_leur_texte(self):
        for nom, balises in self.pages.items():
            sources = []
            for tag, attrs in balises:
                if tag == "source":
                    sources.append(attrs["srcset"])
                if tag != "img":
                    continue
                self.assertIn("alt", attrs, nom)
                for adresse in [attrs["src"], *sources]:
                    if not adresse.endswith(".svg"):
                        self.assertEqual(dimensions(self.fichier(adresse)), (int(attrs["width"]), int(attrs["height"])), adresse)
                sources = []
        for chemin in glob.glob(f"{OUTIL}/site/images/*"):
            self.assertLess(os.path.getsize(chemin), 150_000, chemin)

    def test_le_partage_et_le_domaine(self):
        metas = {a.get("property"): a.get("content") for tag, a in self.pages["index.html"] if tag == "meta"}
        image = metas["og:image"]
        self.assertTrue(image.startswith(f"{ADRESSE}/"))
        self.assertEqual(dimensions(self.fichier(image)), (int(metas["og:image:width"]), int(metas["og:image:height"])))
        self.assertEqual(lire("site/CNAME").strip(), urlsplit(ADRESSE).netloc)
        self.assertIn("User-agent: *", lire("site/robots.txt"))
        for chemin in glob.glob(f"{OUTIL}/site/**", recursive=True):  # rien d'oublié dans ce qui est publié
            if os.path.isfile(chemin):
                self.assertRegex(chemin, r"/(CNAME|robots\.txt|[\w-]+\.(html|css|svg|webp|png))$")


if __name__ == "__main__":
    unittest.main()
