# Où passent les tests d'une PR

Chez GitHub, d'ordinaire : sa CI tourne sur la PR prête, et la fusion attend qu'elle réussisse. Un projet peut les faire passer ailleurs, parce que
son compte n'a plus de minutes ou parce que sa propre machine est plus rapide.

## Choisir le lieu

- **Pour le projet** : « Réglages », « Tests ». Sans rien choisir, c'est GitHub, ou `[tests] lieu` dans le fichier de réglages.
- **Pour une PR** : sa fiche, « Détails », « Où passent ses tests ». Ce choix ne vaut que pour elle, jusqu'à ce qu'elle se ferme.

C'est le geste du propriétaire, dans la page seulement : aucune commande ne le donne à un agent. La PR d'un fork reste toujours chez GitHub : son
code vient de n'importe qui, et il ne tourne sur aucune de tes machines.
