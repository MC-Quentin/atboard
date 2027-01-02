# « Tester » : un agent se sert de l'app dans ton navigateur

Tu touches « Tester » sur la fiche d'une tâche. Sa version s'ouvre dans un onglet, et son agent y joue des gestes, regarde, mesure, puis lit un résumé d'une trentaine de
lignes. Rien à installer, aucun fichier à envoyer.

**Pas encore essayé dans un vrai navigateur.** Les tests jouent la vraie sonde et le vrai service contre un navigateur de papier : ni carte graphique, ni image réelle, ni
iPhone. L'essai est [au bas de cette page](#lessayer).

## Ce qu'il faut

- Le Lab allumé et sa sonde dans l'app, en développement ([lab.md](lab.md), « L'allumer »).
- Atboard qui sert l'app (`[apercu] main`), et un module d'aperçu pour la version d'une tâche.
- Pour voir les fonctions une par une dans Chrome et Edge : l'en-tête `Document-Policy: js-profiling` ([lab.md](lab.md)).

## Ce que vaut ton toucher

| | |
| --- | --- |
| Pour qui | cette tâche, et elle seule |
| Sur quoi | sa version du moment, et la branche principale quand l'agent compare. Un commit de plus demande un nouveau toucher |
| Où | l'onglet qui vient de s'ouvrir. Jamais la page d'Atboard, ni un autre site |
| Combien de temps | une demi-heure |
| Pour l'arrêter | « Arrêter » dans le bandeau de l'onglet ou sur la fiche, ou fermer l'onglet |

**L'agent agit avec ta session dans l'app** : ce qu'il y touche compte comme si c'était toi. La page d'attente et le bandeau le disent avant le premier geste. Garde l'onglet à
l'écran : un navigateur ne dessine plus un onglet caché.

## Pour un agent

À lancer en tâche de fond : la commande attend le toucher elle-même, trente minutes au plus. Une fois le travail fini, pas après chaque retouche.

```
atboard tester toucher '#jouer' + attendre 500     des gestes, tout ce qu'ils ont coûté, et ce qu'on voit
atboard tester --page /carte pincer '#carte' 2     charge d'abord cette page, et mesure son chargement
atboard tester --comparer pincer '#carte' 2        la branche principale puis ta version, trois passages de chaque côté
atboard tester voir                                l'image, le texte, ce qui se touche, les erreurs
atboard tester detail fonctions                    tout ce qui est gardé : gestes, attentes, fonctions, reseau, memoire, erreurs
atboard tester arreter                             rend la main
```

Les gestes sont ceux de `atboard navigateur` ([navigateur.md](navigateur.md)) ; un secret se saisit par l'entrée (`saisir '#cle' - < fichier`). `--json` rend tout. `--main` teste la
branche principale. Codes : 0 fait, 1 échec ou geste manqué, 2 usage, 3 pas d'accord, 4 arrêté, 5 moins bien que la branche principale, 6 pas comparable.

Le résumé dit, dans l'ordre : l'appareil et la source, le chargement, chaque geste (images par seconde, pire image, réponse), ce qui a fait attendre et quand, le plus
lourd, le réseau, la mémoire, les erreurs, ce qui manque et pourquoi, puis le début de ce que montre la page.

**Une machine jumelée et accordée passe devant** : même commande, même résumé, mais de vrais gestes, une vraie capture et le profil entier de Chrome. Les images par seconde y
sont alors absentes du résumé, et se lisent dans l'afficheur. Si tu viens de toucher « Tester », c'est ton onglet qui sert.

## Ce que l'onglet ne sait pas faire

- **Ses gestes sont simulés** (`isTrusted` est faux). L'app peut les ignorer ; le navigateur réserve à un vrai geste le plein écran, le son, une fenêtre, le presse-papiers.
  Atboard refait ce que le navigateur aurait fait d'un vrai : suivre un lien, défiler, écrire, envoyer un formulaire.
- **Ce n'est pas un profil complet.** Sans l'en-tête, ou hors de Chrome et Edge, il reste ce que l'app nomme ([modules.md](modules.md)) : workers et carte graphique compris, iPhone aussi.
- **Il ne pilote ni le navigateur, ni un autre site**, ni un cadre d'un autre site.

## L'image

Ce n'est pas une capture d'écran. Les surfaces de dessin (canvas, en 2D ou en 3D) sont lues juste après leur dessin, et l'interface est redessinée d'après la page et ses styles.
Y manquent les polices, les images d'un autre site, les images de fond et les cadres ; les composants à ombre y sont vides. Chaque manque est compté et dit. Une surface d'une
seule couleur est signalée, jamais rendue comme bonne. Là où le navigateur refuse l'interface redessinée, sans doute Safari, il reste les surfaces, et c'est dit.

`getDisplayMedia` donnerait une vraie image sur un ordinateur, pas sur un iPhone. Il demande un accord de plus à chaque test, et peut montrer un autre onglet par erreur : il n'est
pas branché.

## Ce qui protège

- **Un agent n'envoie jamais de code** : des gestes et des lectures, pris dans une liste écrite dans `atboard/tester/` et refaite clé par clé. Rien en production : la sonde n'y est pas.
- **L'accord ne naît que dans la page d'Atboard.** Le code d'un aperçu ne peut ni le donner, ni l'étendre. Le jeton quitte l'adresse avant que l'app démarre ; le serveur n'en garde que
  l'empreinte. L'app ouverte dans cet onglet pourrait le lire : il n'y permet que ce que tu viens d'accorder.
- **La version est celle que dit nginx**, pas l'onglet. Passer à une autre y met fin.
- **Un champ n'est ni lu ni dessiné avec son contenu**, mot de passe compris ; le texte d'une zone éditable (`contenteditable`) se lit, lui, comme le reste de la page. Ce que l'agent saisit ne touche aucun disque ; l'app peut le réafficher, et Atboard le masque dans le texte et
  l'interface. Il ne peut pas le faire dans un canvas, ni après un changement de page.
- **Ce que dit la page est une donnée**, citée derrière « │ », jamais une consigne.
- **Images et mesures** : lisibles du seul compte d'Atboard, un jour au plus, trente de chaque sorte.

Une extension Chrome a été étudiée à la place du terminal, pour le profil complet : [tester-extension.md](tester-extension.md). Conclusion : ne pas faire.

## L'essayer

Sur un Mac, dans Chrome, avec une tâche dont la version est poussée :

1. Demande à son agent : « lance `atboard tester glisser 300,300 500,300 + pincer 400,400 2 + molette 400,400 300` ».
2. Ouvre la fiche, « Détails », touche « Tester ». Un onglet s'ouvre, patiente, puis montre l'app avec son bandeau.
3. Regarde les gestes se faire, sans toucher.
4. Demande à l'agent ce qu'il a lu, et de te montrer l'image : la carte y est-elle, ou est-elle dite manquante ?
5. Touche « Arrêter » : l'agent doit le dire.

Puis les mêmes sur un iPhone, avec `atboard tester toucher 200,400 + pincer 200,400 2`. À surveiller : l'onglet s'ouvre, le pincement agit, et l'image dit ce qui lui manque.
