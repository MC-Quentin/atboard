# Une extension Chrome à la place du terminal : étude

Rien n'est écrit, rien n'a été essayé. Lu le 02/01/2027 dans la documentation de Chrome et dans le code de Chromium. La question : pour que « Tester »
([tester.md](tester.md)) rende de vrais gestes et un profil complet, une extension peut-elle remplacer la ligne de terminal qui jumelle une machine ?

## Ce qu'elle donnerait

Par [`chrome.debugger`](https://developer.chrome.com/docs/extensions/reference/api/debugger), sur un onglet, dans le Chrome de tous les jours, déjà connecté à l'app :

- **de vrais gestes** (domaine `Input`) : l'app les reçoit comme les tiens, plein écran et son compris ;
- **une vraie capture** (`Page`), rendu 3D et interface ensemble ;
- **un profil complet** (`Tracing`). `Profiler` n'est pas permis, mais la trace porte les mêmes piles, et c'est ce que le Lab sait déjà lire. D'après le
  code de Chromium (`tracing_handler.cc`), une extension y a droit depuis un onglet, avec une partie seulement des sources. **À vérifier en premier** : que les piles de JavaScript et la carte graphique en soient.

## Ce qu'elle demande

| Sujet | Ce qu'il en est |
| --- | --- |
| Droits | `debugger`. Chrome l'annonce par « [lire et modifier toutes vos données sur tous les sites](https://developer.chrome.com/docs/extensions/reference/permissions-list) », même si l'extension s'en tient à l'app |
| Bannière | dans toutes les fenêtres du profil, tant qu'elle est attachée. « Annuler » y met fin, et rien d'autre ne l'enlève |
| Ouvrir les outils de développement | sur cet onglet, met fin à la séance |
| Hors du magasin | « mode développeur », un dossier à charger et à remplacer soi-même à chaque version. Sur Mac et Windows, [pas d'autre voie](https://developer.chrome.com/docs/extensions/how-to/distribute) sans règles d'entreprise |
| Dans le magasin | un compte payé une fois, une politique de confidentialité, et une [relecture](https://developer.chrome.com/docs/webstore/review-process) à chaque version : quelques jours, parfois des semaines, et rien ne garantit l'accord pour ce droit-là. « Non répertoriée » suit les mêmes règles |
| Une adresse par installation | l'app de chacun a la sienne : l'extension la demanderait à l'usage, ou demanderait tout |

## Ce qui resterait impossible

- L'iPhone et l'iPad, et Safari ou Firefox partout : seule l'étape 1 y marche.
- Agir sans ton navigateur ouvert, ou sans la bannière.
- Protéger ta session : elle agirait dans ton profil de tous les jours, à côté de ta messagerie. Le navigateur des agents, lui, a un profil à part.

## Ce que cela coûterait

Un second pilote en JavaScript, à tenir à jour à côté de celui du compagnon ; un jumelage à lui ; une publication de plus, que le magasin relit ; et la charge de
garder sûr un programme qui peut lire tous tes sites. Si le compte du magasin est volé, tous ceux qui l'ont installée sont touchés.

## Conclusion : ne pas faire

Elle échange une ligne de terminal contre le droit le plus large que Chrome sache donner, une bannière et un magasin. Pour ce prix, elle ne rend rien que le navigateur
des agents ([navigateur.md](navigateur.md)) ne rende déjà, avec un profil à part.

À rouvrir si les trois sont vrais : « Tester » sert souvent ; il bute sur des gestes simulés ou des profils incomplets, sur ordinateur ; et le terminal reste ce qui
empêche de jumeler. Le premier pas serait alors un essai d'une heure, sans magasin : attacher, `Tracing.start`, et lire la trace par `atboard lab trace fonctions`.
