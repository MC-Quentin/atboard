# Jumeler une machine

Relier ton Mac, ton PC ou un autre Linux à Atboard, pour qu'un agent s'en serve : un vrai navigateur, une vraie carte graphique.

**Jumelée, une machine ne fait que dire son état.** Une seule chose peut s'y ajouter, si tu l'acceptes là-bas et dans la page : le navigateur des
agents ([navigateur.md](navigateur.md)). Ni test, ni commande.

Facultatif et éteint par défaut. Éteint, aucune adresse n'en est servie. « Réglages », « Machines » l'allume, ou `[jumelage] actif = true`.

## Jumeler

Il faut, sur la machine : Python 3.9 ou plus, et le réseau d'où tu ouvres la page (`[page] reseaux`). Ni compte, ni droit d'administrateur.

1. « Réglages », « Machines » : choisis une durée (une heure, un jour, une semaine, ou jusqu'à ce que tu la retires), puis « Jumeler ».
2. Copie la ligne de ta machine, colle-la dans son terminal. Elle télécharge un fichier, `~/.atboard/compagnon.py`, et le lance.
3. Le compagnon montre ce qu'il va dire de la machine et demande ton accord. Sans « o », rien ne part. Il demande ensuite si un agent pourra
   ouvrir un navigateur à part, sur les adresses qu'il affiche : tu peux dire non, la machine se jumelle quand même.
4. Il affiche un nombre à six chiffres. La page montre le même : « Confirmer ». S'il diffère, « Refuser ».

Le code vaut dix minutes et une seule fois ; en demander un autre annule le premier. Vingt essais ratés le ferment aussi. Dix machines au plus.

| Ce que dit la page | Ce que cela veut dire |
| --- | --- |
| En ligne | le compagnon tourne et a donné de ses nouvelles depuis moins de 75 secondes |
| Hors ligne | en veille, éteinte ou sans réseau. Elle revient seule si le compagnon tourne encore |
| Arrêtée sur place | quelqu'un a fait Ctrl+C là-bas. Elle reste jumelée |

Après un redémarrage de la machine, le compagnon ne se relance pas seul : `python3 ~/.atboard/compagnon.py` (`py` sous Windows).

## Arrêter, retirer

- **Depuis la page** : « Retirer ». Son jeton ne vaut plus rien à l'instant ; le compagnon l'apprend, l'efface et s'arrête.
- **Depuis la machine** : Ctrl+C arrête, `python3 ~/.atboard/compagnon.py quitter` la retire. Sans réseau, il oublie tout quand même et te dit de la
  retirer aussi dans la page.
- **Toute seule**, à la fin de sa durée. La machine la compte aussi de son côté.

Le profil du navigateur des agents est effacé avec. Il reste là-bas le dossier `~/.atboard` : le compagnon et son journal. Supprime-le, il n'y a rien d'autre.

## Ce que la page sait de la machine

Son nom, son système, son processeur et ses cœurs, sa mémoire, sa carte graphique, ses navigateurs installés, et rien de plus : ni fichier, ni
compte, ni adresse, ni numéro de série. `python3 ~/.atboard/compagnon.py infos` le montre sans rien envoyer.

## Sécurité

- **La machine appelle, jamais l'inverse.** Aucun port ne s'y ouvre. Le compagnon n'appelle que l'adresse donnée, en https, et ne suit aucune redirection.
- **Son jeton naît sur elle.** Atboard n'en garde que l'empreinte : lire ses fichiers ne permet pas de se faire passer pour elle. Là-bas, il est
  dans un fichier que ton compte seul lit (sous Windows, il a les droits de ton dossier personnel).
- **Ce jeton n'ouvre que l'état de sa machine, et le travail qu'on lui donne** : rien de la page, ni d'une conversation.
- **Il faut deux accords**, là-bas puis dans la page, et le même nombre des deux côtés : un code lu par-dessus ton épaule ne suffit pas.
- **Un navigateur n'écrit pas à ces adresses** : une page ouverte ailleurs ne peut pas s'en servir.
- **Atboard détourné** : le compagnon ne fait que ce qui est écrit dans son fichier, et ne se met jamais à jour seul. Le serveur ne peut pas lui ajouter un pouvoir.
  Celui que tu as jumelé avant que le navigateur existe ne le gagne pas : il faut lui coller une nouvelle ligne. Mais
  c'est lui qui donne le fichier que tu télécharges : le jour où tu colles la ligne, tu lui fais confiance. Le fichier se lit avant d'être lancé.

Allumé, qui est sur un réseau autorisé peut, sans session, lire le programme du compagnon et essayer un code. Vingt essais ferment ce code : au pire, il
t'empêche de jumeler, et tu en demandes un autre.

Les machines jumelées sont celles de la page entière, pas d'un seul projet : elles se règlent depuis le projet qui a l'adresse. Une page à l'essai n'en a aucune.

## Et les machines jointes par ssh

Elles sont dans le même volet et n'ont pas changé. Un serveur Linux que `ssh` connaît déjà peut recevoir les tests d'une PR ([tests.md](tests.md)),
jumelage allumé ou non.

## Les adresses

| Adresse | Ce qu'elle fait |
| --- | --- |
| `GET /__machine/compagnon.py` | le programme |
| `POST /__machine/jumeler` | rend un code : `{"code", "empreinte", "infos"}` |
| `POST /__machine/vivre` | des nouvelles, avec le jeton. La réponse attend un changement, 25 secondes au plus |
| `POST /__machine/quitter` | la machine se retire |
| `POST /__versions/joindre/~machine` | ce qu'un travail a donné, avec le jeton : une image ou une trace, 25 Mo au plus |
| `/__versions/jumelage/…` | ce que fait la page, au propriétaire seul |

Sans réponse, le compagnon réessaie après une seconde, puis de plus en plus lentement, jusqu'à une minute.

## Brancher une capacité

`atboard/jumelage/capacites.py` tient la liste fermée de ce qu'une machine peut faire. `navigateur` est branchée (`atboard/jumelage/travaux.py`), `tests` ne
l'est pas.

| Capacité | Ses gestes |
| --- | --- |
| `navigateur` | `ouvrir` une adresse du projet, `agir` dans la page, `voir` ce qu'elle montre, `tracer` ce que cela coûte (un profil entier), `fermer` |
| `tests` | `passer` |

Il n'y a pas de geste « commande », et il ne doit pas y en avoir. Brancher une capacité demande trois choses :

1. **Côté Atboard**, `capacites.brancher("navigateur", {"ouvrir": refaire})`. `refaire` reçoit la demande d'un agent et en rend une neuve, clé par
   clé, ou lève `ValueError` : une adresse hors du projet s'arrête là.
2. **Côté compagnon**, le code de ces gestes, et leur nom dans `CAPACITES`. La machine les revérifie elle-même et montre ce qui tourne.
   Il se sert en un seul fichier : `porte.py` y met bout à bout les modules que `compagnon.py` importe de `atboard/jumelage/`.
3. **Le passage du travail**, qui commence toujours par `capacites.controler(machine, capacite, geste, demande)`. Il refuse si la capacité n'est pas
   branchée, pas accordée dans la page, pas acceptée sur la machine, ou si la machine est retirée, arrêtée ou hors ligne.

Une machine dont la capacité `tests` serait branchée paraît d'elle-même dans « Où passent les tests » (`atboard/ci/lieux.py`). Retirée, elle
rend au réglage du projet les PR qui y passaient. La PR d'un fork reste chez GitHub.

## Ce qui n'est pas là

- **Un lancement à l'ouverture de session, une icône.** Pour l'instant, le compagnon tourne tant que sa fenêtre est ouverte.
- **Les tests sur un Mac ou un PC.** Le code d'une PR y verrait tes fichiers : ces systèmes n'ont pas l'équivalent simple de l'enveloppe de
  [tests.md](tests.md). Une machine virtuelle serait le bon endroit.
- **Essayé** : le parcours entier, avec le vrai compagnon, sous Linux, sans nginx ni https. **Pas encore essayé** sur un vrai Mac ni un vrai PC.
