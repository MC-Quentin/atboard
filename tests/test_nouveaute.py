"""Les versions de l'outil : la voir, s'y mettre, en publier une. GitHub est faux ; le dépôt que l'on clone et son installateur sont vrais,
dans un dossier temporaire. Rien n'est installé, rien n'est publié."""

import os
import re
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

from atboard.outil import installer as installateur
from atboard.outil import miseajour, nouveaute
from atboard.outil import version as version_projet
from atboard.socle import commun, depot, gestes, reglages
from atboard.versions import automatique, lancer, parametres, publication
from installation import installer, machine
from tests import lire
from tests.test_installation import ecrit, git

A, B, C = "a" * 40, "b" * 40, "c" * 40


class GitHub:
    """Ce que `gh api` rendrait d'un dépôt de l'outil, une fois passé par `--jq`."""

    def __init__(self, etiquettes, sujets=(), pousse=True, controles=(("completed", "success"),), notes=(), passages=("completed",)):
        self.etiquettes, self.sujets, self.pousse, self.controles, self.notes, self.demandes = etiquettes, list(sujets), pousse, controles, notes, []
        self.passages = passages

    def __call__(self, *args, **_):
        route = args[1].removeprefix("repos/exemple/atboard").partition("?")[0]
        self.demandes.append(route)
        if self.etiquettes is None:  # muet
            return None
        if route == "":
            return self.pousse
        if route == "/tags":
            return [{"nom": nom, "commit": commit} for nom, commit in self.etiquettes.items()]
        if route == "/releases":
            return None if self.notes is None else [{"nom": nom, "date": date, "notes": notes} for nom, date, notes in self.notes]
        if route.startswith("/compare/"):
            return {"nombre": len(self.sujets), "tete": C, "sujets": self.sujets}
        if route == "/actions/runs":
            return None if self.passages is None else [{"status": s} for s in self.passages]
        return [{"name": "Tests" if n == 0 else f"Autre {n}", "status": s, "conclusion": c} for n, (s, c) in enumerate(self.controles)]


class Avec(unittest.TestCase):
    ICI = {"depot": "exemple/atboard", "commit": A, "version": "0.1.0", "t": 5}

    def remplacer(self, objet, **valeurs):
        for nom, valeur in valeurs.items():
            p = mock.patch.object(objet, nom, valeur)
            p.start()
            self.addCleanup(p.stop)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.remplacer(reglages, STATE=f"{self.tmp}/etat", MAIN=self.tmp, OUTIL_INSTALLE=None, OUTIL_DEPOT="")
        self.remplacer(nouveaute, posee=lambda: self.ICI, _vu={"cle": None, "a": 0.0, "dit": None})
        self.remplacer(publication, _vu={"a": None, "dit": None}, _neuf={"commit": None, "a": 0.0})
        self.remplacer(commun, dire=lambda *_: None)

    def github(self, *args, **options):
        faux = GitHub(*args, **options)
        self.remplacer(depot, gh=faux)
        return faux


class Voir(Avec):
    def test_la_plus_haute_version_publiee_se_dit_et_ne_se_redemande_pas(self):
        gh = self.github({"v0.2.0": B, "v0.10.0": C, "v0.9.1": B, "essai": B, "v1.0.0-rc1": B}, ["Ancien (#1)", "Récent (#2)"])
        vu = nouveaute.constater()
        self.assertEqual((vu["etat"], vu["version"], vu["nombre"], vu["titres"], vu["plus_recente"], vu["commit"]), ("nouvelle", "0.1.0", 2, ["Récent", "Ancien"], "0.10.0", "aaaaaaaa"))
        self.assertEqual((nouveaute.constater(), nouveaute.constater(frais=True)), (vu, vu))
        self.assertEqual(gh.demandes, ["/tags", f"/compare/{A}...v0.10.0"])

    def test_une_branche_fusionnee_ne_se_propose_pas_tant_qu_aucune_version_ne_la_porte(self):
        self.github({"v0.1.0": A}, ["Fusionnée (#3)"])
        self.assertEqual(nouveaute.constater()["etat"], "a_jour")

    def test_a_jour_en_avance_ou_inconnue(self):
        self.github({"v0.1.0": B})  # installée depuis main, plus loin que la dernière publiée
        self.assertEqual(nouveaute.constater()["etat"], "a_jour")
        nouveaute.oublier()
        self.github({})
        self.assertEqual(nouveaute.constater()["etat"], "a_jour")
        nouveaute.oublier()
        self.github(None)
        self.assertEqual(nouveaute.constater()["etat"], "inconnu")
        for source in ({}, {"depot": "x; rm", "commit": A}, {"depot": "exemple/atboard", "commit": ""}):
            nouveaute.oublier()
            gh = self.github({"v9.0.0": B}, ["x"])
            self.remplacer(nouveaute, posee=lambda source=source: source)
            self.assertEqual((nouveaute.constater()["etat"], gh.demandes), ("inconnu", []))

    def test_toutes_les_versions_et_ce_que_dit_leur_publication(self):
        self.remplacer(nouveaute, posee=lambda: {**self.ICI, "commit": "d" * 40, "version": "0.2.0+3"})
        self.github({"v0.1.0": A, "v0.2.0": B, "v0.10.0": C, "essai": C}, notes=[("v0.10.0", 9, "- Un (#12)\r\n- Deux, voir (#3) aussi\n"), ("v0.2.0", 7, "Des mots à la main."), ("v9.9.9", 8, "- sans étiquette")])
        un = "- Un ([#12](https://github.com/exemple/atboard/pull/12))\n- Deux, voir (#3) aussi"
        self.assertEqual(nouveaute.versions(), [{"version": "0.10.0", "commit": C, "date": 9, "notes": un, "nombre": 2, "etat": "nouvelle"}, {"version": "0.2.0", "commit": B, "date": 7, "notes": "Des mots à la main.", "nombre": 0, "etat": "en_service"},
                                                {"version": "0.1.0", "commit": A, "date": None, "notes": "", "nombre": 0, "etat": ""}])  # fmt: skip

    def test_le_commit_dit_la_version_en_service_avant_le_numero_note(self):
        self.remplacer(nouveaute, posee=lambda: {**self.ICI, "commit": B, "version": "0.1.0+2"})  # installée depuis un clone, étiquetée ensuite
        self.github({"v0.1.0": A, "v0.2.0": B})
        self.assertEqual([x["etat"] for x in nouveaute.versions()], ["en_service", ""])

    def test_les_versions_que_ce_commit_n_a_pas_encore(self):
        trouvees = {"0.10.0": C, "0.2.0": B, "0.1.0": A}
        gh = self.github({}, ["Un"])
        self.assertEqual([nouveaute.franchies("exemple/atboard", trouvees, x) for x in (C, B, A)], [[], ["0.10.0"], ["0.10.0", "0.2.0"]])
        self.assertEqual(gh.demandes, [])  # une étiquette le dit déjà
        self.assertEqual(nouveaute.franchies("exemple/atboard", trouvees, "d" * 40), ["0.10.0", "0.2.0", "0.1.0"])
        self.github({})  # il contient déjà la plus récente
        self.assertEqual(nouveaute.franchies("exemple/atboard", trouvees, "d" * 40), [])
        self.github(None)
        self.assertIsNone(nouveaute.franchies("exemple/atboard", trouvees, "d" * 40))

    def test_sans_reponse_de_github_la_liste_est_inconnue_pas_vide(self):
        for options, attendu in (({"etiquettes": None}, None), ({"etiquettes": {"v0.1.0": A}, "notes": None}, None), ({"etiquettes": {}}, [])):
            self.github(**options)
            self.assertEqual(nouveaute.versions(), attendu)

    def test_les_services_et_ce_qui_echoue_derriere_un_minuteur(self):
        def dit(unite):
            etat, resultat = ("inactive", "exit-code") if unite.endswith("jetons.service") else ("inactive", "success") if unite.endswith(".service") and "-versions" not in unite and "-traitements" not in unite else ("active", "success")
            return f"Id={unite}\nLoadState={'not-found' if 'menage' in unite else 'loaded'}\nActiveState={etat}\nResult={resultat}\nActiveEnterTimestamp=@1797000000\n"

        with mock.patch.object(nouveaute.subprocess, "run", lambda cmd, **_: mock.Mock(stdout="\n".join(map(dit, cmd[4:])))):
            vus = {x["nom"]: (x["etat"], x["depuis"]) for x in nouveaute.services()}
        self.assertEqual([vus[n] for n in ("Page", "Suivi des PR", "Relevé des jetons", "Ménage", "Sessions de l'app Claude · Principal")], [("ok", 1797000000), ("ok", 1797000000), ("echec", None), ("absent", None), ("arrete", None)])


class Change(Avec):
    def test_les_etiquettes_se_demandent_sous_condition(self):
        demandes, rendu = [], {}

        def gh(cmd, **_):
            demandes.append(cmd[4:])
            if isinstance(rendu["dit"], Exception):
                raise rendu["dit"]
            return mock.Mock(returncode=rendu["code"], stdout=rendu["dit"])

        self.remplacer(nouveaute, _marque={"ou": "", "etag": ""})
        self.remplacer(nouveaute.subprocess, run=gh)
        tete = "HTTP/2.0 200 OK\r\nAccess-Control-Expose-Headers: ETag, Link\r\nEtag: {}\r\n\r\n[]"
        si = lambda etag: ["-H", f"If-None-Match: {etag}"]  # noqa: E731
        for code, dit, attendu, condition in ((1, "", False, []), (0, tete.format('W/"un"'), True, []), (1, 'HTTP/2.0 304 Not Modified\r\nEtag: "un"\r\n', False, si('W/"un"')),
                                              (0, subprocess.TimeoutExpired("gh", 40), False, si('W/"un"')), (0, tete.format('W/"deux"'), True, si('W/"un"')), (1, "", False, si('W/"deux"'))):  # fmt: skip
            nouveaute._vu["cle"] = "gardée"
            rendu.update(code=code, dit=dit)
            self.assertEqual((nouveaute.a_change(), demandes[-1]), (attendu, condition), dit)
            self.assertEqual(nouveaute._vu["cle"], None if attendu else "gardée")  # ce qu'on avait retenu ne vaut plus
        self.remplacer(nouveaute, chez=lambda: "")
        self.assertEqual((nouveaute.a_change(), len(demandes)), (False, 6))


class Numero(unittest.TestCase):
    def test_git_dit_le_numero_et_ce_qui_s_y_est_ajoute(self):
        self.assertEqual([depot.numero(x) for x in ("v0.2.0\n", "v0.2.0-3-gabc1234", "v0.2.0-rc1", "", None)], ["0.2.0", "0.2.0+3", "", "", ""])

    def test_l_installateur_note_d_ou_vient_le_code_et_son_numero(self):
        """Un vrai dépôt, le vrai git, la vraie `Machine` : une réponse de git jetée en route laisserait la page sans rien savoir."""
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "OUTIL", os.path.realpath(tmp)):
            m = machine.Machine(a_blanc=True)
            self.assertEqual(installer.source(m), {})  # ni clone, ni version installée
            git("init", "-q", "-b", "main", tmp)
            git("remote", "add", "origin", "git@github.com:exemple/atboard.git", cwd=tmp)
            git("commit", "-q", "--allow-empty", "-m", "un", cwd=tmp)
            git("tag", "v0.2.0", cwd=tmp)
            commit = git("rev-parse", "HEAD", cwd=tmp)
            self.assertEqual(installer.source(m), {"depot": "exemple/atboard", "commit": commit, "version": "0.2.0", "modifie": False})
            git("commit", "-q", "--allow-empty", "-m", "deux", cwd=tmp)
            self.assertEqual(installer.numero(installer.source(m)), "0.2.0+1")
        self.assertEqual(installer.numero({}), reglages.VERSION)


class MettreAJour(Avec):
    """Un vrai dépôt étiqueté, un vrai clone, et un install.sh qui note comment on l'appelle."""

    def setUp(self):
        super().setUp()
        self.depot, self.journal, self.config = f"{self.tmp}/depot", f"{self.tmp}/journal", f"{self.tmp}/projet.toml"
        ecrit(self.config, "")
        self.remplacer(reglages, CONFIG=self.config, INSTALLE=True, ESSAI=False, VERROU_MISE_A_JOUR=f"{self.tmp}/machine.lock")
        git("init", "-q", "-b", "main", self.depot)
        self.un = self.version("0.1.0", "exit 0")
        self.deux = self.version("0.2.0", f'echo "$* $(git describe --tags) ${{ATBOARD_PAGE_ORIGINE-propre}}" >>{self.journal}; ls -d "$PWD" >>{self.journal}')
        self.github({"v0.1.0": self.un, "v0.2.0": self.deux}, ["Neuf (#2)"])
        self.vrai = subprocess.run
        self.remplacer(miseajour.subprocess, run=self.lancer)
        self.remplacer(miseajour.commun, lire=lambda *_: f"0::/system.slice/{miseajour.UNITE}-1.service\n")

    def version(self, numero, script):
        ecrit(f"{self.depot}/install.sh", script + "\n")
        git("add", ".", cwd=self.depot)
        git("commit", "-q", "-m", numero, cwd=self.depot)
        git("tag", f"v{numero}", cwd=self.depot)
        return git("rev-parse", "HEAD", cwd=self.depot)

    def lancer(self, cmd, **options):
        if cmd[:3] == ["gh", "repo", "clone"]:
            self.assertEqual(cmd[3], "exemple/atboard")
            cmd = ["git", "clone", *cmd[6:], f"file://{self.depot}", cmd[4]]
        return self.vrai(cmd, **options)

    def commande(self, version):
        try:
            return miseajour.cmd_mettre_a_jour([version])
        except SystemExit as exc:
            return exc.code

    def test_la_version_choisie_s_installe_avec_les_reglages_d_ici(self):
        with mock.patch.dict(os.environ, {"ATBOARD_PAGE_ORIGINE": "https://ailleurs"}):
            self.assertEqual(self.commande("0.2.0"), 0)
        appel, dossier = lire(self.journal).splitlines()
        self.assertEqual((appel, os.path.exists(dossier)), (f"--config {self.config} v0.2.0 propre", False))  # le clone ne reste pas
        self.assertEqual((miseajour.GESTE.dernier()["etat"], miseajour.GESTE.dernier()["version"]), ("ok", "0.2.0"))

    def test_deux_installations_d_une_machine_passent_l_une_apres_l_autre(self):
        with commun.verrou(self.tmp, "machine.lock"):  # une autre s'installe
            fil = threading.Thread(target=self.commande, args=("0.2.0",))
            fil.start()
            fil.join(0.3)
            self.assertEqual((fil.is_alive(), miseajour.GESTE.en_cours(), os.path.exists(self.journal)), (True, True, False))
        fil.join(30)
        self.assertEqual((miseajour.GESTE.dernier()["etat"], os.path.exists(self.journal)), ("ok", True))

    def test_ce_qui_rate_dit_pourquoi_et_n_installe_rien(self):
        self.version("0.3.0", "echo '✗ claude manque'; echo '✗ 2 choses manquent (les « ✗ » plus haut) ; rien n’est changé.'; exit 1")
        for version, etiquettes, raison in (("0.9.0", {"v0.2.0": self.deux}, "n'est pas publiée"), ("0.2.0", None, "GitHub ne dit pas"), ("0.2.0", {"v0.2.0": self.un}, "vient de changer de commit"),
                                            ("0.4.0", {"v0.4.0": A}, "ne se télécharge pas"), ("0.3.0", {"v0.3.0": git("rev-parse", "HEAD", cwd=self.depot)}, "claude manque")):  # fmt: skip
            self.github(etiquettes)
            self.assertEqual(self.commande(version), 1, raison)
            self.assertIn(raison, miseajour.GESTE.dernier()["raison"])
        self.assertFalse(os.path.exists(self.journal))

    def test_l_installateur_du_projet_recoit_la_version_a_poser(self):
        """Un vrai installateur, dans un vrai dépôt de projet : il pose le clone qu'on lui donne, ou il ne l'a pas lu et cela se dit."""
        projet, pose = f"{self.tmp}/projet", f"{self.tmp}/installees"
        lit = f'mkdir -p {pose}/courant; echo "$ATBOARD_CONFIG $PWD" >>{self.journal}; '
        commit = '$(git -C "$ATBOARD_SOURCE" rev-parse HEAD)'
        ecrit(f"{projet}/outil/install.sh", lit + f'echo "{{\\"commit\\": \\"{commit}\\"}}" >{pose}/courant/source.json\n')
        git("init", "-q", "-b", "main", projet)
        git("add", ".", cwd=projet)
        git("commit", "-q", "-m", "départ", cwd=projet)
        self.remplacer(reglages, MAIN=projet, INSTALLATION=pose, OUTIL_INSTALLE=re.compile("outil/"), OUTIL_INSTALLER="outil/install.sh")
        self.remplacer(installateur, suivre_main=lambda _pr: None)
        self.assertEqual(self.commande("0.2.0"), 1)  # rien ne dit que ce que main contient est déjà posé
        self.assertIn("« Installer » d'abord", miseajour.GESTE.dernier()["raison"])
        self.assertFalse(os.path.exists(self.journal))
        version_projet.noter_posee()
        self.assertEqual(self.commande("0.2.0"), 0, miseajour.GESTE.dernier())
        self.assertEqual(lire(self.journal).splitlines(), [f"{self.config} {projet}"])
        self.assertEqual((commun.lire_json(f"{pose}/courant/source.json"), version_projet.a_jour()), ({"commit": self.deux}, True))
        ecrit(f"{pose}/courant/source.json", "{}")
        ecrit(f"{projet}/outil/install.sh", "exit 0\n")  # il pose sa version à lui
        git("commit", "-q", "-a", "-m", "fixe", cwd=projet)
        version_projet.noter_posee()
        self.assertEqual(self.commande("0.2.0"), 1)
        self.assertIn("ATBOARD_SOURCE", miseajour.GESTE.dernier()["raison"])

    def test_personne_d_autre_que_la_page_ne_la_lance(self):
        self.remplacer(miseajour.commun, lire=lambda *_: "0::/agents.slice/session.scope\n")
        self.assertEqual((self.commande("0.2.0"), miseajour.GESTE.dernier()), (2, None))

    def test_la_page_ne_lance_que_la_derniere_et_une_seule_fois(self):
        lances = []
        self.remplacer(lancer, in_unit=lambda *a, **k: lances.append((a[1:], k)))
        self.assertIn("plus la dernière", parametres.mettre_a_jour({"version": "0.1.0"}))
        self.assertIn("plus la dernière", parametres.mettre_a_jour({}))
        self.assertIsNone(parametres.mettre_a_jour({"version": "0.2.0"}))
        self.assertEqual(lances, [(("mettre-a-jour", "0.2.0"), {"tranche": "system.slice"})])
        self.assertIn("déjà en cours", parametres.mettre_a_jour({"version": "0.2.0"}))
        for change, dit in (({"ESSAI": True}, "à l'essai"), ({"INSTALLE": False}, "à l'essai"), ({"OUTIL_INSTALLE": nouveaute.ETIQUETTE}, "dépôt du projet")):
            with mock.patch.multiple(reglages, **change):
                self.assertIn(dit, parametres.mettre_a_jour({"version": "0.2.0"}))

    def test_pendant_ce_temps_github_n_est_pas_redemande(self):
        gh = self.github({"v0.2.0": self.deux}, ["Neuf (#2)"])
        miseajour.GESTE.noter("en_cours", "0.2.0")
        self.remplacer(nouveaute, services=lambda: [])
        vu = parametres.outil()
        self.assertEqual((vu["geste"]["etat"], vu["versions"], vu["installee"], gh.demandes), ("en_cours", None, True, []))

    def test_une_version_publiee_a_l_instant_s_installe_sans_attendre(self):
        """La liste vient d'être lue, ce que l'outil avait retenu date peut-être d'une heure ; et un refus ne garde pas la réponse qui l'a causé."""
        self.remplacer(lancer, in_unit=lambda *a, **k: None)
        self.github({"v0.1.0": A})
        self.assertEqual(nouveaute.constater()["etat"], "a_jour")
        self.assertIn("plus la dernière", parametres.mettre_a_jour({"version": "0.2.0"}))
        self.github({"v0.1.0": A, "v0.2.0": B}, ["Neuf (#2)"])
        self.assertIsNone(parametres.mettre_a_jour({"version": "0.2.0"}))


class Gestes(Avec):
    def test_un_seul_a_la_fois_et_un_mort_se_dit(self):
        geste = gestes.Geste("essai", "sur")
        self.assertEqual((geste.dernier(), geste.en_cours()), (None, False))
        with geste.tenir():
            commun.ecrire_json(f"{reglages.STATE}/essai.json", {"etat": "en_cours", "sur": "x", "t": 5})
            self.assertTrue(geste.en_cours())
            with self.assertRaises(gestes.Occupe), geste.tenir():
                pass
        self.assertEqual((geste.dernier()["etat"], geste.en_cours()), ("echec", False))

    def test_la_raison_d_un_installateur_est_celle_qui_dit_quelque_chose(self):
        self.assertEqual(installateur.raison_de("✗ gh manque\n✗ 2 choses manquent (les « ✗ » plus haut) ; rien n'est changé.\n"), "gh manque")
        self.assertEqual(installateur.raison_de("un\n✗ nginx refuse ; rien n'est changé.\n"), "nginx refuse ; rien n'est changé")


class Publier(Avec):
    """Une version du projet, quel qu'il soit : son dépôt, pas celui de l'outil."""

    SUJETS = ("Un (#1)", "Deux `x` (#2)")

    def setUp(self):
        super().setUp()
        self.lances, self.rendu = [], mock.Mock(returncode=0, stdout="", stderr="")
        self.remplacer(publication.subprocess, run=lambda cmd, **k: self.lances.append((cmd, k.get("input"))) or self.rendu)
        self.remplacer(reglages, CONTROLE=(), DEPOT_GITHUB="exemple/atboard", PROJET="Mon projet", CI_REQUISE="Tests", CI_CONTROLES=("Tests",))
        self.remplacer(nouveaute, chez=lambda: "exemple/autre")

    def test_ce_qui_attend_et_les_trois_numeros(self):
        self.github({"v0.1.0": A, "v0.4.2": B}, self.SUJETS)
        self.assertEqual(publication.constater(), {"derniere": "0.4.2", "nombre": 2, "branches": 2, "titres": ["Deux `x`", "Un"], "commit": C, "tests": "verts",
                                                   "choix": {"corrective": "0.4.3", "classique": "0.5.0", "principale": "1.0.0"}})  # fmt: skip

    def test_la_page_le_montre_sans_redemander_a_chaque_fois(self):
        gh, heure = self.github({"v0.1.0": A}, self.SUJETS, controles=[("in_progress", None)]), [1000.0]
        self.remplacer(publication.time, monotonic=lambda: heure[0])
        self.assertEqual((publication.constater()["tests"], publication.constater()["nombre"], len(gh.demandes)), ("en_cours", 2, 4))
        heure[0] += publication.TESTS + 1  # les tests de main tournent : on y revient vite
        gh.controles = [("completed", "success")]
        self.assertEqual((publication.constater()["tests"], len(gh.demandes)), ("verts", 9))
        heure[0] += publication.TESTS + 1
        publication.constater()
        self.assertEqual(len(gh.demandes), 9)
        gh.sujets.append("Trois (#3)")
        publication.oublier()  # une fusion, faite de cette page
        self.assertEqual(publication.constater()["nombre"], 3)

    def test_un_passage_evite_est_vert_un_passage_pas_commence_est_en_cours(self):
        reussi, saute = ("completed", "success"), ("completed", "skipped")
        for controles, passages, dit in (([reussi, saute, saute], ["completed"], "verts"),  # la CI n'a pas rejoué ce qu'elle venait de vérifier
                                         ([], ["queued"], "en_cours"), ([reussi, reussi], ["completed", "in_progress"], "en_cours"),  # rien n'est né, ou entre deux travaux
                                         ([reussi, ("completed", "cancelled")], ["completed"], "echec"), ([reussi], None, "verts")):  # fmt: skip
            self.github({}, controles=controles, passages=passages)
            self.assertEqual(publication._tests("exemple/atboard", C), dit, (controles, passages))

    def test_le_controle_attendu_a_un_moment_pour_naitre(self):
        heure = [1000.0]
        self.remplacer(publication.time, monotonic=lambda: heure[0])
        self.github({}, controles=[], passages=[])
        dit = lambda commit=C: publication._tests("exemple/atboard", commit)  # noqa: E731
        self.assertEqual(dit(), "en_cours")
        heure[0] += publication.NAITRE - 1
        self.assertEqual(dit(), "en_cours")
        heure[0] += 1
        self.assertEqual((dit(), dit(B)), ("verts", "en_cours"))  # une CI qui ne passe pas sur main ne retient rien pour toujours ; un autre commit repart de zéro
        with mock.patch.object(reglages, "CI_REQUISE", ""), mock.patch.object(reglages, "CI_CONTROLES", ()):
            self.assertEqual(dit(A), "verts")  # un projet sans CI n'attend rien

    def test_sans_version_ni_droit_de_pousser_la_page_n_en_dit_rien(self):
        self.github({}, self.SUJETS)  # un projet qui ne publie pas de versions
        self.assertIsNone(publication.constater())
        with mock.patch.object(reglages, "DEPOT_GITHUB", ""), mock.patch.object(depot, "brut", lambda *_, **__: "/srv/ailleurs"):  # ni de dépôt sur GitHub
            publication.oublier()
            self.assertIsNone(publication.constater())
        for options in ({"pousse": False}, {"pousse": None}):
            publication.oublier()
            gh = self.github({"v0.1.0": A}, self.SUJETS, **options)
            self.assertEqual((publication.constater(), gh.demandes), (None, [""]))
        publication.oublier()
        self.github(None)
        self.assertIsNone(publication.constater())

    def test_publier_pose_l_etiquette_sur_le_commit_montre(self):
        self.github({"v0.1.0": A}, self.SUJETS)
        self.assertEqual(publication.publier({"niveau": "classique", "version": "0.2.0", "commit": C}), ("0.2.0", None))
        self.assertEqual(self.lances, [(["gh", "release", "create", "v0.2.0", "--repo=exemple/atboard", f"--target={C}", "--title=Mon projet 0.2.0", "--notes-file=-"], "- Deux `x` (#2)\n- Un (#1)\n")])
        self.assertIsNone(nouveaute._vu["cle"])  # sa propre page la propose tout de suite

    def test_la_version_de_l_outil_publiee_d_ici_s_y_installe_sans_attendre(self):
        self.github({"v0.1.0": A}, self.SUJETS)
        bonne = {"niveau": "classique", "version": "0.2.0", "commit": C}
        with mock.patch.object(automatique, "reveiller") as reveiller:
            publication.publier(bonne)  # celle d'un autre projet
            self.remplacer(nouveaute, chez=lambda: "Exemple/Atboard")
            publication.publier({**bonne, "commit": B})  # refusée
            reveiller.assert_not_called()
            publication.publier(bonne)
            reveiller.assert_called_once_with()

    def test_ce_qui_se_refuse_ne_publie_rien(self):
        bonne = {"niveau": "classique", "version": "0.2.0", "commit": C}
        for data, options, dit in (({**bonne, "niveau": "x"}, {}, "corrective, classique ou principale"), ({**bonne, "version": "0.3.0"}, {}, "a changé"), ({**bonne, "commit": B}, {}, "a changé"), (bonne, {"pousse": False}, "pas le droit"),
                                   (bonne, {"controles": [("completed", "success"), ("completed", "failure")]}, "échouent"), (bonne, {"controles": [("in_progress", None)]}, "tournent encore")):  # fmt: skip
            self.github({"v0.1.0": A}, self.SUJETS, **options)
            numero, err = publication.publier(data)
            self.assertIsNone(numero)
            self.assertIn(dit, err)
        self.github({"v0.1.0": A})
        self.assertIn("rien n'a été fusionné", publication.publier(bonne)[1])
        self.assertEqual(self.lances, [])

    def test_le_controle_du_projet_lit_les_notes_et_un_refus_de_github_se_dit(self):
        self.github({"v0.1.0": A}, self.SUJETS)
        bonne = {"niveau": "corrective", "version": "0.1.1", "commit": C}
        with mock.patch.object(reglages, "CONTROLE", ("/bin/false",)), mock.patch.object(publication.passe.subprocess, "run", lambda cmd, **k: mock.Mock(returncode=1)):
            self.assertIn("contrôle du projet refuse", publication.publier(bonne)[1])
        self.rendu = mock.Mock(returncode=1, stdout="", stderr="HTTP 422: already_exists\n")
        self.assertEqual(publication.publier(bonne), (None, "HTTP 422: already_exists"))


if __name__ == "__main__":
    unittest.main()
