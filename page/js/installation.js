// Ce que la page sait de l'installation (atboard/socle/declaration.py). Ce fichier porte les réglages des tests ;
// le service de la page le remplace par ceux de l'installation.
export const INSTALLATION = {
  "version": "0.1.0",
  "projet": "Projet",
  "projets": [],
  "chez": false,
  "hote": "dev.example.org",
  "machine": "Machine",
  "prefixe": "atboard",
  "commande": "atboard",
  "app": "https://dev.example.org:8443",
  "comptes": {
    "principal": {
      "nom": "Principal",
      "abonnement": "Claude Max",
      "modeles": [
        "fable",
        "opus",
        "sonnet",
        "haiku"
      ],
      "defaut": {
        "modele": "opus",
        "effort": "xhigh"
      },
      "capacite": 4
    },
    "second": {
      "nom": "Second",
      "abonnement": "Claude Pro",
      "modeles": [
        "opus",
        "sonnet",
        "haiku"
      ],
      "defaut": {
        "modele": "opus",
        "effort": "medium"
      },
      "capacite": 2
    }
  },
  "compte_defaut": "principal",
  "codex": {
    "actif": true,
    "abonnement": "ChatGPT Plus"
  },
  "relecteurs": {
    "codex": "Codex",
    "principal": "Principal",
    "second": "Second"
  },
  "efforts": [
    "low",
    "medium",
    "high",
    "xhigh",
    "max"
  ],
  "risque_etiquete": true,
  "acces": {
    "mode": "delegue",
    "connexion": ""
  },
  "modules": {
    "apercu": false,
    "captures": false,
    "outil": true,
    "discord": false
  }
};
