"""Se déplacer dans la page : ses cinq vues, « Retour », les adresses ; et ce que les feuilles de style promettent au doigt et à l'œil. La
vraie page, dans Node seul (tests/page_vues.cjs) : ce qui se dessine ne se vérifie que dans un navigateur.

    python3 -m unittest tests.test_page_vues
"""

import glob
import re
import unittest

from tests import NODE, OUTIL, lire
from tests.test_page_modules import PAGE, A, node

TACHE, AUTRE = "Un clic sur l'en-tête trie la colonne", "Export CSV de la liste"


def jouer(parcours, *plus):
    return node("page_vues.cjs", PAGE, parcours, *plus)


def ou(adresse, vue, fenetre=None, retour=False, haut=0):
    return {"adresse": adresse, "vue": vue, "fenetre": fenetre, "retour": retour, "haut": haut}


@unittest.skipUnless(NODE, "node absent")
class Vues(unittest.TestCase):
    def test_chaque_vue_a_ses_cases_son_adresse_et_son_titre(self):
        vu = jouer("vues")
        self.assertEqual(vu["depart"], ou("", "accueil"))
        self.assertEqual(vu["aller"], [[ou("#travaux", "travaux"), ["encours"]], [ou("#projet", "projet"), ["portes"]],
                                       [ou("#versions", "versions"), ["main", "historique"]], [ou("#plus", "plus"), ["bandeau", "menu", "outil"]]])  # fmt: skip
        self.assertEqual([t.split(" · ")[0] for t in vu["titres"]], ["Travaux", "Projet", "Versions", "Plus"])
        self.assertEqual((vu["etapes"], vu["ailleurs"]), (5, ["travaux", False]))  # Ctrl et un clic : au navigateur, dans un autre onglet

    def test_retour_rend_chaque_vue_a_sa_hauteur(self):
        vu = jouer("vues")
        self.assertEqual(vu["revient"], [ou("#versions", "versions", haut=400), ou("#projet", "projet", haut=300), ou("#travaux", "travaux", haut=200), ou("", "accueil", haut=100)])
        self.assertEqual(vu["avance"], ou("#travaux", "travaux", haut=200))

    def test_ce_qui_attend_se_dit_sur_l_onglet(self):
        vu = jouer("attendent")
        self.assertEqual(vu["onglets"], [["Accueil, 3 décisions à prendre", "3", False], ["Travaux", "", True], ["Projet", "", True], ["Versions", "", True], ["Plus, nouvelle version", "", False]])

    def test_un_autre_compte_n_a_que_ce_qu_il_peut_lire(self):
        vu = jouer("lecteur")
        self.assertEqual((vu["ici"], [x[0] for x in vu["onglets"]]), (ou("", "travaux"), ["Travaux", "Versions", "Plus"]))
        self.assertEqual((vu["memoire"], vu["conso"], vu["reglages"]), (False, False, False))


@unittest.skipUnless(NODE, "node absent")
class Chemin(unittest.TestCase):
    def test_de_fenetre_en_fenetre_puis_pas_a_pas(self):
        vu = jouer("chemin")
        tache = ou("#ouvrir=tri-colonnes", "travaux", TACHE, haut=700)  # la première : la fermer suffit, pas de bouton « Retour »
        self.assertEqual((vu["tache"], vu["dessus"]), (tache, ou("#travaux", "travaux", "Fusionner #43 dans main", True, 700)))
        self.assertEqual(vu["revenu"], [tache, 220, "Détails"])  # son onglet, et la hauteur où on la lisait
        self.assertEqual((vu["ferme"], vu["rouverte"]), (ou("#travaux", "travaux", haut=700), tache))

    def test_la_croix_ferme_tout_et_rend_la_vue(self):
        vu = jouer("chemin")
        self.assertEqual(vu["croix"], ou("#travaux", "travaux", haut=700))
        self.assertEqual(vu["enchaine"], [ou("#projet", "projet"), ou("#travaux", "travaux", haut=700)])  # sans attendre le navigateur

    def test_une_fenetre_qui_en_remplace_une_garde_le_chemin(self):
        vu = jouer("cherche")
        self.assertEqual(vu, {"ici": ou(f"#ouvrir={A}", "accueil", AUTRE, True), "revenu": ou("#ouvrir=tri-colonnes", "accueil", TACHE), "etapes": 3})

    def test_ce_qui_n_existe_plus_se_saute(self):
        self.assertEqual(jouer("partie")["revenu"], ou("#travaux", "travaux"))

    def test_la_page_rechargee_garde_son_chemin(self):
        """Sur un téléphone, l'onglet se recharge en revenant d'une autre app."""
        vu = jouer("recharge")
        self.assertEqual(vu["ici"], ou("#ouvrir=tri-colonnes", "travaux", TACHE, haut=640))
        self.assertEqual((vu["dessous"], vu["accueil"]), (ou("#travaux", "travaux", haut=640), ou("", "accueil")))


@unittest.skipUnless(NODE, "node absent")
class Ensemble(unittest.TestCase):
    """Le parcours d'une tâche, les archives et les livraisons, chacun dans sa vue."""

    def test_a_toi_se_lit_a_l_accueil_et_sur_la_carte_sans_se_repeter(self):
        vu, tri = jouer("etapes"), "tache/tri-colonnes"
        self.assertEqual({x[0]: x[1:] for x in vu["decision"]}, {"Demande": ["Attend ta réponse · Rouge ou bleu ?", "Répondre"], AUTRE: ["Demande-lui de commiter ce qu'il a changé", "Voir"]})
        dits = {x[0]: x[1] for x in vu["encours"]}
        self.assertEqual(set(dits), {TACHE, "Travaille"})  # une tâche, une seule réponse
        self.assertTrue(dits[TACHE].startswith("#43 · CI · Agent disponible"), dits[TACHE])
        self.assertTrue(dits["Travaille"].startswith("Agent au travail"), dits["Travaille"])  # l'étape dirait la même chose
        # Autant de décisions à l'accueil que de tâches qui « t'attendent » dans Travaux.
        self.assertEqual((vu["onglet"], vu["titre"]), ("Accueil, 2 décisions à prendre", "En cours 4 · 2 t'attendent"))
        self.assertEqual(sorted(vu["devant"]), sorted(["tache/demande", f"tache/{A}"]))
        self.assertEqual(vu["cartes"][f"tache/{A}"], ["Petit changement Travail à commiter · ensuite, poser sur main", "À toi demande-lui de commiter ce qu'il a changé"])
        self.assertEqual(vu["cartes"]["tache/demande"], ["Petit changement Travail à commiter · ensuite, poser sur main"])  # sa question est dessous
        self.assertEqual(vu["cartes"][tri], ["Développement CI · ensuite, fusion", "Rien à faire de ton côté pour l'instant"])

    def test_une_question_archivee_se_rouvre_et_retour_rend_travaux(self):
        vu = jouer("archivee")
        self.assertEqual(vu["liste"], [ou("#finies", "travaux", "Tâches finies", haut=500), ["Pourquoi ce tri ?", "Autre question"]])
        self.assertEqual(vu["archive"], ou("#finie=pourquoi", "travaux", "Pourquoi ce tri ?", True, 500))
        self.assertEqual((vu["rouverte"][0]["fenetre"], vu["rouverte"][0]["retour"], vu["rouverte"][1]), ("Pourquoi ce tri ?", True, True))
        self.assertEqual(vu["revient"], [ou("#finies", "travaux", "Tâches finies", haut=500), ["Autre question"]])  # elle n'est plus finie
        self.assertEqual(vu["fin"], ou("#travaux", "travaux", haut=500))

    def test_livre_ou_a_livrer_se_lit_dans_versions(self):
        vu = jouer("livrees")
        self.assertEqual((vu["ici"], vu["cases"], vu["dites"][:2]), (ou("#versions", "versions"), ["main", "historique"], ["#42 à livrer", "#41 livrée"]))

    def test_les_reglages_du_projet_sont_sous_plus(self):
        vu = jouer("reglages")
        self.assertEqual(vu["ici"], ou("#reglages=projets", "plus", "Réglages"))
        self.assertEqual(vu["blocs"], [["pr", "Valider"], ["taches", "Archiver après"], ["apercu", "Préparer d'avance l'aperçu d'une PR"], ["lab", "Allumé"]])
        self.assertEqual(vu["revient"], ou("#plus", "plus"))
        # Un module qui ne déclare rien : le réglage dit que rien ne part seul, et pourquoi. Déclaré gratuit : ce qui partira.
        self.assertEqual(vu["apercu"], "Aucun ne part seul pour l'instant : le module d'aperçu de ton projet ne déclare pas qu'il ne passe par aucun service payant ou limité.")
        gratuit = jouer("reglages-gratuit")
        self.assertIn("charge", [bloc[0] for bloc in gratuit["blocs"]])  # plusieurs travaux lourds à la fois : la mémoire à laisser libre se règle
        self.assertTrue(gratuit["apercu"].startswith("Oui : quand un agent a fini une PR qui change ce qui se voit, son aperçu se prépare seul"))


@unittest.skipUnless(NODE, "node absent")
class Adresses(unittest.TestCase):
    def test_une_adresse_ouvre_sa_vue_ou_sa_fenetre_et_reste(self):
        for adresse, vue, fenetre in (("#travaux", "travaux", None), ("#plus", "plus", None), ("#ouvrir=tri-colonnes", "accueil", TACHE), ("#livraison", "accueil", "Livraison"),
                                      ("#consommation", "accueil", "Consommation"), ("#reglages=version", "accueil", "Réglages"), ("#ailleurs", "accueil", None)):  # fmt: skip
            with self.subTest(adresse):
                vu = jouer("adresse", adresse)
                del vu["toast"]
                self.assertEqual(vu, ou(adresse, vue, fenetre))
        vu = jouer("adresse", "#tache=Trier")
        self.assertEqual((vu["adresse"], vu["toast"]), ("", "Texte venu d'un lien : relis-le avant d'envoyer"))  # un texte, lui, n'y reste pas

    def test_un_lien_la_page_ouverte(self):
        vu = jouer("lien")
        tache, livraison = ou("#ouvrir=tri-colonnes", "versions", TACHE), ou("#livraison", "versions", "Livraison", True)
        self.assertEqual([vu["vue"], vu["fenetre"], vu["dessus"], vu["inconnue"]], [ou("#versions", "versions"), tache, livraison, ou("#ailleurs", "versions")])
        self.assertEqual(vu["recule"], [livraison, tache, ou("#versions", "versions"), ou("", "accueil", haut=300)])


# Ce qui garde moins de 44 px dessinés, et ce qui l'explique. Ailleurs, une règle qui en dessine moins agrandit la prise par un `::before`.
PETITES = {
    ".glisse": "à la souris seulement", ".trace button": "les points d'une courbe se recouvriraient ; la liste ouvre les mêmes relevés",
    "button.tag": "la ligne entière se touche aussi", "#cote": "44 px avec son `::before`", ".btn.sm": "44 px avec son `::before`", "button.chip": "44 px avec son `::before`",
}  # fmt: skip


class Lisible(unittest.TestCase):
    def regles(self):
        for chemin in sorted(glob.glob(f"{OUTIL}/page/styles/*.css")):
            for selecteur, regle in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", lire(chemin[len(OUTIL) + 1 :]), flags=re.S)):
                yield selecteur.strip(), regle

    def test_rien_de_ce_qui_se_touche_ne_fait_moins_de_44_px(self):
        petites = set()
        for selecteur, regle in self.regles():
            touche = [s.strip() for s in selecteur.split(",") if re.search(r"(?:btn|button|summary|select|textarea|\ba|#cote|\.glisse|\.pli)(?:[.:#\[][\w().:#\[\]=\"-]+)*$", s.strip()) and "::" not in s]
            if touche and any(int(px) < 44 for px in re.findall(r"(?:^|;)\s*(?:min-)?(?:height|width):(\d+)px", regle)):
                petites.update(touche)
        self.assertEqual(sorted(s for s in petites if not any(s.startswith(p) for p in PETITES)), [])

    def test_un_champ_a_la_police_de_la_page(self):
        """Un navigateur donne à chaque sorte de champ une police à lui, à chasse fixe parfois : la page rend la sienne à toutes, et rien ne la reprend."""
        sortes, regles = ("button", "input", "select", "textarea"), list(self.regles())
        rendue = {s.strip() for selecteur, regle in regles if re.search(r"(?:^|;)font:inherit(?:;|$)", regle) for s in selecteur.split(",")}
        self.assertEqual([x for x in sortes if x not in rendue], [])
        ecrits = lire("page/index.html") + "".join(lire(p[len(OUTIL) + 1 :]) for p in glob.glob(f"{OUTIL}/page/js/*.js"))
        balises = re.findall(r"<(?:input|select|textarea)\b[^>]*>", ecrits)
        self.assertGreater(len(balises), 30)
        siens = {f"{signe}{nom}" for balise in balises for signe, cle in (("#", "id"), (".", "class")) for dit in re.findall(rf' {cle}="([\w -]+)"', balise) for nom in dit.split()}
        vise = lambda s: re.match(r"(?:input|select|textarea)\b", s) or siens & set(re.findall(r"[#.][\w-]+", s))  # noqa: E731  ce que la règle habille : le dernier maillon
        autres = {s.strip() for selecteur, regle in regles for s in selecteur.split(",") if vise(re.split(r"[\s>+~]+", s.strip())[-1])
                  for police in re.findall(r"(?:^|;)font(?:-family)?:([^;]+)", regle) if police != "inherit"}  # fmt: skip
        self.assertEqual(autres, {".mem-ecrire"})  # le texte Markdown d'une note : à chasse fixe exprès

    def test_la_barre_se_lit_sans_ses_dessins(self):
        nav = re.search(r'<nav id="barre" aria-label="[^"]+" hidden>(.*?)</nav>', lire("page/index.html"), re.S)[1]
        liens = re.findall(r'<a href="#(\w+)" data-aller="(\w+)">(<svg[^>]*aria-hidden="true".*?</svg>)<span>(\w+)</span>', nav)
        self.assertEqual([(a, b, nom) for a, b, _, nom in liens], [(x, x, x.capitalize()) for x in ("accueil", "travaux", "projet", "versions", "plus")])
        self.assertRegex(lire("page/index.html"), r'<button class="icon-btn" id="sheet-retour" data-act="retour" aria-label="Retour" hidden>')

    def test_les_couleurs_de_texte_se_detachent_dans_les_deux_themes(self):
        """4,5 au moins : ce que demande un petit texte (WCAG AA). Les mélanges sont ceux de `color-mix(in srgb)`."""
        clair, sombre = lire("page/styles/base.css").split("@media (prefers-color-scheme:dark)")[:2]
        couleurs = lambda t: {k: [int(h[i : i + 2], 16) for i in (0, 2, 4)] for k, h in re.findall(r"--([\w-]+):#([0-9a-f]{6})\b", t.replace("#fff;", "#ffffff;").split("*{box-sizing")[0])}
        melange = lambda a, b, part: [x * part + y * (1 - part) for x, y in zip(a, b)]

        def eclat(c):
            r, v, b = (x / 255 / 12.92 if x / 255 <= 0.03928 else ((x / 255 + 0.055) / 1.055) ** 2.4 for x in c)
            return 0.2126 * r + 0.7152 * v + 0.0722 * b

        def contraste(a, b):
            bas, haut = sorted((eclat(a), eclat(b)))
            return (haut + 0.05) / (bas + 0.05)

        for theme, c in (("clair", couleurs(clair)), ("sombre", {**couleurs(clair), **couleurs(sombre)})):
            paires = {
                "onglet": (c["muted"], c["bg"]), "onglet choisi": (c["accent-ink"], melange(c["accent"], c["bg"], 0.26)), "nombre sur l'onglet": (c["bg"], c["ko"]),
                "précision": (c["muted"], c["surface"]), "étiquette bleue": (c["accent-ink"], melange(c["accent"], c["surface"], 0.15)),
                **{f"étiquette {k}": (melange(c[k], c["text"], 0.62), melange(c[k], c["surface"], 0.15)) for k in ("grey", "ok", "ko", "wait")},
            }  # fmt: skip
            for quoi, (texte, fond) in paires.items():
                with self.subTest(theme=theme, quoi=quoi):
                    self.assertGreaterEqual(round(contraste(texte, fond), 2), 4.5)
        styles = "".join(lire(p[len(OUTIL) + 1 :]) for p in glob.glob(f"{OUTIL}/page/styles/*.css"))
        self.assertIn("color:color-mix(in srgb,var(--c) 62%,var(--text))", styles)  # les parts comptées ici sont celles des feuilles
        self.assertNotRegex(styles, r"[^-]color:color-mix\(in srgb,var\(--(?:c|wait)\) (?:7[1-9]|[89]\d)%,var\(--text\)\)")


if __name__ == "__main__":
    unittest.main()
