// Voir ce que fait l'agent, lire un sous-agent, et l'arrêter depuis la place d'Envoyer (page_faux.cjs).
const path = require('path'), { finir, horloge, ouvrir, rendre, souffle } = require('./page_faux.cjs'), projet = require('./page_donnees.cjs');
const page = path.resolve(process.argv[2]), parcours = process.argv[3], B = `tache/${projet.B}`;
const { donnees, reponses: vues } = projet.activite(), appels = [];
const conv = vues[`/__versions/conversation/${projet.B}`], etat = { reponse: { etat: 'agent' }, code: 200 };
const repondre = (url, opts) => {
  if (url.endsWith('/donnees')) return rendre(donnees);
  if (opts && opts.method === 'POST') { appels.push([url.split('/').pop(), JSON.parse(opts.body)]); return url.endsWith('/interrompre') ? rendre(etat.reponse, etat.code) : rendre({ etat: 'envoye', t: Date.now() / 1000 }); }
  if (url.includes('/actions/')) { appels.push(['actions', url.split('/actions/')[1]]); if (etat.tenir) return new Promise((ok) => { etat.tenir = () => ok(rendre(vues[url])); }); }
  return vues[url] ? rendre(vues[url]) : null;
};

finir(async () => {
  const avancer = horloge();
  const { window, $, clic, ecrire, module } = await ouvrir(page, repondre), { openBranch } = await module('fiche'), { loadConv } = await module('conversation');
  const nu = (s) => ($(s) ? $(s).textContent.replace(/\s+/g, ' ').trim() : null), tous = (s) => [...window.document.querySelectorAll(s)].map((x) => x.textContent.replace(/\s+/g, ' ').trim()), sorties = {};
  const bouton = () => $('#c-send').getAttribute('aria-label'), aller = async (attente = 0) => { openBranch(B, 'conversation'); do await souffle(20); while (!$('#sheet-root').classList.contains('open')); avancer(attente); };
  await ({
    vivant: async () => {
      sorties.carte = tous('#encours .chip').filter((x) => x.includes('sous-agent'));
      await aller();
      Object.assign(sorties, { travail: nu('.travail'), vifs: tous('.annexes .sous-agent'), reponse: nu('.bulle.reponse') });
      sorties.lots = tous('.lot > summary');
      await clic('.travail');
      await souffle(20);
      sorties.actions = tous('.conv > .faites > *');
      await loadConv(); // relue toutes les 3 s : la liste ouverte suit
      await souffle(20);
      sorties.ouverte = !!$('.faites');
    },
    lot: async () => { // ouvert, il le reste quand la page se relit ; sa ligne ouvre la conversation, sauf quand elle ne se garde plus
      await aller();
      sorties.plies = window.document.querySelectorAll('.lot[open]').length;
      $('.lot').setAttribute('open', '');
      conv.actions_en_cours += 1;
      await loadConv();
      Object.assign(sorties, { ouverts: tous('.lot[open] > summary'), confies: tous('.lot[open] .sous-agent'), conclusion: $('.lot[open] .md').innerHTML, ouvrent: [...window.document.querySelectorAll('.lot[open] [data-sous-agent]')].map((x) => x.dataset.sousAgent) });
    },
    avancement: async () => { // l'étape d'abord ; sans elle, l'action et ce qu'il en a dit, sauf si son message vient de le dire
      await aller();
      sorties.redit = nu('.travail');
      conv.messages[conv.messages.length - 1].texte += ` ${'Le détail suit. '.repeat(20)}`;
      await loadConv();
      sorties.pourquoi = [nu('.travail b'), nu('.travail .pourquoi')];
      conv.avancee = { texte: "Corriger l'ordre du tri", rang: 2, total: 5 };
      await loadConv();
      sorties.etape = [nu('.travail b'), nu('.travail small'), nu('.travail .pourquoi')];
      conv.avancee = { texte: "Corriger l'ordre du tri" };
      await loadConv();
      sorties.sans_rang = nu('.travail small');
      Object.assign(conv, { avancee: null, pourquoi: null, action: null, lot: [], sous_agents: [], fonds: [] }); // un programme qui ne dit rien : rien ne se devine
      for (const m of conv.messages) delete m.lot;
      await loadConv();
      sorties.muet = [nu('.travail b'), nu('.travail .pourquoi'), tous('.lot').length, tous('.annexes .sous-agent').length];
    },
    sous_agent: async () => {
      await aller();
      await clic('[data-sous-agent="a11"]');
      await souffle(20);
      Object.assign(sorties, { tete: nu('.tete-sous'), consigne: nu('.bulle.consigne'), travail: nu('.travail'), efface: $('.sheet').classList.contains('sous') });
      await clic('.tete-sous button');
      await souffle(20);
      sorties.retour = [nu('.tete-sous'), $('.sheet').classList.contains('sous'), !!$('.bulle.reponse')];
    },
    bouton: async () => {
      await aller();
      sorties.etats = [bouton()];
      ecrire('#c-msg', 'Et sur tablette ?');
      sorties.etats.push(bouton());
      ecrire('#c-msg', '');
      sorties.etats.push(bouton());
      conv.etat = 'attend';
      await loadConv();
      sorties.etats.push(bouton());
      Object.assign(conv, { etat: 'travaille', joignable: false }); // ouverte depuis l'app Claude : la page ne peut pas la joindre
      await loadConv();
      sorties.etats.push(bouton());
    },
    arreter: async () => { await aller(900); conv.etat = 'attend'; await clic('#c-send'); await souffle(20); sorties.apres = bouton(); },
    double_toucher: async () => { await aller(); await clic('#c-send'); },
    entree: async () => { await aller(900); $('#c-msg').dispatchEvent(new window.KeyboardEvent('keydown', { key: 'Enter', metaKey: true, bubbles: true })); await souffle(20); },
    rendu: async () => {
      await aller();
      ecrire('#c-msg', 'Plus vite encore');
      await clic('#c-send');
      conv.messages.push({ id: 'm9', qui: 'moi', t: Date.now() / 1000, texte: 'Plus vite encore', actions: 0 });
      await loadConv();
      avancer(900);
      etat.reponse = { etat: 'message' };
      conv.etat = 'attend';
      await clic('#c-send');
      await souffle(20);
      sorties.apres = bouton();
    },
    cite: async () => { // un point cité, sans un mot, arrêté aussitôt : c'est lui qui doit revenir
      const b = donnees.branches.find((x) => x.nom === B);
      Object.assign(b.pr, { etat: 'OPEN', relecture: { a_jour: true, remarques: [{ id: 'R1', gravite: 'majeur', titre: "L'ordre saute", ou: 'tri.ts:12' }] } });
      await (await module('reseau')).tick();
      await aller();
      (await module('fiche')).F.cites.add('R1');
      (await module('saisie')).renderComposer(b);
      sorties.avant = tous('#c-haut .cites b');
      await clic('#c-send');
      const parti = appels.at(-1)[1].message;
      conv.messages.push({ id: 'm9', qui: 'moi', t: Date.now() / 1000, texte: parti, actions: 0 });
      await loadConv();
      sorties.pendant = tous('#c-haut .cites b');
      avancer(900);
      etat.reponse = { etat: 'message' };
      conv.etat = 'attend';
      await clic('#c-send');
      await souffle(20);
      sorties.apres = tous('#c-haut .cites b');
    },
    reprise: async () => { // reprise à l'instant : le projet la dit encore arrêtée, la conversation relue sait qu'elle travaille
      const b = donnees.branches.find((x) => x.nom === B);
      b.tache.session = false;
      Object.assign(b.tache.conversation, { etat: 'arretee', joignable: false });
      await (await module('reseau')).tick();
      await aller();
      sorties.etats = [bouton()];
    },
    autre_onglet: async () => {
      await aller();
      etat.tenir = true;
      await clic('.travail');
      await clic('#sheet-tabs [data-onglet="details"]');
      const vu = $('#sheet-body').innerHTML;
      etat.tenir();
      await souffle(30);
      Object.assign(sorties, { details: vu.includes('fullsha') && $('#sheet-body').innerHTML === vu, pied: $('#sheet-foot').innerHTML });
      const b = donnees.branches.find((x) => x.nom === B);
      (await module('saisie')).renderComposer(b); // un envoi, une réponse, un fichier rangé reviennent aussi plus tard
      (await module('conversation')).renderConv();
      sorties.encore = $('#sheet-body').innerHTML === vu && $('#sheet-foot').innerHTML === '';
    },
    refus: async () => { Object.assign(etat, { code: 409, reponse: { erreur: "l'agent ne travaille plus" } }); await aller(900); await clic('#c-send'); await souffle(20); }
  })[parcours]();
  return { appels, ...sorties, saisie: $('#c-msg') && $('#c-msg').value, toast: nu('#toast'), erreur: $('#sheet-err').hidden ? '' : nu('#sheet-err span') };
});
