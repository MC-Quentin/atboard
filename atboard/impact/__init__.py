"""Ce que touche une PR, et l'explorateur du projet : ses fichiers, ses composants, qui utilise quoi. En lecture seule.

    imports.py   ce qu'un fichier dit importer (Python, JavaScript, TypeScript, Vue, Svelte, et Rust par rust.py). Du texte seul
    paquets.py   les manifestes : où sont les paquets, de qui ils disent dépendre, par où l'on y entre. Du texte seul
    lieux.py     les genres de liens (lus ou supposés), et les chemins d'un dépôt
    resoudre.py  de ce qui est écrit au fichier du dépôt ; pour Rust, caisses.py
    projet.py    ce que le module du projet ajoute : des noms de composants, des liens, un graphe déjà calculé
    graphe.py    tout un commit, dans les deux sens ; gardé, et rien d'inchangé ne se relit
    portee.py    d'un changement à tout ce qu'il atteint
    explorer.py  un dossier, un fichier et ce qu'il y a autour, les composants ; socle/secret.py retient ce qui a l'air de porter un secret
    calcul.py    le travail se fait à côté : la page demande, et n'attend jamais un dépôt entier
    routes.py    les adresses que lit la page

Le dépôt se lit dans git par memoire/arbre.py, à la tête de la branche regardée : ni disque, ni réseau, ni rien d'exécuté."""
