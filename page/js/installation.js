// Ce que la page sait de l'installation (atboard/socle/declaration.py). Ce fichier porte les réglages des tests ;
// le service de la page le remplace par ceux de l'installation.
export const INSTALLATION = {
  "version": "0.1.0",
  "projet": "Projet",
  "chez": false,
  "page_installee": "",
  "hote": "dev.example.org",
  "machine": "Machine",
  "prefixe": "atboard",
  "commande": "atboard",
  "branche": "main",
  "app": "https://dev.example.org:8443",
  "connecteurs": {
    "claude": {
      "nom": "Claude",
      "agent": "Claude Code",
      "programme": "claude",
      "installer": "https://code.claude.com/docs",
      "pret": true,
      "reflexion": true
    },
    "chatgpt": {
      "nom": "ChatGPT",
      "agent": "Codex",
      "programme": "codex",
      "installer": "https://developers.openai.com/codex",
      "pret": true,
      "reflexion": true
    },
    "mistral": {
      "nom": "Mistral",
      "agent": "Vibe",
      "programme": "vibe",
      "installer": "https://docs.mistral.ai/mistral-vibe",
      "pret": true,
      "reflexion": true
    },
    "gemini": {
      "nom": "Gemini",
      "agent": "Antigravity",
      "programme": "agy",
      "installer": "https://antigravity.google/docs",
      "pret": true,
      "reflexion": true
    }
  },
  "comptes": {
    "principal": {
      "nom": "Principal",
      "sigle": "Pri",
      "connecteur": "claude",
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
      "capacite": 4,
      "pret": true
    },
    "second": {
      "nom": "Second",
      "sigle": "Sec",
      "connecteur": "claude",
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
      "capacite": 2,
      "pret": true
    },
    "codex": {
      "nom": "ChatGPT",
      "sigle": "GPT",
      "connecteur": "chatgpt",
      "abonnement": "ChatGPT Plus",
      "modeles": [
        "gpt-6-sol",
        "gpt-6-luna"
      ],
      "defaut": {
        "modele": "",
        "effort": ""
      },
      "capacite": 0,
      "pret": true
    }
  },
  "compte_defaut": "principal",
  "relecteurs": [
    "codex",
    "principal",
    "second"
  ],
  "efforts": [
    "low",
    "medium",
    "high",
    "xhigh",
    "max"
  ],
  "risque_etiquete": true,
  "toujours_pr": false,
  "validation": true,
  "lourds": 1,
  "acces": {
    "mode": "delegue",
    "connexion": ""
  },
  "modules": {
    "apercu": false,
    "apercu_gratuit": false,
    "captures": false,
    "outil": true,
    "discord": false,
    "lab": false,
    "jumelage": false
  }
};
