"""La liste de contrôles d'une PR et d'une livraison : chacun avec son vrai état, jamais une coche pour ce que l'agent dit seul
(pr/controles.py, contexte/constats.py, livraison/controles.py). Rien de la machine n'est lu, aucune commande n'est lancée.

    python3 -m unittest tests.test_controles
"""

import os
import tempfile
import unittest
from unittest import mock

from atboard.contexte import archives, constats, fiche
from atboard.livraison import annonces, etats
from atboard.livraison import controles as de_livraison
from atboard.pr import a_la_main, controles, github, regles, rendu, validation
from atboard.socle import ajustes, cache, commun, reglages
from atboard.versions import cartes
from tests.aides import TETE, check, pr

AVANT = "b" * 40
NOTE = "2026-01-05T08:00:00Z"


class Etats(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.validee, self.ouverts, self.relectures = {}, {}, f"{tmp.name}/relectures"
        valeur = ajustes.valeur
        for objet, nom, vaut in ((reglages, "RELECTURE", self.relectures), (reglages, "CONTEXTES", f"{tmp.name}/contextes"), (reglages, "STATE", tmp.name), (validation, "de", lambda _: self.validee), (rendu, "ouverts", lambda: self.ouverts),
                                 (regles, "a_un_apercu", lambda: True), (ajustes, "valeur", lambda cle: True if cle == "pr.validation" else valeur(cle))):  # fmt: skip
            patch = mock.patch.object(objet, nom, vaut)
            patch.start()
            self.addCleanup(patch.stop)

    def relire(self, *remarques, sha=TETE, corriges=()):
        """`remarques` : (id, gravité, statut)."""
        os.makedirs(self.relectures, exist_ok=True)
        commun.ecrire_json(f"{self.relectures}/7.json", {"sha": sha, "date": NOTE, "relecteur": "codex", "remarques": [{"id": i, "gravite": g, "statut": s, "texte": "SECRET", "titre": "SECRET"} for i, g, s in remarques]})
        commun.ecrire_json(f"{self.relectures}/7.corriges.json", {i: {"date": "2026-01-05T09:00:00Z"} for i in corriges})

    def etats(self, liste=None, **change):
        return {c["cle"]: c["etat"] for c in (controles.de(pr(**change)) if liste is None else liste)}


class DUnePr(Etats):
    def test_une_ci_verte_ne_dit_rien_du_reste(self):
        liste = controles.de(pr())
        self.assertEqual(self.etats(liste), {"ci": "reussi", "relecture": "non_fait", "essai": "non_fait"})
        self.assertEqual((controles.reserves(liste), controles.en_mots(liste, ("essai",))), (["pas relue", "pas essayée"], "réserve : pas relue"))
        self.assertEqual(controles.de(None), [])

    def test_une_correction_declaree_n_est_pas_verifiee(self):
        """Le cas d'où vient cette liste : tout paraissait vert, personne n'avait relu les corrections ni rien essayé."""
        self.relire(("R1", "bloquant", "nouveau"), ("R2", "mineur", "nouveau"), sha=AVANT, corriges=("R1", "R2"))
        liste = controles.de(pr())
        self.assertEqual(self.etats(liste), {"ci": "reussi", "relecture": "a_refaire", "corrections": "declare", "verification": "non_fait", "essai": "non_fait"})
        self.assertEqual(controles.reserves(liste), ["relue sur une version d'avant", "2 corrections seulement déclarées", "corrections pas relues", "pas essayée"])
        self.assertNotIn("SECRET", str(liste))

    def test_relues_elles_sont_verifiees_puis_a_refaire_quand_le_code_change(self):
        self.relire(("R1", "bloquant", "résolu"), ("R2", "important", "résolu"))
        self.assertEqual(self.etats(), {"ci": "reussi", "relecture": "reussi", "corrections": "reussi", "verification": "reussi", "essai": "non_fait"})
        self.relire(("R1", "bloquant", "résolu"), sha=AVANT)
        self.assertEqual({k: v for k, v in self.etats().items() if v == "a_refaire"}, {"relecture": "a_refaire", "verification": "a_refaire"})
        self.relire(("R1", "bloquant", "toujours ouvert"))
        self.assertEqual({k: v for k, v in self.etats().items() if k not in ("ci", "essai")}, {"relecture": "echoue", "corrections": "non_fait", "verification": "echoue"})

    def test_ceux_a_la_main_attendent_un_geste_du_proprietaire_pour_ce_commit(self):
        demandes = [{"cle": a_la_main.cle_de(nom), "nom": nom, "composants": ou} for nom, ou in (("Essai sur un vrai téléphone", ["Site"]), ("Temps de chargement", ["Site", "API"]))]
        essai, temps = (x["cle"] for x in demandes)
        self.assertEqual((a_la_main.retenir(TETE, []), os.path.exists(a_la_main._fichier())), (False, False))  # rien par défaut, et rien d'écrit
        self.assertEqual((a_la_main.retenir(TETE, demandes), a_la_main.retenir(TETE, demandes)), (True, False))
        siens = lambda liste: [(c["nom"], c["etat"], c["dit"], c.get("reserve")) for c in liste if c["cle"].startswith(a_la_main.CLE)]  # noqa: E731
        self.assertEqual(siens(controles.de(pr())), [("Essai sur un vrai téléphone", "non_fait", "à faire à la main (Site)", "2 contrôles à la main"), ("Temps de chargement", "non_fait", "à faire à la main (Site, API)", None)])
        a_la_main.cocher(7, TETE, essai, True)
        self.assertEqual([x[1:] for x in siens(controles.de(pr()))], [("reussi", "tu l'as fait sur cette version (Site)", None), ("non_fait", "à faire à la main (Site, API)", "1 contrôle à la main")])
        a_la_main.retenir(AVANT, demandes)
        self.assertEqual(siens(controles.de(pr(headRefOid=AVANT)))[0][1:3], ("non_fait", "fait sur une version d'avant, le code a changé depuis (Site)"))
        self.assertEqual([x[1] for x in siens(controles.de(pr(number=8)))], ["non_fait"] * 2)  # une autre PR n'en profite pas
        a_la_main.cocher(7, TETE, essai, False)
        self.assertEqual([x[1] for x in siens(controles.de(pr()))], ["non_fait"] * 2)
        for faux in ((7, TETE, "main-x", True), (7, "c" * 40, temps, True), (True, TETE, temps, True), (7, TETE, temps, 1), (7, [TETE], temps, True)):
            with self.assertRaises(ValueError):
                a_la_main.cocher(*faux)
        with mock.patch.object(a_la_main, "GARDES", 1):
            a_la_main.cocher(9, AVANT, temps, True)
        self.assertEqual((a_la_main.demandes(TETE), len(a_la_main.demandes(AVANT))), ([], 2))  # le fichier ne grandit pas sans fin
        commun.ecrire(a_la_main._fichier(), '{"versions": [1], "faits": 3}')
        self.assertEqual(siens(controles.de(pr())), [])

    def test_ce_qui_reste_a_corriger_se_compte(self):
        self.relire(("R1", "bloquant", "nouveau"), ("R2", "important", "nouveau"), ("R3", "mineur", "nouveau"), corriges=("R3",))
        (corrections,) = [c for c in controles.de(pr()) if c["cle"] == "corrections"]
        self.assertEqual((corrections["etat"], corrections["dit"]), ("non_fait", "2 remarques à corriger, dont 1 bloquante ; 1 de plus : l'agent les dit corrigées"))
        self.relire(("R1", "mineur", "nouveau"))
        self.assertEqual(self.etats()["relecture"], "reussi")  # un détail n'est pas un refus ; il reste à corriger

    def test_une_relecture_demandee_est_en_cours(self):
        os.makedirs(f"{self.relectures}/demandes")
        commun.ecrire_json(f"{self.relectures}/demandes/7.json", {"relecteur": "codex", "quand": NOTE})
        self.assertEqual(self.etats()["relecture"], "en_cours")
        self.relire(("R1", "important", "nouveau"), sha=AVANT, corriges=("R1",))
        self.assertEqual([self.etats()[k] for k in ("relecture", "corrections", "verification")], ["en_cours", "declare", "en_cours"])

    def test_la_ci(self):
        self.assertEqual(self.etats(statusCheckRollup=[check(reglages.CI_REQUISE, "FAILURE")])["ci"], "echoue")
        self.assertEqual(self.etats(statusCheckRollup=[check(reglages.CI_REQUISE, "", "IN_PROGRESS")])["ci"], "en_cours")
        self.assertEqual(self.etats(statusCheckRollup=[check(reglages.CI_REQUISE, "SKIPPED")])["ci"], "non_fait")  # sautée, elle n'a rien vérifié
        self.assertEqual(self.etats(statusCheckRollup=[], isDraft=True)["ci"], "non_fait")
        with mock.patch.object(regles, "attendus", lambda: []), mock.patch.object(reglages, "CI_REQUISE", ""), mock.patch.object(reglages, "CI_CONTROLES", []):
            (ci, *_) = controles.de(pr(statusCheckRollup=[]))
        self.assertEqual((ci["etat"], "reserve" in ci), ("non_fait", False))  # un projet sans CI le sait
        close = {k: v for k, v in pr(state="MERGED").items() if k != "statusCheckRollup"}
        self.assertNotIn("ci", self.etats(controles.de(close)))  # GitHub ne l'a pas redite : ni verte, ni ratée

    def test_l_essai_du_proprietaire_vaut_pour_une_version(self):
        self.validee = {"sha": TETE, "vu": True}
        self.assertEqual(self.etats()["essai"], "reussi")
        self.validee = {"sha": TETE, "vu": False}
        self.assertIn("sans ouvrir l'aperçu", controles.de(pr())[-1]["dit"])
        self.validee = {"sha": AVANT, "tetes": [TETE], "vu": True}  # main reprise : rien de neuf
        self.assertEqual(self.etats()["essai"], "reussi")
        self.validee = {"sha": AVANT, "vu": True}
        self.assertEqual(self.etats()["essai"], "a_refaire")
        self.validee, self.ouverts = {}, {TETE: 1}
        self.assertEqual(controles.de(pr())[-1]["reserve"], "essai non confirmé")

    def test_la_fiche_y_ajoute_ses_tests_en_nombres_jamais_en_mots(self):
        fiche.prouver("tri", "make SECRET", 0, TETE, False, "principal")
        dit = lambda: {c["cle"]: c["etat"] for c in constats.controles(pr(), "tri")[3:]}  # noqa: E731
        self.assertEqual(dit(), {"tests": "reussi"})
        fiche.prouver("tri", "make autre", 1, AVANT, False, "principal")
        self.assertEqual(dit(), {"tests": "a_refaire"})
        fiche.prouver("tri", "make autre", 1, TETE, False, "principal")
        fiche.ajouter("tri", "verifie", "SECRET à la main", "principal")
        fiche.ajouter("tri", "reste", "SECRET sur tablette", "principal")
        self.assertEqual(dit(), {"tests": "echoue", "dits": "declare", "reste": "non_fait"})
        self.assertNotIn("SECRET", str(constats.controles(pr(), "tri")))
        self.assertEqual(constats.controles(None, "tri"), [])


class DUneLivraison(Etats):
    def op(self, etat=etats.ACCORD, **plus):
        return {"id": "x", "commit": TETE, "part": [{"numero": 7, "titre": "T"}], "composants": {"site": {"etat": etat, "t": 1}}, "controles": [], "accord": None, "suite": {"module": True}, "faits": [], **plus}

    def dire(self, op, *prs, **plus):
        with mock.patch.object(archives, "controles", lambda _: None), mock.patch.object(github, "gh_prs", lambda *_: None):
            return de_livraison.de(op, prs or [pr(state="MERGED")], **plus)

    def test_ses_controles_ceux_de_ses_pr_puis_l_accord(self):
        note = {"nom": "santé", "ok": True, "detail": "", "composants": ["site"]}
        liste = self.dire(self.op(controles=[note, {**note, "nom": "taille", "ok": False, "detail": "+12 %"}]))
        self.assertEqual([(c["nom"], c["etat"]) for c in liste],
                         [("santé", "reussi"), ("taille", "echoue"), ("CI", "reussi"), ("Relecture", "non_fait"), ("Ton essai", "non_fait"), ("Ton accord", "non_fait")])  # fmt: skip
        self.assertEqual(controles.reserves(liste), ["« taille » en échec", "pas relue", "pas essayée"])
        self.assertEqual(self.dire(self.op(controles=[note], suite={"tache": "maj"}))[0]["etat"], "declare")  # un agent juge sa propre livraison
        parti = self.op(etats.REUSSIE, controles=[note])
        parti["composants"]["site"]["livre"] = AVANT
        self.assertEqual(self.dire(parti)[0]["etat"], "a_refaire")

    def test_plusieurs_pr_une_ligne_par_controle_et_lesquelles_manquent(self):
        self.validee = {"sha": TETE, "vu": True}
        op = self.op(part=[{"numero": n, "titre": "T"} for n in (7, 8)] + [{"numero": None, "titre": "sans PR"}])
        liste = {c["cle"]: c for c in self.dire(op, pr(state="MERGED"), pr(number=8, state="MERGED", headRefOid=AVANT))}
        self.assertEqual((liste["essai"]["etat"], liste["essai"]["dit"], liste["essai"]["reserve"]), ("a_refaire", "à refaire : #8 ; réussi : 1 PR", "1 PR sur 2 sans essai de ta part"))
        self.assertEqual((liste["ci"]["etat"], liste["sans_pr"]["etat"], liste["notes"]["etat"]), ("reussi", "non_fait", "non_fait"))

    def test_les_controles_a_la_main_de_ses_pr_se_comptent_une_fois(self):
        for tete, noms in ((TETE, ("Essai", "Mesure")), (AVANT, ("Essai",))):
            a_la_main.retenir(tete, [{"cle": a_la_main.cle_de(x), "nom": x, "composants": ["Site"]} for x in noms])
        a_la_main.cocher(8, AVANT, a_la_main.cle_de("Essai"), True)
        deux = [pr(state="MERGED"), pr(number=8, state="MERGED", headRefOid=AVANT)]
        liste = self.dire(self.op(part=[{"numero": n, "titre": "T"} for n in (7, 8)]), *deux)
        self.assertEqual([(c["nom"], c["dit"], c.get("reserve")) for c in liste if c["cle"].startswith(a_la_main.CLE)], [("Essai", "pas fait : #7 ; réussi : 1 PR", "2 contrôles à la main"), ("Mesure", "pas fait : #7", None)])
        self.assertEqual([c["nom"] for c in self.dire(self.op()) if c["cle"].startswith(a_la_main.CLE)], ["Essai", "Mesure"])

    def test_qui_a_donne_l_accord_et_qui_dit_que_ca_tourne(self):
        finie = lambda **plus: {c["cle"]: c["etat"] for c in self.dire(self.op(etats.REUSSIE, **plus))}  # noqa: E731
        page, dit = {"par": "propriétaire", "temoin": "page"}, {"par": "propriétaire", "temoin": "declare"}
        self.assertEqual([finie(accord=page)[k] for k in ("accord", "production")], ["reussi", "reussi"])
        self.assertEqual([finie(accord=dit, suite={"tache": "maj"})[k] for k in ("accord", "production")], ["declare", "declare"])
        constatee = [{"etat": "reussie", "temoin": "production"}]
        self.assertEqual(finie(suite={"tache": "maj"}, faits=constatee)["production"], "reussi")
        self.assertEqual(self.dire(self.op(etats.ECHOUEE))[-1]["etat"], "echoue")
        self.assertEqual(self.dire(self.op(), depassee="la branche principale a avancé")[0]["etat"], "a_refaire")

    def test_ce_que_la_fiche_a_garde_passe_avant_ce_qui_se_relit(self):
        gardes = [controles.controle("ci", "echoue", "Tests", "CI en échec")]
        with mock.patch.object(archives, "lister", lambda: [{"nom": "tri", "pr": 7}]), mock.patch.object(archives, "_fin", lambda _: {"controles": gardes, "tete": TETE}):
            self.assertEqual(de_livraison.de(self.op(), [pr(state="MERGED")])[1], gardes[0])
            self.assertIsNone(archives.controles(pr(headRefOid=AVANT)))  # la PR a changé après la fin de la tâche

    def test_la_ci_d_une_pr_fusionnee_se_redemande_une_fois_pour_toutes(self):
        close = {k: v for k, v in pr(state="MERGED").items() if k != "statusCheckRollup"}
        with mock.patch.object(cache, "cached", lambda *_: [{"number": 7, "headRefOid": TETE, "statusCheckRollup": pr()["statusCheckRollup"]}]):
            self.assertEqual(self.etats(controles.de(github.avec_leur_ci([close])[0]))["ci"], "reussi")
            self.assertNotIn("ci", self.etats(controles.de(github.avec_leur_ci([{**close, "headRefOid": AVANT}])[0])))  # une autre version : on n'en sait rien


class CeQuiSeDit(DUneLivraison):
    def annoncer(self, etat, message="", age=0, noms=("site",), **composant):
        op, dits = self.op(etat), []
        op["composants"]["site"].update(composant)
        with mock.patch.object(annonces.niveaux, "signaler", lambda genre, texte, **_: dits.append((genre, texte))), mock.patch.object(github, "github_prs", lambda: [pr(state="MERGED")]), \
                mock.patch.object(archives, "controles", lambda _: None):  # fmt: skip
            annonces.dire(op, etat, list(noms), message, age)
        return dits

    def test_reussie_echouee_ou_revenue_en_arriere(self):
        self.assertEqual(self.annoncer(etats.REUSSIE, version="1.5"), [("livraison", "✅ Livraison réussie : site 1.5 (#7) ; réserves : aucun contrôle noté, pas relue, pas essayée, aucun accord noté")])
        self.assertEqual(self.annoncer(etats.ECHOUEE, "disque plein", intacte=True), [("echec", "⚠ Livraison échouée : site, disque plein ; la production n'a pas bougé")])
        self.assertEqual(self.annoncer(etats.RETOUR), [("echec", "⚠ Livraison revenue en arrière : site")])
        for rien in (self.annoncer(etats.EN_COURS), self.annoncer(etats.REUSSIE, noms=()), self.annoncer(etats.REUSSIE, age=2 * 86400)):
            self.assertEqual(rien, [])

    def test_la_carte_porte_la_liste_d_une_pr_ouverte(self):
        with mock.patch.object(cartes.apercus, "previews_opened", lambda: {}), mock.patch.object(reglages, "SUIVI", f"{self.relectures}/suivi.json"):
            self.assertEqual([[c["cle"] for c in cartes.pr_summary(pr(state=etat, title="T", url="https://example.org/7"))["verifications"]] for etat in ("OPEN", "MERGED")], [["ci", "relecture", "essai"], []])


if __name__ == "__main__":
    unittest.main()
