"""Un réglage n'est écrit qu'une fois. Ce qui vit hors de Python — l'exemple de réglages, les unités, nginx, la page — dit la
même chose que atboard/socle/reglages.py, et le chargeur des réglages fait ce qu'annonce sa notice.

Le chargeur se lit dans un SOUS-PROCESSUS par cas (`ATBOARD_CONFIG=… python3 -c …`) : le module des réglages n'est jamais
rechargé dans le processus des tests, les autres garderaient ses valeurs. nginx ne tourne pas ici : sa configuration rendue
est lue par installation/forme.py (blocs, directives, variables, `map`), qui tient lieu de ce que `nginx -t` dirait de sa forme.
"""

import ast
import functools
import glob
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

from atboard import commandes
from atboard.apercu import etat
from atboard.conversations import jointes
from atboard.socle import declaration, modules, reglages
from atboard.taches import rc
from atboard.versions import acces, apercus, mot_de_passe, service
from installation import exemple, rendre
from installation.forme import OU, Conf, arbre
from tests import OUTIL, lire
from tests.aides import TETE

LIRE = """
import json, re
from atboard.socle import reglages as r
def dit(v):
    if isinstance(v, re.Pattern): return ["motif", v.pattern]
    if isinstance(v, dict): return {str(k): dit(x) for k, x in v.items()}
    return [dit(x) for x in v] if isinstance(v, (list, tuple)) else v
print(json.dumps({n: dit(getattr(r, n)) for n in dir(r) if n.isupper() and not n.startswith("_")}))
"""
RENDRE = "import json; from installation import rendre; print(json.dumps({'unites': rendre.unites(), 'pages': rendre.pages(), 'nginx': rendre.nginx()}))"
PROJET = '[projet]\nnom = "Projet"\ndepot = "/srv/projet"\ndomaine = "example.org"\n'
APP = '[apercu]\nmain = "http://127.0.0.1:5173"\n'


def lance(code, toml, **env):
    """Ce code dans un processus neuf, avec ce fichier de réglages (None : aucun) : le processus fini."""
    propre = {k: v for k, v in os.environ.items() if not k.startswith("ATBOARD_") and k != "HEAVY_LOCK"}
    with tempfile.TemporaryDirectory() as tmp:
        if toml is not None:
            with open(f"{tmp}/projet.toml", "w", encoding="utf-8") as f:
                f.write(toml)
        env = {**propre, "HOME": "/root", "ATBOARD_CONFIG": "" if toml is None else f"{tmp}/projet.toml", **env}
        return subprocess.run([sys.executable, "-B", "-c", code], cwd=OUTIL, env=env, capture_output=True, text=True, timeout=60)


def charger(toml, **env):
    """{NOM: valeur} des réglages que donne ce fichier, lus par un processus neuf."""
    fait = lance(LIRE, toml, **env)
    assert fait.returncode == 0, fait.stderr
    return json.loads(fait.stdout)


def a_sa_place(r):
    """Ces réglages, comme si leur fichier était dans /etc/atboard : ce qui se garde à côté de lui ne diffère plus d'un dossier à l'autre."""
    return {nom: x.replace(os.path.dirname(r["CONFIG"]), reglages.DOSSIER_CONFIG) if isinstance(x, str) else x for nom, x in r.items()}


# D'autres installations que celle des tests (un accès délégué, une app), pour ce qui se rend autrement chez elles.
ESSAI = {"ATBOARD_PAGE_ORIGINE": "https://dev.example.org:9443", "ATBOARD_APP_ORIGINE": "https://dev.example.org:9444",
         "ATBOARD_VERSIONS_SOCKET": "/run/atboard-essai/page.sock", "ATBOARD_TRAITEMENTS_SOCKET": "/run/atboard-essai/traitements.sock"}  # fmt: skip
CAS = {
    "nue": (PROJET, {}),  # un mot de passe, pas d'app
    "gardee": (PROJET + APP, {}),  # un mot de passe, une app
    "autre": ('prefixe = "second-projet"\n' + PROJET.replace("example.org", "example.net") + APP, {}),  # la même, sous un autre préfixe
    "essai": (None, ESSAI),  # celle des tests, à l'essai à côté d'elle-même (essai.sh)
}


@functools.lru_cache(maxsize=None)
def rendu(cas):
    """{unites, pages, nginx} rendus pour cette installation, par un processus neuf (une fois par passage des tests)."""
    toml, env = CAS[cas]
    fait = lance(RENDRE, lire("tests/config.toml") if toml is None else toml, **env)
    assert fait.returncode == 0, fait.stderr
    return json.loads(fait.stdout)


# ── Lire la configuration rendue (installation/forme.py) ──────────────────────────────────────


def le_serveur(conf, port):
    """Le serveur HTTPS de cette configuration qui écoute sur ce port."""
    (trouve,) = [s for s in conf.serveurs if ("listen", [str(port), "ssl", "http2"], None) in s]
    return trouve


def regles(directives):
    """Les `allow` et `deny` d'un bloc, dans l'ordre : [("allow", "10.0.0.0/8"), ("deny", "all")]."""
    return [(nom, args[0]) for nom, args, _ in directives if nom in ("allow", "deny")]


def lieux(serveur):
    """{« = /chemin » : ses directives} des `location` d'un serveur."""
    return {" ".join(args): enfants for nom, args, enfants in serveur if nom == "location"}


def une(directives, nom):
    """Les arguments de la seule directive de ce nom dans ce bloc."""
    (trouvee,) = [args for n, args, _ in directives if n == nom]
    return trouvee


class LecteurDeNginx(unittest.TestCase):
    """installation/forme.py : il ne vaut que s'il refuse ce que nginx refuserait."""

    def test_il_lit_les_blocs_les_chaines_et_les_commentaires(self):
        lu = arbre('map $a $b { default ""; "~^x{1,3};$" y; } # fin\nserver { listen 443 ssl http2; location / { return 302 /; } }')
        self.assertEqual(lu[0], ("map", ["$a", "$b"], [("default", [""], None), ("~^x{1,3};$", ["y"], None)]))
        self.assertEqual(lu[1][2][1], ("location", ["/"], [("return", ["302", "/"], None)]))

    def test_il_refuse_ce_qui_ne_se_ferme_pas_et_ce_qui_n_est_pas_a_sa_place(self):
        for faux in ("server { listen 80;", "server { listen 80 }", "listen 80; }", "server { ; }", 'server { root "/x; }'):
            with self.assertRaises(ValueError, msg=faux):
                arbre(faux)
        fautes = Conf("map $http_a $b { } map $http_c $b { } server { limit_req_zone x; location / { proxy_pass $inconnue; error_page 502 @absente; if ($host) { try_files /x =404; } } location / { } }").fautes()
        self.assertEqual(len(fautes), 6, fautes)

    def test_un_map_se_lit_comme_nginx(self):
        conf = Conf('map $http_x $v { default d; EXACT e; "~^(?<_n>[0-9]+)$" "n$_n"; "~^1" jamais; }\nmap "$v:$http_y" $w { default 0; "e:oui" 1; }')
        self.assertEqual([conf.vaut("$v", {"http_x": x}) for x in ("exact", "12", "z", "")], ["e", "n12", "d", "d"])
        self.assertEqual((conf.vaut("[$w]", {"http_x": "Exact", "http_y": "oui"}), conf.vaut("$w", {"http_y": "oui"})), ("[1]", "0"))


# ── L'exemple de réglages ──────────────────────────────────────────────────────────────────────


TABLES = {"ecrit": "comptes.*", "defaut": "comptes.*.defaut", "declare": "connecteurs.*"}  # la table que tient chaque variable de connecteurs.py


class Exemple(unittest.TestCase):
    """installation/reglages.exemple.toml : tous les réglages, chacun à sa valeur par défaut."""

    def lus(self):
        """{(section, clé)} de ce que reglages.py lit dans le fichier ; un compte : « comptes.* »."""
        lus = set()
        for n in ast.walk(ast.parse(lire("atboard/socle/reglages.py"))):
            if not isinstance(n, ast.Call) or not n.args or not isinstance(n.args[0], ast.Constant):
                continue
            if isinstance(n.func, ast.Name) and n.func.id == "_lu":
                lus.add((n.args[0].value, n.args[1].value))
            elif isinstance(n.func, ast.Attribute) and n.func.attr == "get":
                cible = n.func.value
                if isinstance(cible, ast.Name) and cible.id == "contenu":
                    lus.add(("", n.args[0].value))
        for n in ast.walk(ast.parse(lire("atboard/socle/connecteurs.py"))):  # et de ce qu'il fait d'un compte, ou d'un connecteur déclaré
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and isinstance(n.func.value, ast.Name) and n.func.value.id in TABLES:
                lus.add((TABLES[n.func.value.id], n.args[0].value))
        return lus | {("comptes.*", "connecteur"), ("comptes.*", "dossier")}  # ceux-là se lisent compte après compte (`lire`)

    def ecrits(self):
        """{(section, clé)} de ce que l'exemple écrit, ses « # » ôtés."""
        complet = exemple.complet()
        comptes = complet.pop("comptes").values()
        ecrits = {("connecteurs.*", cle) for declare in complet.pop("connecteurs").values() for cle in declare}
        ecrits |= {("comptes.*", cle) for compte in comptes for cle in compte} | {(f"comptes.*.{cle}", sous) for compte in comptes for cle, valeur in compte.items() if isinstance(valeur, dict) for sous in valeur}
        for section, contenu in complet.items():
            ecrits |= {(section, cle) for cle in contenu} if isinstance(contenu, dict) else {("", section)}
        return ecrits

    def test_chaque_reglage_lu_y_est_et_chaque_reglage_ecrit_est_lu(self):
        lus, ecrits = self.lus(), self.ecrits()
        self.assertGreater(len(lus), 60)
        self.assertEqual((sorted(lus - ecrits), sorted(ecrits - lus)), ([], []))
        sections = {section for section, _ in lus}
        self.assertLessEqual({"projet", "machine", "chemins", "outils", "comptes.*", "connecteurs.*", "codex", "pr", "worktree", "apercu", "page", "acces", "discord", "relecture", "outil", "modules"}, sections)

    def test_le_debut_suffit_un_projet_un_domaine_un_compte(self):
        tel = tomllib.loads(exemple.texte())
        self.assertEqual({section: contenu for section, contenu in tel.items() if contenu}, {"projet": {"nom": "Projet", "depot": "/srv/projet", "domaine": "example.org"}, "comptes": {"principal": {"connecteur": "claude"}}})

    def test_ses_valeurs_sont_celles_que_l_outil_prend_sans_elles(self):
        """Ôter tous les « # » des réglages ne change rien : chaque valeur écrite est bien la valeur par défaut."""
        tel, complet = a_sa_place(charger(exemple.texte())), a_sa_place(charger(exemple.texte(decommente=True)))
        self.assertEqual({nom: (tel[nom], complet[nom]) for nom in tel if tel[nom] != complet[nom] and nom != "CONFIG"}, {})
        self.assertEqual((tel["PREFIXE"], tel["HOTE"], tel["COMPTE_DEFAUT"], tel["WT_PREPARER_DELAI"]), ("atboard", "dev.example.org", "principal", 600))

    def test_le_connecteur_qu_il_declare_peut_servir(self):
        r = charger(exemple.texte() + "\n" + re.sub(r"(?m)^#   ", "", exemple.DECLARE.search(exemple.texte())[0]) + '[comptes.maison]\nconnecteur = "interne"\n')
        self.assertEqual((r["CONNECTEURS_REFUSES"], r["AUTRES"].get("maison"), "maison" in r["RELECTEURS"]), ({}, "interne", True))
        self.assertEqual(exemple.ecarts({"connecteurs": {"a": {"programe": "x", "commencer": "x"}}}), [("[connecteurs.a] programe", "inconnu de l'outil (une faute de frappe ?)"), ("[connecteurs.a] commencer", "ignoré : une liste est attendu")])

    def test_ce_qu_un_fichier_a_d_inconnu_ou_d_ignore_se_voit(self):
        faux = tomllib.loads('prefixe = 3\n[projet]\ndomain = "x"\n[apercu]\nport = "8443"\n[comptes.a]\ncapacite = 2\ndefaut = { effor = "high" }\n[discord.salons]\nlibre = "1"\n[inconnue]\na = 1\n')
        self.assertEqual([nom for nom, _ in exemple.ecarts(faux)], ["prefixe", "[projet] domain", "[apercu] port", "[comptes.a.defaut] effor", "inconnue"])
        self.assertEqual(exemple.ecarts(tomllib.loads(lire("tests/config.toml"))), [])


    def test_un_genre_de_message_mal_ecrit_se_voit_et_garde_son_niveau(self):
        faux = PROJET + '[discord]\nproprietaire = "42"\n[discord.niveaux]\nrelecture = "maintenant"\nfusion = "souvent"\nfusions = "point"\n'
        self.assertEqual([nom for nom, _ in exemple.ecarts(tomllib.loads(faux))], ["[discord.niveaux] fusions"])
        niveaux = charger(faux)["DISCORD"]["niveaux"]
        self.assertEqual((niveaux["relecture"], niveaux["fusion"], niveaux["decision"], len(niveaux)), ("maintenant", "point", "maintenant", 9))


# ── Le chargeur ────────────────────────────────────────────────────────────────────────────────


class Chargeur(unittest.TestCase):
    def test_sans_fichier_les_valeurs_par_defaut(self):
        r = charger("[outils]\nclaude = \"true\"\n")
        self.assertEqual((r["PROFILS"], r["COMPTE_DEFAUT"]), ({"principal": "/root/.claude"}, "principal"))  # aucune table : un compte, chez le programme qui est là
        r = charger(None)
        self.assertEqual((r["CONFIG"], r["PREFIXE"], r["PROJET"], r["HOTE"], r["ADRESSE_PAGE"], r["ACCES_MODE"], r["APP_MAIN"]), (None, "atboard", "Projet", "localhost", "https://localhost", "proprietaire", ""))
        self.assertEqual((r["DOMICILE"], r["ESSAI"], r["BRANCHE"], r["ORIGINE"]), ("/root", False, "main", "origin/main"))

    def test_des_reglages_essayes_ailleurs_ne_touchent_pas_a_la_page_en_service(self):
        """Le mot de passe, ses sessions et le jeton de Discord sont à côté des réglages qui les nomment : les mêmes réglages, copiés pour un essai,
        ont les leurs, même s'ils disent où est l'état de la page en service."""
        installe, a_cote = f"{reglages.DOSSIER_CONFIG}/atboard", ("ACCES_FICHIER", "ACCES_SESSIONS", "DISCORD_ENV")
        for essai in (charger(PROJET), charger(PROJET + '[chemins]\netat = "/var/lib/atboard-taches"\n')):
            self.assertNotEqual(os.path.dirname(essai["CONFIG"]), reglages.DOSSIER_CONFIG)
            self.assertEqual([os.path.dirname(essai[x]) for x in a_cote], [os.path.dirname(essai["CONFIG"])] * 3)
        self.assertEqual([charger(None)[x] for x in a_cote], [f"{installe}.acces", "/var/lib/atboard-taches/sessions.json", f"{installe}.discord.env"])
        self.assertEqual(reglages._a_cote(f"{reglages.DOSSIER_CONFIG}/mon-projet.toml", "atboard.acces"), f"{installe}.acces")  # une installation : dans /etc/atboard, comme avant

    def test_le_prefixe_nomme_tout_ce_qui_est_a_l_installation(self):
        a, b = charger(PROJET), charger('prefixe = "second-projet"\n' + PROJET)
        self.assertEqual((b["PAGE_UNITE"], b["STATE"], b["SOCKET_PAGE"], b["TEMOIN_SESSION"], b["RC_UNITE"], b["ACCES_FICHIER"]),
                         ("second-projet-versions.service", "/var/lib/second-projet-taches", "/run/second-projet-versions/page.sock", "__Host-second-projet_session", "second-projet-rc@{}.service", f"{os.path.dirname(b['CONFIG'])}/second-projet.acces"))  # fmt: skip
        # Tout ce qui porte le préfixe chez l'une le porte chez l'autre : rien n'est resté écrit avec « atboard ».
        # L'outil lui-même (son dossier, sa commande par défaut, le dossier commun des réglages) n'est pas à une installation, la file des
        # traitements lourds et celle des mises à jour sont à la machine, et le fichier de réglages est là où on l'a mis (un dossier temporaire
        # peut porter n'importe quel nom). Le dossier de l'outil dans l'état (A_PART) est sous STATE, qui porte déjà le préfixe.
        commun = {"ATBOARD", "COMMANDE", "DOSSIER_CONFIG", "CONFIG", "VERROU", "VERROU_MISE_A_JOUR", "DETENTEUR", "A_PART"}
        portent = {nom for nom, valeur in a.items() if isinstance(valeur, str) and "atboard" in valeur.replace(a["OUTIL"], "")} - commun
        self.assertGreater(len(portent), 20)
        self.assertEqual({nom: b[nom] for nom in portent if "second-projet" not in b[nom]}, {})
        self.assertEqual(b["ESSAI_UNITE"], ["motif", r"^second\-projet-essai(-\d+)?-page\.service$"])
        for faux in ('"Mon Projet"', '"-x"', "3", '"' + "a" * 32 + '"'):
            self.assertEqual(charger(f"prefixe = {faux}\n")["PREFIXE"], "atboard", faux)

    def test_la_file_des_traitements_lourds_est_a_la_machine(self):
        """Deux projets installés chacun de son côté, sans rien régler : une seule place à eux deux, comme chacun le demande."""
        files = [charger(texte)["VERROU"] for texte in (PROJET, 'prefixe = "second-projet"\n' + PROJET, 'prefixe = "autre"\n[chemins]\nverrou = "/run/lock/a-lui.lock"\n')]
        self.assertEqual(files, ["/run/lock/atboard-heavy.lock"] * 2 + ["/run/lock/a-lui.lock"])

    def test_le_domaine_donne_l_adresse_de_la_page(self):
        r = charger('[projet]\ndomaine = " Example.ORG. "\n[apercu]\nport = 9000\n')
        self.assertEqual((r["DOMAINE"], r["HOTE"], r["ADRESSE_PAGE"], r["ORIGIN"], r["APP_ORIGIN"], r["APP_SERVIE"], r["ACCES_HOTE"]),
                         ("example.org", "dev.example.org", "https://dev.example.org", "https://dev.example.org", "https://dev.example.org:9000", "https://dev.example.org:9000", "dev.example.org"))  # fmt: skip

    def test_les_comptes(self):
        r = charger('[machine]\ndomicile = "/home/outil"\n[outils]\ncodex = "true"\n[comptes.un]\ncapacite = 5\nmodeles = ["opus", 3]\n[comptes.deux]\nnom = "Le second"\ncapacite = 99\ndefaut = { effort = "max" }\n'
                    '[comptes.trois]\ndossier = "/ailleurs/"\ncapacite = "4"\n[comptes.zero]\ncapacite = 0\n[comptes.codex]\n[comptes.Mauvais]\n[comptes.quatre-cinq]\n')  # fmt: skip
        self.assertEqual(r["PROFILS"], {"un": "/home/outil/.claude", "deux": "/home/outil/.claude-deux", "trois": "/ailleurs", "zero": "/home/outil/.claude-zero"})
        self.assertEqual((r["COMPTE_DEFAUT"], r["RC_CAPACITY"], r["NOMS_COMPTES"]), ("un", {"un": 5, "deux": 2, "trois": 2, "zero": 0}, {"un": "Un", "deux": "Le second", "trois": "Trois", "zero": "Zero", "codex": "ChatGPT"}))
        self.assertEqual((r["MODELES"]["un"], r["MODELES"]["deux"], r["DEFAUTS_COMPTES"]["un"], r["DEFAUTS_COMPTES"]["deux"]),
                         (["opus"], ["opus", "sonnet", "haiku"], {"modele": "opus", "effort": "high"}, {"modele": "opus", "effort": "max"}))  # fmt: skip
        self.assertEqual((list(r["RELECTEURS"]), r["CLAUDE_STATE"]["un"], r["CLAUDE_STATE"]["trois"]), (["codex", "un", "deux", "trois", "zero"], "/home/outil/.claude.json", "/ailleurs/.claude.json"))

    def test_le_compte_par_defaut_est_le_premier_ecrit_quel_que_soit_son_connecteur(self):
        r = charger('[machine]\ndomicile = "/h"\n[comptes.principal]\nconnecteur = "mistral"\n')
        self.assertEqual((r["COMPTE_DEFAUT"], r["COMPTE_CLAUDE"], r["PROFILS"], r["AUTRES"]["principal"]), ("principal", "", {}, "mistral"))  # aucun compte Claude que personne n'a demandé
        r = charger('[comptes.gem]\nconnecteur = "gemini"\n[comptes.un]\n[comptes.deux]\n')
        self.assertEqual((r["COMPTE_DEFAUT"], r["COMPTE_CLAUDE"]), ("gem", "un"))

    def test_un_reglage_du_mauvais_type_garde_sa_valeur_par_defaut(self):
        r = charger('machine = "pas une table"\n[projet]\nnom = 3\n[apercu]\nport = "8443"\n[codex]\nactif = "non"\n[pr]\nrisque_etiquete = 1\nrisque_defaut = "enorme"\n'
                    '[worktree]\ndelai = true\nliens = ".env"\n[acces]\nmode = "autre"\nroutes = [["h", 80], "x"]\n[page]\nreseaux = ["10.0.0.0/8", 4]\n')  # fmt: skip
        self.assertEqual((r["PROJET"], r["APP_PORT"], r["CODEX_ACTIF"], r["RISQUE_ETIQUETE"], r["RISQUE_DEFAUT"], r["WT_PREPARER_DELAI"], r["WT_LIENS"]), ("Projet", 8443, True, False, "moyen", 600, []))
        self.assertEqual((r["ACCES_MODE"], r["ACCES_ROUTES"], r["PAGE_RESEAUX"], r["SOCKET_GROUP"], r["SLICE"]), ("proprietaire", [], ["10.0.0.0/8"], "www-data", "agents.slice"))

    def test_un_fichier_illisible_le_dit_en_une_ligne(self):
        for toml, ailleurs in (("[projet\nnom = ", {}), (None, {"ATBOARD_CONFIG": "/nulle/part/projet.toml"})):
            fait = lance(LIRE, toml, **ailleurs)
            self.assertNotEqual(fait.returncode, 0)
            self.assertRegex(fait.stderr.strip(), r"^atboard : réglages illisibles \(/\S+projet\.toml\) : .+$")
            self.assertEqual((fait.stdout, "Traceback" in fait.stderr), ("", False))

    def test_sans_qu_on_le_nomme_le_fichier_est_le_seul_ou_celui_du_dossier_courant(self):
        code = ("import json, os, sys; from atboard.socle import reglages as r\ndel os.environ['ATBOARD_CONFIG']; r.DOSSIER_CONFIG = sys.argv[1]\n"
                "vus = []\nfor ici in sys.argv[2:]:\n    os.chdir(ici)\n    try:\n        vus.append(r._trouver()[0])\n    except SystemExit as refus:\n        vus.append('refus : ' + str(refus))\nprint(json.dumps(vus))")  # fmt: skip
        with tempfile.TemporaryDirectory() as tmp:
            for nom in ("a", "b", "b-worktrees/t", "seule"):
                os.makedirs(f"{tmp}/{nom}")
            for dossier, nom in (("seule", "a"), ("deux", "a"), ("deux", "b")):
                os.makedirs(f"{tmp}/{dossier}", exist_ok=True)
                with open(f"{tmp}/{dossier}/{nom}.toml", "w", encoding="utf-8") as f:
                    f.write(f'[projet]\ndepot = "{tmp}/{nom}"\n' + (f'worktrees = "{tmp}/{nom}-worktrees/"\n' if nom == "a" else ""))  # b : ses worktrees par défaut
            vus = [json.loads(subprocess.run([sys.executable, "-B", "-c", code, f"{tmp}/{dossier}", f"{tmp}/a", f"{tmp}/b-worktrees/t", tmp], cwd=OUTIL, env={**os.environ, "ATBOARD_CONFIG": ""},
                                             capture_output=True, text=True, check=True).stdout) for dossier in ("seule", "deux", "vide")]  # fmt: skip
        self.assertEqual(vus[0], [f"{tmp}/seule/a.toml"] * 3)  # une seule installation : c'est elle, d'où qu'on soit
        self.assertEqual(vus[1][:2], [f"{tmp}/deux/a.toml", f"{tmp}/deux/b.toml"])  # deux : celle du dépôt ou des worktrees où l'on est
        # ailleurs, rien ne dit laquelle : un refus qui les nomme, plutôt que d'agir avec les réglages d'une autre ou par défaut
        self.assertTrue(vus[1][2].startswith("refus : ") and "a.toml" in vus[1][2] and "b.toml" in vus[1][2] and "ATBOARD_CONFIG" in vus[1][2], vus[1][2])
        self.assertEqual(vus[2], [None] * 3)

    def test_une_version_installee_trouve_les_siens_d_ou_qu_on_la_lance(self):
        """Deux installations, un dossier courant qui n'est à personne, ou à l'autre : sa commande, ses crochets et ses minuteurs marchent."""
        code = ("import sys; from atboard.socle import reglages as r\nr.DOSSIER_CONFIG, r.OUTIL = sys.argv[1:3]\nimport os; del os.environ['ATBOARD_CONFIG']\nprint(r._trouver()[0])")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            for d in ("etc", "lib-a/2026", "usr/local/lib/b-dev", "b"):
                os.makedirs(f"{tmp}/{d}")
            for nom, plus in (("a", f'[chemins]\ninstallation = "{tmp}/lib-a"\n'), ("b", "")):
                with open(f"{tmp}/etc/{nom}.toml", "w", encoding="utf-8") as f:
                    f.write(f'prefixe = "{nom}"\n[projet]\ndepot = "{tmp}/{nom}"\n{plus}')
            for outil, ici, attendu in ((f"{tmp}/lib-a/2026", "/", "a"), (f"{tmp}/lib-a/2026", f"{tmp}/b", "a"), ("/usr/local/lib/b-dev/2026", "/", "b"), (f"{tmp}/lib-a-autre/2026", f"{tmp}/b", "b")):
                fait = subprocess.run([sys.executable, "-B", "-c", code, f"{tmp}/etc", outil], cwd=ici, env={**os.environ, "ATBOARD_CONFIG": "", "PYTHONPATH": OUTIL}, capture_output=True, text=True)
                self.assertEqual((fait.stdout.strip(), fait.stderr), (f"{tmp}/etc/{attendu}.toml", ""), (outil, ici))

    def test_montre_chez_un_autre_la_porte_est_la_sienne_et_le_reste_a_soi(self):
        with tempfile.TemporaryDirectory() as tmp:
            for nom, texte in (("porte", 'prefixe = "porte"\n[projet]\ndomaine = "example.net"\n[acces]\nmode = "delegue"\ntemoin = "sid"\nrole = "admin"\nproprietaire = "x"\nroutes = [["::1", 80, "/moi"]]\n[chemins]\netat = "/srv/etat"\n'),
                               ("chaine", f'[page]\nchez = "{tmp}/porte.toml"\n')):  # fmt: skip
                with open(f"{tmp}/{nom}.toml", "w", encoding="utf-8") as f:
                    f.write(texte)
            r = charger(f'prefixe = "second"\n[projet]\ndomaine = "ignore.example.org"\n[acces]\nproprietaire = "moi"\n[page]\nchez = "{tmp}/porte.toml"\n')
            self.assertEqual((r["HOTE"], r["ORIGIN"], r["ADRESSE_PAGE"]), ("dev.example.net", "https://dev.example.net", "https://dev.example.net/__versions/?projet=second"))
            self.assertEqual((r["ACCES_MODE"], r["ACCES_TEMOIN"], r["ACCES_ROLE"], r["ACCES_ROUTES"], r["PROPRIETAIRE"]), ("delegue", "sid", "admin", [["::1", 80, "/moi"]], "x"))
            self.assertEqual((r["TEMOIN_SESSION"], r["ACCES_FICHIER"], r["ACCES_SESSIONS"], r["PAGE_ENV"]), ("__Host-porte_session", f"{tmp}/porte.acces", f"{tmp}/porte.sessions.json", "/etc/porte-versions.env"))
            self.assertEqual((r["PREFIXE"], r["STATE"], r["SOCKET_PAGE"], r["ATBOARD"]), ("second", "/var/lib/second-taches", "/run/second-versions/page.sock", "/usr/local/bin/atboard-second"))
            fait = lance(LIRE, f'[page]\nchez = "{tmp}/chaine.toml"\n')  # une page qui n'en a pas : personne ne répondrait
            self.assertTrue(fait.returncode and "doit nommer l'installation qui a la page" in fait.stderr, fait.stderr)

    def test_un_essai_change_ses_adresses_et_ses_sockets_sans_changer_d_installation(self):
        essai = {"ATBOARD_PAGE_ORIGINE": "https://dev.example.org:9443", "ATBOARD_APP_ORIGINE": "https://dev.example.org:9444", "ATBOARD_VERSIONS_SOCKET": "/run/x/page.sock",
                 "ATBOARD_TRAITEMENTS_SOCKET": "/run/x/t.sock", "ATBOARD_COMMANDE": "/depot/bin/atboard", "ATBOARD_TRAITEMENTS_JOURNAL": "/run/x/t.jsonl"}  # fmt: skip
        sans, avec = a_sa_place(charger(PROJET)), a_sa_place(charger(PROJET, **essai))
        self.assertEqual((avec["ESSAI"], avec["ORIGIN"], avec["APP_SERVIE"], avec["SOCKET_PAGE"], avec["SOCKET_MACHINE"], avec["ATBOARD"], avec["TRAITEMENTS"]), (True, *essai.values()))
        differents = {nom for nom in sans if sans[nom] != avec[nom] and nom != "CONFIG"}
        self.assertEqual(differents, {"ESSAI", "ORIGIN", "APP_SERVIE", "SOCKET_PAGE", "SOCKET_MACHINE", "ATBOARD", "TRAITEMENTS", "CHARGE"})  # ni l'adresse de la page, ni l'état


# ── Les unités ─────────────────────────────────────────────────────────────────────────────────


class Unites(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.unites = rendre.unites()

    def champs(self, nom, cle):
        return re.findall(rf"(?m)^{cle}=(.*)$", self.unites[nom])

    def test_leurs_noms_sont_ceux_des_reglages(self):
        self.assertLessEqual({reglages.PAGE_UNITE, reglages.MACHINE_UNITE, reglages.SUIVI_UNITE, reglages.RC_UNITE.format("")}, set(self.unites))
        self.assertEqual({nom for nom in self.unites if not nom.startswith(reglages.PREFIXE + "-")}, set())
        self.assertEqual({os.path.basename(g) for g in glob.glob(f"{OUTIL}/installation/systemd/*") if os.path.basename(g).startswith(("atboard", reglages.PREFIXE))}, set())  # un gabarit n'a pas de préfixe
        minuteurs = {nom.removesuffix(".timer") for nom in self.unites if nom.endswith(".timer")}
        self.assertEqual({nom for nom in minuteurs if f"{nom}.service" not in self.unites}, set())
        self.assertEqual(len(minuteurs), 7)

    def test_chaque_service_a_ses_reglages_et_ce_qu_il_lance_existe(self):
        for nom in (n for n in self.unites if n.endswith(".service")):
            environnement = self.champs(nom, "Environment")
            self.assertIn(f"ATBOARD_CONFIG={os.path.abspath(reglages.CONFIG)}", environnement, nom)
            self.assertIn(f"HOME={reglages.DOMICILE}", environnement, nom)
            for commande in self.champs(nom, "ExecStart") + self.champs(nom, "ExecStop"):
                programme, *arguments = commande.split()
                if programme == rendre.PYTHON and arguments[0] == "-m":
                    self.assertTrue(os.path.exists(f"{OUTIL}/{arguments[1].replace('.', '/')}.py"), commande)
                    self.assertEqual(self.champs(nom, "WorkingDirectory"), [f"{reglages.INSTALLATION}/courant"], nom)  # d'où `-m atboard…` se trouve
                elif programme == reglages.ATBOARD:
                    self.assertIn(arguments[0], commandes.COMMANDES, commande)
                else:
                    lanceur = (arguments[0] if programme == rendre.PYTHON else programme).removeprefix(reglages.LIBEXEC + "/")
                    self.assertIn(lanceur, os.listdir(f"{OUTIL}/bin"), commande)

    def test_la_page_et_le_releve_repondent_quand_les_agents_sont_freines(self):
        for nom, socket in ((reglages.PAGE_UNITE, reglages.SOCKET_PAGE), (reglages.MACHINE_UNITE, reglages.SOCKET_MACHINE)):
            self.assertEqual(self.champs(nom, "RuntimeDirectory"), [os.path.dirname(socket).removeprefix("/run/")], nom)
            self.assertEqual((self.champs(nom, "Slice"), self.champs(nom, "Restart")), (["system.slice"], ["always"]), nom)
            self.assertTrue(self.champs(nom, "MemoryMax"), nom)
        dans_la_tranche = {nom for nom in self.unites if self.champs(nom, "Slice") == [reglages.SLICE]}
        self.assertEqual(dans_la_tranche, {f"{reglages.PREFIXE}-{n}.service" for n in ("rc@", "suivi-pr", "jetons", "brief", "relecture")})

    def test_les_serveurs_remote_control(self):
        nom = reglages.RC_UNITE.format("")
        self.assertEqual(self.champs(nom, "PIDFile"), [rc.fichier_pid("%i")])
        self.assertEqual((self.champs(nom, "ExecStart"), self.champs(nom, "ExecStop")), ([f"{reglages.LIBEXEC}/atboard-rc %i start"], [f"{reglages.LIBEXEC}/atboard-rc %i stop"]))
        self.assertEqual(self.champs(nom, "Type"), ["forking"])
        lanceur = lire("bin/atboard-rc")  # il ne porte aucun réglage : ni un compte, ni un dossier
        self.assertEqual([mot for mot in (*reglages.PROFILS, reglages.DOMICILE, reglages.RC_DIR) if re.search(rf"(?<![\w/]){re.escape(mot)}(?![\w/])", lanceur)], [])

    def test_aucun_chemin_personnel_ni_fuseau_en_dur(self):
        chemins = {c for nom in self.unites for c in self.champs(nom, "Environment") if c.startswith("PATH=")}
        self.assertEqual(chemins, {"PATH=" + ":".join(dict.fromkeys([os.path.dirname(reglages.CLAUDE), *rendre.CHEMIN_SYSTEME]))})  # `[outils]`, puis le système
        gabarits = "\n".join(lire(os.path.relpath(g, OUTIL)) for g in glob.glob(f"{OUTIL}/installation/systemd/*"))
        for interdit in ("/root", "/home/", ".nvm", "Europe/", "agents.slice", "www-data", "/usr/local", "/run/", "/etc/"):
            self.assertNotIn(interdit, gabarits)
        self.assertEqual(set(re.findall(r"OnCalendar=.*", "\n".join(self.unites.values()))), {f"OnCalendar=*-*-* {h}" for h in ("01:30:00", "04:30:00", "07:00:00", "18:00:00")})


# ── nginx ──────────────────────────────────────────────────────────────────────────────────────


class Nginx(unittest.TestCase):
    """La configuration rendue, pour quatre installations : celle des tests (accès délégué, une app), un mot de passe sans
    app, un mot de passe et une app sous un autre préfixe, et un essai à côté de la première."""

    @classmethod
    def setUpClass(cls):
        cls.conf = Conf(rendre.nginx())
        cls.nue, cls.gardee, cls.autre, cls.essai = (Conf(rendu(cas)["nginx"]) for cas in CAS)
        cls.page, cls.app = le_serveur(cls.conf, 443), le_serveur(cls.conf, reglages.APP_PORT)

    def test_sa_forme_est_celle_que_nginx_accepte(self):
        for nom in ("conf", "nue", "gardee", "autre", "essai"):
            conf = getattr(self, nom)
            self.assertEqual(conf.fautes(), [], nom)
            self.assertEqual(rendre.MARQUE.findall(conf.texte), [], nom)
        self.assertEqual({nom for nom in re.findall(r"(?m)^\s*([a-z_]+) ", lire("installation/nginx.conf")) if nom not in OU and nom != "default"}, set())

    def test_les_adresses_et_les_sockets_sont_celles_des_reglages(self):
        self.assertEqual({tuple(une(s, "server_name")) for s in self.conf.serveurs}, {(reglages.HOTE,)})
        self.assertEqual(len(self.conf.serveurs), 3)  # le port 80, qui renvoie en HTTPS ; la page ; l'app
        relais = {lieu: une(directives, "proxy_pass")[0] for lieu, directives in lieux(self.page).items() if not lieu.startswith("@")}
        self.assertEqual(relais.pop("= /traitements.json"), f"http://unix:{reglages.SOCKET_MACHINE}")
        self.assertEqual(set(relais.values()), {f"http://unix:{reglages.SOCKET_PAGE}"})
        self.assertEqual(une(lieux(self.app)["^~ /__vue/"], "proxy_pass"), [f"http://unix:{reglages.SOCKET_PAGE}"])
        (amont,) = [enfants for nom, args, enfants in self.conf.arbre if nom == "upstream"]
        self.assertEqual("http://" + une(amont, "server")[0], reglages.APP_MAIN)
        self.assertEqual(une(lieux(self.app)["^~ /__versions"], "return"), ["302", reglages.ORIGIN + "/"])
        self.assertEqual((une(self.page, "ssl_certificate"), une(self.page, "ssl_certificate_key")), ([f"/etc/letsencrypt/live/{reglages.HOTE}/fullchain.pem"], [f"/etc/letsencrypt/live/{reglages.HOTE}/privkey.pem"]))
        for serveur, nommee in ((self.page, "@hors_reseau"), (self.page, "@page_indisponible"), (self.app, "@hors_reseau"), (self.app, "@app_indisponible")):
            self.assertEqual(une(lieux(serveur)[nommee], "root"), [f"{reglages.INSTALLATION}/courant/pages"])  # les pages de secours de la version en service
            self.assertIn(une(lieux(serveur)[nommee], "try_files")[0].removeprefix("/"), rendre.pages())

    def test_la_page_ne_s_ouvre_que_des_reseaux_regles(self):
        ouverts = [("allow", reseau) for reseau in reglages.PAGE_RESEAUX]
        dehors = [("allow", r) for r in reglages.PAGE_RESEAUX if r not in ("127.0.0.1", "::1")]
        for serveur in (self.page, self.app):
            self.assertEqual(regles(serveur), [*ouverts, ("deny", "all")])
            self.assertIn(("error_page", ["403", "@hors_reseau"], None), serveur)
            self.assertEqual(regles(lieux(serveur)["@hors_reseau"]), [("allow", "all")])  # l'écran de qui est dehors se lit de partout
        self.assertEqual(regles(lieux(self.page)["= /"]), [])  # la page nue, sans donnée : aussi depuis la machine (une sonde)
        donnees = {**{lieu: d for lieu, d in lieux(self.page).items() if lieu not in ("= /", "@hors_reseau", "@page_indisponible")}, "app ^~ /__vue/": lieux(self.app)["^~ /__vue/"]}
        self.assertEqual(set(donnees), {"/", "^~ /__versions/joindre/", "= /traitements.json", "app ^~ /__vue/"})
        for lieu, directives in donnees.items():
            # Avec une app, ni données ni actions depuis la machine : le serveur du projet y tourne.
            self.assertEqual(regles(directives), [("deny", "127.0.0.0/8"), ("deny", "::1"), *dehors, ("deny", "all")], lieu)
            self.assertIn(("if", ["($remote_addr", "=", "$server_addr)"], [("return", ["403"], None)]), directives, lieu)
        for lieu, directives in lieux(le_serveur(self.nue, 443)).items():  # sans app : les réseaux de la page, tels quels
            if lieu not in ("= /", "@hors_reseau", "@page_indisponible"):
                self.assertEqual((regles(directives), [n for n, _, _ in directives if n == "if"]), ([*ouverts, ("deny", "all")], []), lieu)

    def test_les_tailles_laissent_passer_ce_que_le_service_accepte_et_rien_de_plus(self):
        octets = lambda taille: int(taille[:-1]) << {"k": 10, "m": 20}[taille[-1]]  # noqa: E731
        self.assertEqual(octets(une(self.page, "client_max_body_size")[0]), service.MAX_BODY)
        self.assertGreaterEqual(service.MAX_BODY, acces.OCTETS_FORMULAIRE)  # le formulaire de connexion passe par la même limite
        joindre = octets(une(lieux(self.page)["^~ /__versions/joindre/"], "client_max_body_size")[0])
        self.assertTrue(jointes.OCTETS_FICHIER < joindre <= jointes.OCTETS_FICHIER + (2 << 20))
        self.assertEqual(une(lieux(self.app)["/"], "client_max_body_size"), ["0"])  # ce que l'app reçoit, c'est elle qui le borne

    def test_ce_que_ce_navigateur_regarde(self):
        with mock.patch.object(etat, "constater", return_value={"etat": "pret", "sha": TETE, "adresse": "12.0.255"}), mock.patch.object(modules, "capacites", lambda: frozenset({"apercu"})), \
                mock.patch.object(apercus, "mark_opened"):  # fmt: skip
            pose = apercus.choose_preview(TETE, True)[0].split(";")[0]  # ce que le service pose…
        v, port = reglages.PREFIXE, rendre.valeurs_du_nginx()["APERCU_PORT"]
        lu = lambda cookie, variable: self.conf.vaut(f"${v}_{variable}", {"http_cookie": cookie})  # noqa: E731
        for cookie in (pose, f"a=1; {pose}; b=2", f"a=1;{pose}"):  # … nginx le lit, où qu'il soit parmi les cookies
            self.assertEqual([lu(cookie, x) for x in ("choix", "vue", "amont", "temoin")], ["apercu.12.0.255", "apercu", f"http://127.12.0.255:{port}", f"{reglages.APERCU_ACTIF}/12.0.255"])
        for cookie in ("", "a=1", f"{reglages.TEMOIN_VUE}=main", f"x{pose}", f"{reglages.TEMOIN_VUE}=apercu.1.2", f"{reglages.TEMOIN_VUE}=apercu.1.2.3.4", f"{reglages.TEMOIN_VUE}=apercu.1.2.3/../x",
                       f"{reglages.TEMOIN_VUE}=http://ailleurs", f"{reglages.TEMOIN_VUE}=apercu.1.2.3456"):  # fmt: skip
            self.assertEqual([lu(cookie, x) for x in ("choix", "vue", "amont", "temoin")], ["main", "main", f"http://{v}_main", "/"], cookie)
        for adresse in ("0.0.7", "255.255.255", "1.2", "a.b.c", "1.2.3.4"):  # la même règle que l'outil pour une adresse d'aperçu
            self.assertEqual(lu(f"{reglages.TEMOIN_VUE}=apercu.{adresse}", "vue") == "apercu", bool(reglages.ADRESSE_RE.match(adresse)), adresse)
        principal = lieux(self.app)["/"]
        self.assertEqual((une(principal, "proxy_pass"), une(lieux(self.app)["= /__vue/main"], "return")), ([f"${v}_amont"], ["302", "/"]))
        self.assertIn(("if", ["(!-e", f"${v}_temoin)"], [("return", ["502"], None)]), principal)  # un aperçu remplacé : « éteint », jamais un autre commit
        self.assertEqual([args[1].split(";")[0] for n, args, _ in lieux(self.app)["= /__vue/main"] if n == "add_header" and args[0] == "Set-Cookie"], [f"{reglages.TEMOIN_VUE}=main"])
        self.assertEqual([args for n, args, _ in lieux(self.app)["^~ /__vue/"] if n == "proxy_set_header" and args[0] == "X-Atboard-Vue"], [["X-Atboard-Vue", f"${v}_choix"]])
        self.assertIn(("proxy_set_header", ["X-Atboard-Vue", ""], None), self.page)  # jamais dit par une requête venue de la page

    def test_la_session_de_la_page_ne_va_jamais_au_serveur_du_projet(self):
        jeton = secrets.token_urlsafe(32)
        session = mot_de_passe.temoin(jeton).split(";")[0]
        self.assertEqual(session, f"{reglages.TEMOIN_SESSION}={jeton}")
        passe = lambda cookie: self.conf.vaut(f"${reglages.PREFIXE}_cookies", {"http_cookie": cookie})  # noqa: E731
        for recu, transmis in ((session, ""), (f"{session}; a=1", "a=1"), (f"a=1; {session}", "a=1"), (f"a=1; {session}; b=2", "a=1; b=2"), (f"a=1;{session};b=2", "a=1;b=2"),
                               ("a=1; b=2", "a=1; b=2"), ("", ""), (f"x{session}", f"x{session}"), (f"a={reglages.TEMOIN_SESSION}", f"a={reglages.TEMOIN_SESSION}"),
                               (f"{session}; a=1; {reglages.TEMOIN_SESSION}=autre", ""), (f"a=1; {session}; {session}", "")):  # fmt: skip
            self.assertEqual(passe(recu), transmis, recu)
        autres = ["a=1", "theme=sombre", f"{reglages.TEMOIN_VUE}=main", "session_projet=du-projet"]
        for rang in range(len(autres) + 1):  # où qu'elle soit : elle seule est retirée, les autres passent dans l'ordre
            self.assertEqual(passe("; ".join([*autres[:rang], session, *autres[rang:]])), "; ".join(autres), rang)
        self.assertIn(("proxy_set_header", ["Cookie", f"${reglages.PREFIXE}_cookies"], None), lieux(self.app)["/"])
        # Le service de la page, lui, la reçoit telle quelle, avec `Origin` et `Sec-Fetch-Site` : rien ne les réécrit.
        self.assertEqual([args[0] for n, args, _ in lieux(self.app)["^~ /__vue/"] if n == "proxy_set_header" and args[0] in ("Cookie", "Origin", "Sec-Fetch-Site")], [])

    def test_avec_un_mot_de_passe_l_app_est_gardee_par_la_session_de_la_page(self):
        app, v = lieux(le_serveur(self.gardee, 8443)), "atboard"
        self.assertIn(("auth_request", ["/__vue/session"], None), app["/"])
        self.assertIn(("error_page", ["401", "=", "@connexion"], None), app["/"])
        self.assertIn(("if", [f"(${v}_session", "=", "", ")"], [("return", ["302", f"https://dev.example.org{acces.CONNEXION}"], None)]), app["/"])  # sans jeton : au formulaire
        self.assertEqual(une(app["@connexion"], "return"), ["302", f"https://dev.example.org{acces.CONNEXION}"])
        question = app["= /__vue/session"]
        self.assertIn(("internal", [], None), question)  # jamais appelée du dehors
        self.assertEqual(une(question, "proxy_pass"), ["http://unix:/run/atboard-versions/page.sock:/__versions/etat"])
        self.assertIn('"/__versions/etat"', lire("atboard/versions/service.py"))  # la route qui répond 200 ou 401 (acces.verdict_etat)
        self.assertEqual((une(question, "proxy_cache_key"), une(question, "proxy_cache_valid")), ([f"${v}_session"], ["200", "10s"]))
        jeton = secrets.token_urlsafe(32)
        self.assertTrue(mot_de_passe.JETON_RE.match(jeton))
        cle = lambda cookie: self.gardee.vaut(f"${v}_session", {"http_cookie": cookie})  # noqa: E731
        self.assertEqual([cle(c) for c in (f"__Host-atboard_session={jeton}", f"a=1; __Host-atboard_session={jeton}; b=2")], [jeton[:16]] * 2)  # le début du jeton, jamais le jeton
        for faux in ("", "a=1", f"__Host-atboard_session={jeton[:42]}", f"__Host-atboard_session={jeton}x", f"__Host-atboard_session={jeton[:20]}!{jeton[21:]}", f"x__Host-atboard_session={jeton}"):
            self.assertEqual(cle(faux), "", faux)  # sans jeton bien formé : au formulaire, sans rien demander au service
        for sans in (self.conf, self.nue):  # accès délégué, ou pas d'app : rien de tout cela
            self.assertNotIn("auth_request", sans.texte)
            self.assertNotIn("proxy_cache", sans.texte)

    def test_la_porte_du_mot_de_passe_est_freinee_par_appareil(self):
        for conf in (self.nue, self.gardee):
            page = lieux(le_serveur(conf, 443))[f"= {acces.CONNEXION}"]
            self.assertEqual(une(page, "proxy_pass"), ["http://unix:/run/atboard-versions/page.sock"])
            self.assertEqual(une(page, "limit_req")[0], "zone=atboard_connexion")
            (zone,) = [args for nom, args, _ in conf.arbre if nom == "limit_req_zone"]
            self.assertEqual(zone[:2], ["$atboard_essai", "zone=atboard_connexion:1m"])
            self.assertEqual([conf.vaut("$atboard_essai", {"request_method": m, "binary_remote_addr": "ADR"}) for m in ("POST", "GET", "HEAD")], ["ADR", "", ""])  # seul l'envoi compte
        self.assertEqual(une(lieux(le_serveur(self.gardee, 8443))[f"= {acces.CONNEXION}"], "return"), ["302", f"https://dev.example.org{acces.CONNEXION}"])  # jamais saisi à l'adresse de l'app
        self.assertNotIn("limit_req", self.conf.texte)  # accès délégué : pas de mot de passe ici
        self.assertNotIn(f"= {acces.CONNEXION}", lieux(self.page))
        politique = [args[1] for n, args, _ in le_serveur(self.nue, 443) if n == "add_header" and args[0] == "Referrer-Policy"]
        self.assertEqual(politique, ["same-origin"])  # `no-referrer` ferait partir le formulaire avec `Origin: null`
        self.assertEqual([args[1] for n, args, _ in le_serveur(self.nue, 443) if n == "add_header" and args[0] == "Content-Security-Policy"], ["frame-ancestors 'none'"])  # la page de connexion a la sienne

    def test_un_essai_a_ses_ports_et_ses_sockets_et_pas_de_port_80(self):
        ecoutes = lambda conf: sorted({args[0] for s in conf.serveurs for n, args, _ in s if n == "listen"})  # noqa: E731
        self.assertEqual((ecoutes(self.essai), ecoutes(self.conf)), (["9443", "9444", "[::]:9443", "[::]:9444"], ["443", "80", "8443", "[::]:443", "[::]:80", "[::]:8443"]))
        self.assertEqual(une(lieux(le_serveur(self.essai, 9443))["/"], "proxy_pass"), ["http://unix:/run/atboard-essai/page.sock"])
        self.assertEqual(une(lieux(le_serveur(self.essai, 9443))["= /traitements.json"], "proxy_pass"), ["http://unix:/run/atboard-essai/traitements.sock"])
        self.assertEqual(une(lieux(le_serveur(self.essai, 9444))["^~ /__versions"], "return"), ["302", "https://dev.example.org:9443/"])

    def test_deux_installations_tiennent_dans_le_meme_nginx(self):
        def noms(conf):
            """Ce qu'une configuration définit pour tout nginx : ses variables, ses zones, ses amonts, son dossier de cache."""
            vus = {"$" + nom for nom in conf.maps} | {args[0] for nom, args, _ in conf.arbre if nom == "upstream"}
            vus |= {mot.split("=")[1].split(":")[0] for nom, args, _ in conf.arbre if nom in ("limit_req_zone", "proxy_cache_path") for mot in args if mot.startswith(("zone=", "keys_zone="))}
            return vus | {args[0] for nom, args, _ in conf.arbre if nom == "proxy_cache_path"} | {tuple(une(s, "server_name")) for s in conf.serveurs}

        self.assertEqual(noms(self.gardee) & noms(self.autre), set())
        self.assertEqual(len(noms(self.gardee)), len(noms(self.autre)))
        self.assertEqual({nom for nom in noms(self.autre) if isinstance(nom, str) and "second_projet" not in nom and "second-projet" not in nom}, set())
        self.assertNotIn("atboard_", re.sub(r"_atb_\w+", "", self.autre.texte).replace("X-Atboard", ""))  # rien n'est resté au nom d'une autre


# ── La page, et le code ────────────────────────────────────────────────────────────────────────


class LaPage(unittest.TestCase):
    def test_elle_tient_ses_reglages_de_l_installation(self):
        """Ce que la page sait de l'installation lui vient de la déclaration (socle/declaration.py), et d'elle seule : le
        fichier du dépôt porte les réglages des tests, le service le remplace par ceux de l'installation."""
        dit = declaration.pour_la_page()
        self.assertEqual(([*dit["relecteurs"]], dit["efforts"], [*dit["comptes"]], dit["compte_defaut"]), ([*reglages.RELECTEURS], [*reglages.EFFORTS], [*reglages.COMPTES], reglages.COMPTE_DEFAUT))
        self.assertEqual((dit["app"], dit["hote"], dit["projet"]), (reglages.APP_SERVIE, reglages.HOTE, reglages.PROJET))
        refaire = ('page/js/installation.js n\'est plus ce que disent les réglages des tests. Pour le refaire : ATBOARD_CONFIG=tests/config.toml python3 -c '
                   '"from atboard.socle import declaration; open(\'page/js/installation.js\',\'w\',encoding=\'utf-8\').write(declaration.module_js())"')  # fmt: skip
        self.assertEqual(lire("page/js/installation.js"), declaration.module_js(), refaire)

    def test_les_pages_de_secours_menent_aux_adresses_des_reglages(self):
        pages = rendre.pages()
        self.assertEqual(set(pages), {"hors-reseau.html", "page-indisponible.html", "apercu-eteint.html"})
        self.assertEqual([rendre.MARQUE.findall(texte) for texte in pages.values()], [[], [], []])
        self.assertIn(f'href="{reglages.APP_SERVIE}/__vue/main"', pages["page-indisponible.html"])
        self.assertIn(f'href="{reglages.ORIGIN}/"', pages["apercu-eteint.html"])
        self.assertEqual(re.findall(r'href="([^"]*)"', pages["hors-reseau.html"]), ["/"])  # pas un mot ni un lien de plus : elle se lit de partout
        self.assertNotIn("__vue/main", rendu("nue")["pages"]["page-indisponible.html"])  # sans app : rien à ouvrir
        essai = rendu("essai")["pages"]  # à l'essai, elles mènent à l'essai : aucune adresse n'est écrite dans un gabarit
        self.assertEqual((re.findall(r'href="(https[^"]*)"', essai["apercu-eteint.html"]), re.findall(r'href="(https[^"]*)"', essai["page-indisponible.html"])),
                         ([ESSAI["ATBOARD_PAGE_ORIGINE"] + "/"], [ESSAI["ATBOARD_APP_ORIGINE"] + "/__vue/main"]))  # fmt: skip
        self.assertEqual([g for g in glob.glob(f"{OUTIL}/installation/pages/*.html") if "http" in lire(os.path.relpath(g, OUTIL))], [])


class UneSeuleFois(unittest.TestCase):
    """Chemins, comptes et unités ne s'écrivent que dans socle/reglages.py : ailleurs, on lit le réglage."""

    INTERDITS = ("/var/lib/atboard", "/run/atboard", "/run/lock/atboard", "/etc/atboard", "/usr/local/lib/atboard", "/usr/local/libexec", "/usr/local/bin/atboard", "tmux.sock",
                 "atboard-heavy", "agents.slice", "www-data", "/sys/fs/cgroup", reglages.MAIN, reglages.DEPOT_GITHUB, reglages.CLAUDE, *reglages.PROFILS.values(), *reglages.CI_CONTROLES)  # fmt: skip

    def test_aucun_reglage_recopie(self):
        fautes = []
        for chemin in glob.glob(f"{OUTIL}/atboard/**/*.py", recursive=True) + glob.glob(f"{OUTIL}/installation/*.py") + glob.glob(f"{OUTIL}/bin/*"):
            if chemin.endswith("socle/reglages.py"):
                continue
            # Le code seul : une docstring ou un commentaire a le droit de nommer un fichier.
            code = re.sub(r'"""(?:.|\n)*?"""', "", lire(os.path.relpath(chemin, OUTIL)))
            code = "\n".join(re.sub(r"(^|\s)#.*$", "", ligne) for ligne in code.splitlines())
            fautes += [f"{os.path.relpath(chemin, OUTIL)} : {x}" for x in self.INTERDITS if x in code]
            fautes += [f"{os.path.relpath(chemin, OUTIL)} : {x}" for x in re.findall(r"atboard-[a-z@-]+\.(?:service|timer)", code)]  # une unité : `reglages.PREFIXE`
        self.assertEqual(fautes, [])


if __name__ == "__main__":
    unittest.main()
