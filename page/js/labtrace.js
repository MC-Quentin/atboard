// Les profils, en tête du Lab : en enregistrer un dans le Chrome d'une machine jumelée (atboard/navigateur/enregistrer.py), en importer un, ouvrir ceux qui
// sont gardés dans Firefox Profiler, servi d'ici (lab/afficheur.py). Cette page ne lit aucun profil elle-même.
import { busy, esc, fail, toast } from './base.js';
import { quand } from './labreleve.js';
import { BRANCHE, CHEZ, COMMANDE, JUMELAGE, PAGE_INSTALLEE, vers } from './reglages.js';
import { api, post } from './reseau.js';

const OCTETS = 24 << 20; // ce que la porte des fichiers joints laisse passer
const VITE = 1000, CALME = 4000; // ms entre deux regards : quelque chose est en route, ou la fenêtre attend
const poids = (n) => `${(n / 1e6).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} Mo`;
let voulue = '', importee = '', avant = '', apres = ''; // les choix de cette fenêtre : la version à enregistrer, celle d'un fichier, les deux profils à comparer
let N = null, tour = null, ennui = ''; // ce que dit le service de l'enregistrement ; null : aucune machine ne peut en faire

// Ce que cet appareil sait faire : Chrome et ses outils n'existent que sur un ordinateur.
function ici() {
  const { userAgent: ua = '', maxTouchPoints: doigts = 0 } = window.navigator;
  const nom = /iPhone/.test(ua) ? 'Un iPhone' : /iPad/.test(ua) || (/Macintosh/.test(ua) && doigts > 1) ? 'Un iPad' : /Android/.test(ua) ? 'Un téléphone' : '';
  return { nom, chrome: !nom && /Chrome\/|Edg\//.test(ua) };
}

// ── Enregistrer ───────────────────────────────────────────────────────────────

const carte = (titre, dit, boutons = '', choix = '') => `<div class="card enregistrer" role="status"><div class="title">${titre}</div><p class="note">${dit}</p>${choix}${boutons && `<div class="actions">${boutons}</div>`}</div>`;
const bouton = (geste, mot, cls = '') => `<button class="btn${cls}" data-lab="enregistrer" data-geste="${geste}">${mot}</button>`;

const ETAPES = {
  prepare: (n) => carte(`${esc(N.version)} se prépare`, `Cette version n'est pas encore ouverte : son aperçu se construit${N.apercu ? ` (${esc(N.apercu)})` : ''}. La fenêtre s'ouvrira seule sur ${n} ; quelques minutes, parfois.`, bouton('arreter', 'Ne plus attendre', ' sec')),
  ouvre: (n) => carte('La fenêtre s\'ouvre', `Sur ${n}, à part de ton navigateur${N.version ? `. Version : ${esc(N.version)}` : ''}.`),
  ouverte: (n) => carte('La fenêtre est ouverte', `Sur ${n}${N.version ? `, version ${esc(N.version)}` : ''} : va à l'endroit à mesurer, puis touche « Commencer ». Ensuite, sers-toi de l'app dans cette fenêtre : une minute au plus.`, `${bouton('commencer', 'Commencer')}${bouton('fermer', 'Fermer la fenêtre', ' sec')}`),
  depart: (n) => carte('L\'enregistrement va partir', `Dès que la fenêtre de Chrome se voit à l'écran de ${n} : amène-la devant les autres.`),
  enregistre: () => carte(`Enregistre : ${Math.round(N.passe)} s sur ${N.duree}`, 'Sers-toi de l\'app dans la fenêtre de Chrome. Tout est noté : chaque fonction, chaque worker, la carte graphique.', bouton('arreter', 'Arrêter')),
  range: () => carte('Le profil arrive', 'La machine l\'envoie : quelques secondes.'),
};

// Le nom d'une version, parmi celles que le service propose ; il en déduit lui-même le commit.
const champ = (id, mot, noms, choisi) => `<div class="champs"><label>${mot}<select id="${id}">${noms.map(([v, dit]) => `<option value="${esc(v)}"${v === choisi ? ' selected' : ''}>${esc(dit)}</option>`).join('')}</select></label></div>`;
const versions = ({ choix }) => (choix ? choix.versions : [BRANCHE]).map((v) => [v, v === BRANCHE ? v : `tâche ${v}`]);
const aImporter = (E, cls, mot) => `${champ('lab-version-import', 'Version de ce fichier', [...versions(E), ['inconnue', 'inconnue']], importee)}${importer(cls, mot)}`;

export function choisir({ id, value }) {
  if (id === 'lab-version') voulue = value;
  else if (id === 'lab-version-import') importee = value;
  else if (id === 'lab-avant') avant = value;
  else if (id === 'lab-apres') apres = value;
  else return false;
  return true;
}

function sansMachine({ nom, chrome }, E) {
  if (nom) return carte('Enregistrer un profil', `${nom} ne peut pas en enregistrer : son navigateur ne dit à personne quelles fonctions tournent. Fais-le dans Chrome, sur un ordinateur. D'ici, la mesure rapide marche, plus bas.`, '<button class="btn sec" data-lab="rapide">Mesure rapide</button>');
  const suite = JUMELAGE || CHEZ || PAGE_INSTALLEE ? '' : '<p class="note">Pour le lancer d\'ici d\'un toucher, jumelle cet ordinateur : « Réglages », « Machines ».</p>';
  return `<div class="card enregistrer"><div class="title">Enregistrer un profil</div><ol class="pas-a-pas"><li>Ouvre l'app ${chrome ? 'dans un onglet' : 'dans Chrome'}, puis ses outils : Cmd+Option+I sur Mac, F12 ailleurs.</li><li>Onglet « Performances » : touche le rond, sers-toi de l'app, touche-le encore.</li><li>La flèche vers le bas enregistre le fichier. Donne-le ici :</li></ol>${aImporter(E, 'btn importer', 'Importer le fichier')}${suite}</div>`;
}

export function enregistrerHtml(E) {
  const moi = ici(), prete = N && N.machines.find((m) => !m.manque), dit = ennui || (N && N.erreur) || '';
  const rate = dit ? `<p class="prudence"><b>Pas enregistré</b> : ${esc(dit)}.</p>` : '', attention = N && N.avertissements && N.avertissements.length ? `<p class="prudence"><b>Attention</b> : ${esc(N.avertissements.join(' ; '))}.</p>` : '';
  if (N && ETAPES[N.etape]) return rate + ETAPES[N.etape](esc(N.machine || (prete && prete.nom) || 'la machine')) + attention;
  if (prete) return `${rate}${attention}${carte('Enregistrer un profil', `L'app s'ouvre dans Chrome sur ${esc(prete.nom)}. Tu t'en sers, et Chrome note chaque fonction.${moi.nom ? ` ${moi.nom} ne peut pas en enregistrer lui-même.` : ''}`, bouton('ouvrir', 'Enregistrer un profil'), E.choix && !E.choix.seule ? champ('lab-version', 'Version', versions(E), voulue) : '')}`;
  const manquent = N ? N.machines.map((m) => `<p class="note">${esc(m.nom)} : ${esc(m.manque)} (« Réglages », « Machines »).</p>`).join('') : '';
  return rate + sansMachine(moi, E) + manquent;
}

// Où en est l'enregistrement ; `change` : la fenêtre du Lab se redessine ; `arrive` : un profil de plus. Ne se redemande que s'il y a de quoi.
export async function suivreEnregistrement(ouverte, change, arrive) {
  clearTimeout(tour);
  if (!JUMELAGE || CHEZ || !ouverte()) return;
  const etape = N && N.etape;
  const r = document.hidden ? null : await api('navigateur/etat').catch(() => null);
  if (r && r.ok) N = r.body;
  if (!ouverte()) return;
  if (r && r.ok) change();
  if (etape === 'range' && N.trace) { toast('Profil enregistré'); arrive(); }
  if (N && N.etape) tour = setTimeout(() => suivreEnregistrement(ouverte, change, arrive), N.etape === 'ouverte' ? CALME : VITE);
}

export async function enregistrer(btn, suivre) {
  ennui = '';
  const r = await busy(btn, 'Un instant', () => post(`navigateur/${btn.dataset.geste}`, btn.dataset.geste === 'ouvrir' ? { version: voulue } : {}).catch(() => null));
  if (r && r.ok) N = r.body;
  else ennui = (r && r.body.erreur) || 'service injoignable';
  return suivre();
}

// ── Ceux qui sont gardés ──────────────────────────────────────────────────────

const importer = (cls, mot) => `<label class="${cls}">${mot}<input type="file" id="lab-trace" accept=".json,.gz"></label>`;
const ligne = (x, peut) => `<li class="profil"><a class="qui" ${peut ? `href="${esc(x.ouvrir)}" target="_blank" rel="noopener"` : ''}><b>${esc(x.nom)}</b><small>${esc([quand(x.t), poids(x.octets)].join(' · '))}</small><small>${esc(x.conditions.join(' · '))}</small>${x.reference ? '<span class="chip acc">référence</span>' : ''}${x.coupee ? '<span class="chip ko">incomplet : sa fin manque</span>' : ''}</a>
  <button class="retirer garder" data-lab="garderTrace" data-id="${esc(x.id)}" data-oui="${x.reference ? '' : '1'}" aria-label="${x.reference ? 'Ne plus garder' : 'Garder'} ${esc(x.nom)}">${x.reference ? 'Ne plus garder' : 'Garder'}</button><button class="retirer" data-lab="effacerTrace" data-id="${esc(x.id)}" aria-label="Effacer ${esc(x.nom)}">Effacer</button></li>`;

// Deux profils dans la vue « compare » de Firefox Profiler : rien n'est dessiné ici.
function comparerHtml(traces) {
  if (traces.length < 2) return '';
  const la = (id) => traces.some((x) => x.id === id), noms = traces.map((x) => [x.id, [x.nom, x.version, quand(x.t)].filter(Boolean).join(' · ')]);
  if (!la(apres)) apres = traces[0].id;
  if (!la(avant) || avant === apres) avant = (traces.find((x) => x.reference && x.id !== apres) || traces.find((x) => x.id !== apres)).id;
  return `<h4>Comparer deux profils</h4>${champ('lab-avant', 'Avant', noms, avant)}${champ('lab-apres', 'Après', noms, apres)}
    <p class="note"><a href="${esc(vers(`/__versions/lab/trace-comparer/${avant}/${apres}`))}" target="_blank" rel="noopener">Ouvrir les deux et leur différence</a>. Par fonction, avec le bruit : <code>${esc(COMMANDE)} lab trace comparer ${esc(avant)} ${esc(apres)}</code></p>`;
}

export function tracesHtml(E) {
  const { traces = [], afficheur = '' } = E;
  const deja = !N || !N.machines.some((m) => !m.manque), petit = ici().nom; // l'import est déjà dans le pas-à-pas
  return `<section class="bloc" id="lab-traces"><h4>Profils</h4>
    ${afficheur ? `<p class="prudence">${esc(afficheur)}.</p>` : ''}
    ${traces.length ? `<ul class="passees">${traces.map((x) => ligne(x, !afficheur)).join('')}</ul><p class="note">Flammes, arbre d'appels, piles dans le temps, marqueurs, fil par fil.${petit ? ' À ouvrir de préférence sur un ordinateur : un profil pèse lourd.' : ''} Les plus anciens s'effacent quand la place manque ; « Garder » l'empêche.</p>${afficheur ? '' : comparerHtml(traces)}` : '<p class="note">Aucun pour l\'instant.</p>'}
    ${deja && !petit && !(N && N.etape) ? '' : aImporter(E, 'importer', 'Importer une trace de Chrome')}
    <p class="note">Pour juger l'outil : <a href="${esc(vers('/__versions/lab/temoin/'))}" target="_blank" rel="noopener">la page témoin</a>, dont les réponses sont connues.</p></section>`;
}

// Une trace se compresse dix fois : d'ici, elle passe.
async function compresser(f) {
  const [a, b] = new Uint8Array(await f.slice(0, 2).arrayBuffer());
  return a === 0x1f && b === 0x8b ? f : new Response(f.stream().pipeThrough(new CompressionStream('gzip'))).blob();
}

// Vrai si elle est arrivée ; sinon, la page a dit pourquoi.
export async function importerTrace(champ) {
  const [f] = champ.files;
  champ.value = '';
  if (!f) return false;
  const place = champ.closest('.importer');
  place.classList.add('occupe');
  const corps = await compresser(f).catch(() => null);
  const r = corps && corps.size <= OCTETS ? await api('joindre/~lab-trace', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream', 'X-atboard-Nom': encodeURIComponent(f.name.slice(0, 60)), 'X-atboard-Version': encodeURIComponent(importee || BRANCHE) }, body: corps }).catch(() => null) : null;
  place.classList.remove('occupe');
  if (r && r.ok) { toast('Profil importé'); return true; }
  fail(`Pas importée : ${!corps ? 'ce fichier ne se lit pas' : corps.size > OCTETS ? `${poids(corps.size)} une fois compressée, 25 au plus : enregistre moins longtemps` : (r && r.body.erreur) || 'service injoignable'}`);
  return false;
}

export async function garderTrace(b, fin) {
  const r = await busy(b, 'Un instant', () => post('lab/trace-reference', { trace: b.dataset.id, retirer: !b.dataset.oui }).catch(() => null));
  return r && r.ok ? fin() : fail(`Pas changé : ${(r && r.body.erreur) || 'service injoignable'}`);
}

export async function effacerTrace(b, fin) {
  if (!b.dataset.sur) { b.dataset.sur = '1'; b.textContent = 'Effacer pour de bon'; return undefined; }
  const r = await busy(b, 'Un instant', () => post('lab/trace-effacer', { trace: b.dataset.id }).catch(() => null));
  return r && r.ok ? fin() : fail('Pas effacé : service injoignable');
}
