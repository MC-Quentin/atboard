// Répondre à ce que Claude Code demande : ce qui se montre, ce qui part, ce qui se passe quand c'est trop tard (page_faux.cjs).
const path = require('path'), { finir, horloge, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], { A, B, C } = projet;
const { donnees, conversations } = projet.demandes(), envois = [];
const conv = (nom) => conversations[nom], etat = { reponse: { etat: 'repondue', mot_pas_parti: null }, code: 200, tenir: null };
const repondre = (url, opts) => {
  if (url.endsWith('/donnees')) return rendre(donnees);
  if (url.includes('/conversation/')) return rendre(conv(url.split('/').pop()));
  if (!url.endsWith('/repondre')) return null;
  envois.push(JSON.parse(opts.body));
  return etat.tenir ? new Promise((ok) => { etat.tenir = () => ok(rendre(etat.reponse, etat.code)); }) : rendre(etat.reponse, etat.code);
};

finir(async () => {
  const avancer = horloge();
  const { window, $, clic, ecrire, module } = await ouvrir(page, repondre), { openBranch } = await module('fiche'), { loadConv } = await module('conversation');
  const nu = (s) => ($(s) ? $(s).textContent.replace(/\s+/g, ' ').trim() : null), sorties = {};
  const cocher = async (s) => { const x = $(s); x.checked = x.type === 'radio' ? true : !x.checked; x.dispatchEvent(new window.Event('change', { bubbles: true })); await souffle(); };
  const aller = async (tache, lue = true) => { openBranch(`tache/${tache}`, 'conversation'); do await souffle(20); while (!$('#sheet-root').classList.contains('open')); if (lue) avancer(700); };
  const dire = () => ({ demande: nu('.demande'), erreur: $('#sheet-err').hidden ? '' : nu('#sheet-err span'), saisie: $('#c-msg') && $('#c-msg').value, toast: nu('#toast') });
  const carte = (nom) => nu(`#encours [data-branch="tache/${nom}"] .ask`);
  await ({
    cartes: async () => { sorties.cartes = [carte(A), carte(B)]; sorties.boutons = [...window.document.querySelectorAll('#encours .actions .btn:first-child')].map((x) => x.textContent.trim()); sorties.rapides = !!$('#encours .quick'); },
    question: async () => {
      await aller(A);
      sorties.etats = [$('[data-decide]').disabled];
      await cocher('[data-choix-de="0"][value="1"]');
      sorties.etats.push($('[data-decide]').disabled);
      await cocher('[data-choix-de="1"][value="2"]');
      await cocher('[data-choix-de="1"][value="0"]');
      sorties.etats.push($('[data-decide]').disabled);
      await loadConv(); // relue toutes les 3 s : ce qui est coché reste
      sorties.coches = window.document.querySelectorAll('.demande input:checked').length;
      conv(A).attentes = [];
      await clic('[data-decide]');
      await souffle(20);
    },
    libre: async () => {
      await aller(A);
      await cocher('[data-choix-de="0"][value="0"]');
      ecrire('[data-autre-de="0"]', 'Les deux, au choix'); // écrire coche « Autre », et décoche le reste
      sorties.choisi = $('[data-choix-de="0"]:checked').value;
      ecrire('[data-autre-de="1"]', 'La borne');
      ecrire('[data-autre-de="1"]', ' ');
      sorties.vide = $('[data-decide]').disabled;
      ecrire('[data-autre-de="1"]', 'La borne');
      await clic('[data-decide]');
    },
    autoriser: async () => { await aller(B); sorties.lu = dire().demande; ecrire('#d-mot', ' vas-y '); conv(B).attentes = []; await clic('[data-decide="oui"]'); await souffle(20); },
    refuser: async () => { await aller(C); sorties.lu = dire().demande; await clic('[data-decide="non"]'); },
    sous_le_doigt: async () => { await aller(B, false); await clic('[data-decide="oui"]'); },
    trop_tard: async () => { Object.assign(etat, { code: 409, reponse: { erreur: "déjà répondue ailleurs, rien n'a été changé" } }); await aller(B); conv(B).attentes = []; await clic('[data-decide="oui"]'); await souffle(20); },
    changee: async () => { // une autre demande prend sa place pendant qu'on lit : la réponse d'avant ne la touche pas
      await aller(B);
      etat.tenir = true;
      await clic('[data-decide="oui"]');
      const suivante = { ...conv(B).attentes[0], id: 'f'.repeat(16), empreinte: 'f'.repeat(64), parties: [{ nom: '', texte: 'autre commande' }] };
      conv(B).attentes = [suivante];
      etat.tenir();
      etat.tenir = null;
      await souffle(20);
      await clic('[data-decide="oui"]'); // tout de suite : elle n'est pas lue
    },
    mot_perdu: async () => { etat.reponse.mot_pas_parti = 'un dialogue est ouvert'; await aller(B); ecrire('#c-msg', 'ma suite'); ecrire('#d-mot', 'vas-y'); conv(B).attentes = []; await clic('[data-decide="oui"]'); await souffle(20); },
    app: async () => { conv(B).attentes[0].repondable = false; await aller(B); sorties.lien = $('.demande .actions a') && $('.demande .actions a').href; sorties.decide = !!$('[data-decide]'); },
    sans_crochet: async () => { // deux sessions ouvertes depuis l'app, l'une après l'autre : ni l'une ni l'autre n'a d'identifiant
      Object.assign(conv(B).attentes[0], { id: null, empreinte: undefined, repondable: false, parties: [] });
      Object.assign(conv(A).attentes[0], { id: null, empreinte: undefined, repondable: false });
      await aller(B, false);
      sorties.premiere = dire().demande;
      await aller(A, false);
      sorties.champs = window.document.querySelectorAll('.demande input, .demande textarea').length;
    },
    franc: async () => { conv(B).attentes[0].parties = [{ nom: '', texte: 'echo a\u202e<b>x</b>\u200b' }]; await aller(B); sorties.html = $('.demande pre').innerHTML; }
  })[parcours]();
  return { envois, ...sorties, fin: dire() };
});
