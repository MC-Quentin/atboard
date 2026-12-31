// L'explorateur : les fichiers d'une branche, un dossier à la fois, ce qu'il y a autour d'un fichier, et les composants avec leurs liens
// (atboard/impact/explorer.py). En lecture seule. Noms et contenus viennent du dépôt : tout passe par `esc`, `franc` ou `colorer`.
import { lienDe } from './adresse.js';
import { CACHES, franc } from './attente.js';
import { $, esc, num, toast } from './base.js';
import { branchByName, canWrite, proprio, suivies } from './branches.js';
import { ouvrirNeuf } from './brouillons.js';
import { colorer } from './couleurs.js';
import { D } from './etat.js';
import { openBranch, openSheet } from './fiche.js';
import { ICON } from './icones.js';
import { SUPPOSE, VOISINS, ditDe, ensemble, sur, voisinage } from './liens.js';
import { commitHtml, ouvrirMemoire } from './memoire.js';
import { attendre } from './parametres.js';
import { aller, garderPlace, refaire, remplacer } from './parcours.js';
import { BRANCHE, PROJET } from './reglages.js';
import { api } from './reseau.js';
import { drafts, ecrireDans } from './saisie.js';
import { plural, poids, titleOf } from './textes.js';
import { chantierPour } from './chantiers.js'; // en dernier : les modules s'importent en rond

const PAUSE = 2000, FRAPPE = 250; // ms avant de redemander ce qui se prépare ; après la dernière lettre d'une recherche
const LIGNES = 1500; // montrées d'un coup : au-delà, un téléphone peine
const GARDES = 40; // réponses gardées, le temps de revenir sur ses pas
let E = { branche: '', commit: '' }; // la version regardée : la branche demandée, et son commit dès que le service l'a dit
let ouvert = null, dossier = null, tour = 0; // ce qui est à l'écran, un fichier ou un dossier ; la dernière chose demandée
let demande = '', trouve = null, frappe = null; // la recherche
const lus = new Map();

const vue = () => ($('#sheet-root').hidden ? null : $('#explorer-vue'));
const nomDe = (composant) => (composant ? franc(composant) : 'Racine du dépôt');
const geste = (quoi, dit = {}) => ` data-explorer="${quoi}"${Object.entries(dit).map(([k, v]) => ` data-${k}="${esc(v)}"`).join('')}`;
const bloc = (titre, combien, corps) => `<section class="bloc"><h4>${titre}${combien === '' ? '' : `<small>${num(combien)}</small>`}</h4>${corps}</section>`;
const liste = (lignes) => `<ul class="tou-liste">${lignes.map((x) => `<li>${x}</li>`).join('')}</ul>`;
const vide = (mot) => `<p class="empty">${mot}</p>`;
const GESTES_DITS = { ajoute: '<span class="chip ok">ajouté</span>', change: '<span class="chip acc">changé</span>', retire: '<span class="chip wait">retiré</span>' };

// ── Demander ──────────────────────────────────────────────────────────────────

// La réponse, { erreur } si elle n'en est pas une, ou null : l'écran montre autre chose depuis.
async function lire(quoi, dit = {}) {
  const n = tour, tout = { ...(E.commit ? { tete: E.commit } : { branche: E.branche }), ...dit };
  const route = `explorateur/${quoi}?${Object.entries(tout).filter(([, v]) => v).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&')}`;
  if (lus.has(route)) return lus.get(route);
  let r;
  do {
    if (r) await new Promise((suite) => { setTimeout(suite, PAUSE); }); // 202 : pas encore prêt
    if (n !== tour || !vue()) return null;
    r = await api(route).catch(() => null);
  } while (r && r.status === 202);
  if (n !== tour || !vue()) return null;
  if (!r || !r.ok) return { erreur: r && r.status === 404 ? "Ce n'est pas dans cette version" : (r && r.body.erreur) || 'Service injoignable' };
  E.commit ||= r.body.commit || ''; // tout l'écran parle désormais de ce commit
  if (!dit.montrer) lus.set(route, r.body);
  if (lus.size > GARDES) lus.delete(lus.keys().next().value);
  return r.body;
}
const illisible = (r) => `${vide(esc(r.erreur))}<div class="actions"><button class="btn sec"${geste('refaire')}>Réessayer</button></div>`;

// ── Les vues ──────────────────────────────────────────────────────────────────

function ouvrirVue(petit, titre, corps, gestes = '') {
  openSheet(`<div class="kicker">${petit}</div><h3 id="sheet-title">${titre}</h3>`, `<div id="explorer-vue">${corps}</div>`);
  $('.sheet').classList.add('large'); // la même hauteur d'une vue à l'autre
  $('#sheet-foot').innerHTML = gestes && `<div class="actions">${gestes}</div>`;
}
const onglets = (cle, noms, choisi) => { $('#sheet-tabs').innerHTML = `<div class="seg" role="group" aria-label="Vues">${Object.entries(noms).map(([k, nom]) => `<button aria-pressed="${k === choisi}"${geste(cle, { vue: k })}>${nom}</button>`).join('')}</div>`; };

// Une étape du chemin (parcours.js) garde sa version : « Retour » rend la vue d'avant, à la branche et au commit d'alors.
function voir(montrer, adresse, geste_ = aller) {
  const version = E;
  return geste_(() => { E = version; tour++; ouvert = dossier = null; return montrer(); }, lienDe('explorateur', adresse));
}
const adresseDe = (chemin) => (E.branche || chemin ? `${E.branche}:${chemin}` : '');

// ── Les fichiers ──────────────────────────────────────────────────────────────

const VUES = { fichiers: 'Fichiers', composants: 'Composants' };
const nomDeBranche = (nom) => { const b = nom && branchByName(nom); return b ? titleOf(b) : nom || BRANCHE; };

function choixHtml() { // la branche principale, puis celles qui ont une tâche ou une PR
  const siennes = D.branches.filter((b) => b.tete && (b.tache || b.pr)).map((b) => b.nom);
  return `<select id="ex-branche" aria-label="Version regardée">${['', ...new Set([...siennes, E.branche].filter(Boolean))].map((nom) => `<option value="${esc(nom)}"${nom === E.branche ? ' selected' : ''}>${esc(nomDeBranche(nom))}</option>`).join('')}</select>`;
}

function ligneHtml(chemin, plus = '', dit = {}) { // un fichier, son dossier dessous ; un dossier entier s'ouvre comme un dossier
  const coupe = chemin.lastIndexOf('/', chemin.length - 2) + 1;
  return `<button class="tou-ligne"${geste(chemin.endsWith('/') ? 'dossier' : 'fichier', { chemin, ...dit })}><b>${franc(chemin.slice(coupe))}</b>${coupe ? `<small>${franc(chemin.slice(0, coupe))}</small>` : ''}${plus}</button>`;
}

function filHtml(chemin) { // où l'on est, chaque étage se touche
  const etages = chemin ? chemin.split('/') : [];
  return `<nav class="ex-fil" aria-label="Dossier">${['', ...etages].map((nom, i) => (i === etages.length ? `<b>${i ? franc(nom) : 'Racine'}</b>` : `<button${geste('dossier', { chemin: etages.slice(0, i).join('/') })}>${i ? franc(nom) : 'Racine'}</button>`)).join('<i>/</i>')}</nav>`;
}

function dossierHtml(d) {
  const ou = d.chemin ? `${d.chemin}/` : '', n = num(d.changes_total);
  const rang = (icone, nom, dit, attributs) => `<button class="ex-rang"${attributs}>${icone}<span>${franc(nom)}</span>${dit}</button>`;
  const dossiers = d.dossiers.map((x) => rang(ICON.dossier, x.nom, `${x.touches ? `<span class="chip acc">${num(x.touches)}</span>` : ''}<small>${num(x.fichiers)}</small>`, geste('dossier', { chemin: ou + x.nom })));
  const fichiers = d.fichiers.map((x) => rang(ICON.fichier, x.nom, x.ailleurs ? '<small>lien</small>' : GESTES_DITS[x.geste] || '', geste('fichier', { chemin: ou + x.nom })));
  const changes = n ? `<details class="tou-pli"${n <= 12 ? ' open' : ''}><summary><span class="grow"><b>Ce que cette branche change</b><small>${plural(n, 'fichier')}</small></span></summary><div>${liste(d.changes.map((x) => ligneHtml(x.chemin, GESTES_DITS[x.geste], { volet: 'change' })))}${n > d.changes.length ? `<p class="note">Et ${plural(n - d.changes.length, 'fichier')} de plus : ils sont marqués dans les dossiers.</p>` : ''}</div></details>` : '';
  return `${changes}${filHtml(d.chemin)}<ul class="ex-liste">${[...dossiers, ...fichiers].map((x) => `<li>${x}</li>`).join('')}</ul>${dossiers.length + fichiers.length ? '' : vide('Dossier vide')}
    ${d.de_plus ? `<p class="note">Et ${num(d.de_plus)} de plus : cherche par le nom.</p>` : ''}<p class="note">${plural(num(d.total), 'fichier')} dans cette version, <code>${esc(d.commit.slice(0, 7))}</code></p>`;
}

function trouvesHtml(r) {
  return r.resultats.length ? liste(r.resultats.map((c) => ligneHtml(c))) + (r.total > r.resultats.length ? `<p class="note">${plural(r.total - r.resultats.length, 'autre')} : précise ta recherche.</p>` : '') : vide('Aucun fichier de ce nom');
}

async function montrerDossier(chemin) {
  ouvrirVue(esc(PROJET), 'Explorateur', `<div class="ex-outils">${choixHtml()}<div class="search"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
    <input id="ex-q" type="search" placeholder="Nom d'un fichier" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="search" aria-label="Chercher un fichier par son nom" value="${esc(demande)}"></div></div><div id="ex-liste">${attendre('Lecture du dépôt')}</div>`);
  onglets('accueil', VUES, 'fichiers');
  const d = await lire('dossier', { chemin });
  if (!d) return;
  dossier = d;
  dessinerListe();
  if (demande.trim() && (!trouve || trouve.erreur)) await chercher();
}

function dessinerListe() {
  const ou = $('#ex-liste'), d = dossier;
  if (!ou || !d) return;
  ou.innerHTML = demande.trim() ? (!trouve ? attendre('Recherche') : trouve.erreur ? illisible(trouve) : trouvesHtml(trouve)) : d.erreur ? illisible(d) : dossierHtml(d);
}

async function chercher() {
  const mot = demande.trim();
  if (!mot || !$('#ex-liste')) return;
  const r = await lire('recherche', { mot });
  if (!r || mot !== demande.trim()) return; // une autre recherche est partie depuis
  trouve = r;
  dessinerListe();
}

// ── Un fichier ────────────────────────────────────────────────────────────────

const PROSE = /\.(?:md|markdown|txt|rst|adoc)$/i; // se lit comme un texte : les lignes y passent à la ligne
const FERMES = {
  binaire: (x) => `Fichier binaire (${poids(x.octets)}) : il ne s'ouvre pas ici`,
  gros: (x) => `Très gros fichier (${poids(x.octets)}) : il ne s'ouvre pas ici`,
  ailleurs: () => 'Un lien ou un sous-module : il ne s\'ouvre pas ici',
  parti: () => 'Cette branche retire ce fichier : « Changé » montre ce qu\'il disait'
};
const secretHtml = (dit) => `<section class="tou-doute"><b>Ce fichier a l'air de porter un secret</b>${dit} Rien ne s'affiche sans ton accord : regarde qui voit ton écran.<div class="actions"><button class="btn sec"${geste('montrer')}>Afficher quand même</button></div></section>`;

function texteHtml(x, v) {
  if (x.etat === 'secret') return secretHtml(`${esc(x.quoi[0].toUpperCase() + x.quoi.slice(1))}${x.ligne ? `, ligne ${num(x.ligne)}` : ''}.`);
  if (x.etat !== 'texte') return vide(FERMES[x.etat](x));
  if (!x.texte) return vide('Fichier vide');
  const lignes = x.texte.replace(/\n$/, '').split('\n'), montrees = lignes.slice(0, v.lignes), prose = PROSE.test(x.chemin), reste = lignes.length - montrees.length;
  return `${x.rognees ? `<p class="note">${x.rognees > 1 ? `${num(x.rognees)} lignes très longues sont coupées` : 'Une ligne très longue est coupée'}.</p>` : ''}
    <div class="ex-code${prose ? ' prose' : ''}">${prose ? '' : `<pre class="ex-nums" aria-hidden="true">${montrees.map((_, i) => i + 1).join('\n')}</pre>`}<pre class="ex-texte" tabindex="0">${colorer(montrees.join('\n'), x.chemin)}</pre></div>
    ${reste > 0 ? `<div class="actions"><button class="btn sec"${geste('suite')}>Voir la suite (${plural(reste, 'ligne')})</button></div>` : ''}`;
}

function changeHtml(x) {
  const c = x.change;
  if (c.etat === 'secret') return secretHtml('Ce qui y change aussi.');
  if (c.etat !== 'texte') return vide('Ce changement ne se montre pas : le fichier est binaire, ou très gros');
  const ligne = ([signe, texte]) => (signe === '@' ? '<hr>' : signe === '+' ? `<ins>${franc(texte) || ' '}</ins>` : signe === '-' ? `<del>${franc(texte) || ' '}</del>` : `<span>${franc(texte) || ' '}</span>`);
  return `<div class="chips">${GESTES_DITS[c.geste]}</div>${c.lignes.length ? `<div class="mem-diff ex-diff">${c.lignes.map(ligne).join('')}</div>` : vide('Seuls ses droits ou sa fin de ligne changent')}${c.coupe ? '<p class="note">La suite est trop longue pour être montrée ici.</p>' : ''}`;
}

function noeuds(l, total) { // peu de voisins : chacun ; beaucoup : leurs composants
  if (total <= VOISINS) return l.map((x) => [x, x.chemin.split('/').filter(Boolean)]).map(([x, etages]) => ({ id: x.chemin, nom: franc(etages.at(-1)), sous: franc(etages.slice(0, -1).join('/')), dit: x.chemin, doute: !sur(x.genre), geste: geste(x.chemin.endsWith('/') ? 'dossier' : 'fichier', { chemin: x.chemin }) }));
  const par = new Map();
  for (const x of l) par.set(x.composant, [...(par.get(x.composant) || []), x]);
  return [...par].map(([nom, siens]) => ({ id: nom, nom: nomDe(nom), sous: plural(siens.length, 'fichier'), dit: nom, doute: siens.every((x) => !sur(x.genre)), geste: geste('composant', { nom }) }));
}

function liensHtml(x) {
  const lien = (l) => ligneHtml(l.chemin, ditDe(l) ? `<em>${sur(l.genre) ? '' : `${SUPPOSE} `}${ditDe(l)}</em>` : '');
  const un = (titre, l, total, rien) => bloc(titre, total, l.length ? liste(l.map(lien)) + (total > l.length ? `<p class="note">Et ${plural(total - l.length, 'fichier')} de plus.</p>` : '') : vide(rien));
  const muet = x.langue && !x.lue, dit = muet ? `${esc(x.langue)} ne se lit pas ici, ou ce fichier est trop long : ce qu'il utilise n'est pas connu.` : x.calcule ? 'Il charge aussi du code par un nom calculé, impossible à suivre.' : '';
  return `<div class="chips"><button class="chip"${geste('composant', { nom: x.composant })}>${nomDe(x.composant)}</button>${[x.langue, x.test && 'test'].filter(Boolean).map((c) => `<span class="chip">${esc(c)}</span>`).join('')}</div>
    ${voisinage({ nom: franc(x.chemin.split('/').pop()) }, noeuds(x.utilise_par, x.utilise_par_total), noeuds(x.utilise, x.utilise_total))}${dit ? `<p class="note">${dit}</p>` : ''}
    ${un('Utilisé par', x.utilise_par, x.utilise_par_total, 'Aucun import lu ne mène à ce fichier')}${muet ? '' : un('Utilise', x.utilise, x.utilise_total, 'Aucun autre fichier du dépôt')}
    ${x.notes.length ? bloc('Notes qui le citent', x.notes.length, liste(x.notes.map((n) => `<button class="tou-ligne"${geste('note', { chemin: n.chemin })}><b>${esc(n.titre)}</b><small>${franc(n.chemin)}</small>${n.statut === 'caduc' ? '<span class="chip">caduque</span>' : ''}</button>`))) : ''}`;
}

const VOLETS = {
  texte: ['Texte', 'fichier', texteHtml], change: ['Changé', 'fichier', changeHtml], liens: ['Liens', 'liens', liensHtml],
  histoire: ['Commits', 'histoire', (x) => (x.commits.length ? `<ul class="mem-histoire">${x.commits.map((c) => commitHtml(c)).join('')}</ul>` : vide('Aucun commit'))]
};

async function montrerFichier(v) { // v : { chemin, volet, lignes, montrer }, gardé avec l'étape
  ouvert = v;
  const nom = v.chemin.split('/').pop(), dossier = v.chemin.slice(0, -nom.length - 1);
  ouvrirVue(dossier ? franc(dossier) : 'Racine du dépôt', franc(nom), attendre('Lecture du fichier'), `<button class="btn sec"${geste('tache')}>Créer une tâche</button><button class="btn long"${geste('conversation')}>Ajouter à la conversation</button>`);
  const x = await lire('fichier', { chemin: v.chemin, montrer: v.montrer });
  if (!x) return;
  if (x.erreur) { vue().innerHTML = illisible(x); return; }
  if (!x.change && v.volet === 'change') v.volet = 'texte';
  v.volet ||= x.etat === 'parti' ? 'change' : 'texte';
  onglets('volet', Object.fromEntries(Object.entries(VOLETS).filter(([k]) => (k !== 'change' || x.change) && (k !== 'liens' || !['parti', 'ailleurs'].includes(x.etat)) && (k !== 'histoire' || x.etat !== 'ailleurs')).map(([k, [mot]]) => [k, mot])), v.volet);
  const [, quoi, html] = VOLETS[v.volet];
  if (quoi !== 'fichier') vue().innerHTML = attendre(quoi === 'liens' ? 'Lecture des liens' : 'Lecture de l\'histoire');
  const r = quoi === 'fichier' ? x : await lire(quoi, { chemin: v.chemin });
  if (!r) return;
  const github = D.depot && x.etat !== 'parti' ? `<a href="${esc(`${D.depot}/blob/${E.commit}/${v.chemin.split('/').map(encodeURIComponent).join('/')}`)}" target="_blank" rel="noopener">GitHub ${ICON.ext}</a>` : '';
  vue().innerHTML = `${r.erreur ? illisible(r) : html(r, v)}<div class="fullsha">${franc(v.chemin)}</div>${github ? `<p class="note ex-github">${github}</p>` : ''}`;
}
const fichier = (chemin, volet = '') => { const v = { chemin, volet, lignes: LIGNES, montrer: '' }; return voir(() => montrerFichier(v), adresseDe(chemin)); };

// ── Les composants ────────────────────────────────────────────────────────────

const liensDits = (l) => [num(l.surs) && plural(num(l.surs), 'lien'), num(l.supposes) && plural(num(l.supposes), 'supposé')].filter(Boolean).join(' · ');
const nonLus = (r) => (r.non_lus.length ? `<p class="note">Pas lu : ${r.non_lus.map(([langue, n]) => `${esc(langue)} (${num(n)})`).join(', ')}. Un lien qui y passe ne se voit pas ici.</p>` : '') + (r.coupe ? '<p class="note">Ce dépôt est trop gros pour être lu en entier : des liens manquent.</p>' : '');

function composantsHtml(r) {
  const compte = (cle, nom) => r.liens.filter((l) => l[cle] === nom).length;
  const dit = (x) => [plural(num(x.fichiers), 'fichier'), x.langue && esc(x.langue), compte('de', x.nom) && `en utilise ${compte('de', x.nom)}`, compte('vers', x.nom) && `utilisé par ${compte('vers', x.nom)}`].filter(Boolean).join(' · ');
  const rangs = r.composants.map((x) => `<button class="tou-ligne"${geste('composant', { nom: x.nom })}><b>${nomDe(x.nom)}</b>${x.touches ? `<span class="chip acc">${num(x.touches)}</span>` : ''}<em>${dit(x)}</em></button>`);
  return `${ensemble(r.composants.map((x) => ({ id: x.nom, nom: x.nom ? franc(x.nom.split('/').pop()) : 'Racine', sous: plural(num(x.fichiers), 'fichier'), dit: x.nom, geste: geste('composant', { nom: x.nom }) })), r.liens) || '<p class="note">Aucun lien lu entre deux composants.</p>'}
    ${bloc('Tous', r.total, liste(rangs))}${r.total > r.composants.length ? `<p class="note">Et ${plural(r.total - r.composants.length, 'autre')}, moins reliés.</p>` : ''}${nonLus(r)}`;
}

async function montrerComposants() {
  ouvrirVue(esc(PROJET), 'Explorateur', `<div class="ex-outils">${choixHtml()}</div><div id="ex-ensemble">${attendre('Lecture des liens de tout le dépôt')}</div>`);
  onglets('accueil', VUES, 'composants');
  const r = await lire('composants');
  if (r) $('#ex-ensemble').innerHTML = r.erreur ? illisible(r) : composantsHtml(r);
}

async function montrerComposant(nom) {
  ouvrirVue('Composant', nomDe(nom), attendre('Lecture des liens'));
  const r = await lire('composants');
  if (!r) return;
  const x = !r.erreur && r.composants.find((y) => y.nom === nom);
  if (!x) { vue().innerHTML = r.erreur ? illisible(r) : vide('Ce composant n\'est pas parmi les plus reliés'); return; }
  const noeud = (l, autre) => ({ id: autre, nom: autre ? franc(autre.split('/').pop()) : 'Racine', sous: liensDits(l), dit: autre, doute: !num(l.surs), geste: geste('composant', { nom: autre }) });
  const forts = (l) => l.sort((a, b) => num(b.surs) - num(a.surs) || num(b.supposes) - num(a.supposes));
  const par = forts(r.liens.filter((l) => l.vers === nom)), siens = forts(r.liens.filter((l) => l.de === nom));
  const rang = (l, autre) => `<button class="tou-ligne"${geste('entre', { de: l.de, vers: l.vers })}><b>${nomDe(autre)}</b><em>${liensDits(l)}</em></button>`;
  vue().innerHTML = `<div class="chips">${[x.paquet !== nom && x.paquet, x.langue, plural(num(x.fichiers), 'fichier')].filter(Boolean).map((c) => `<span class="chip">${esc(c)}</span>`).join('')}${x.touches ? `<span class="chip acc">${num(x.touches)} dans cette branche</span>` : ''}</div>
    ${voisinage({ nom: nom ? franc(nom.split('/').pop()) : 'Racine' }, par.map((l) => noeud(l, l.de)), siens.map((l) => noeud(l, l.vers)))}
    ${bloc('Utilisé par', par.length, par.length ? liste(par.map((l) => rang(l, l.de))) : vide('Aucun autre composant ne s\'en sert'))}${bloc('Utilise', siens.length, siens.length ? liste(siens.map((l) => rang(l, l.vers))) : vide('Aucun autre composant'))}${nonLus(r)}`;
  if (x.dossier || !nom) $('#sheet-foot').innerHTML = `<div class="actions"><button class="btn sec"${geste('dossier', { chemin: x.dossier })}>Ses fichiers</button></div>`;
}

async function montrerEntre(de, vers) {
  ouvrirVue(`${nomDe(de)} utilise`, nomDe(vers), attendre('Lecture des liens'));
  const r = await lire('entre', { de, vers });
  if (!r) return;
  vue().innerHTML = r.erreur ? illisible(r) : bloc('Par ces fichiers', r.total, liste(r.liens.map((l) => ligneHtml(l.de, `<em>${sur(l.genre) ? '' : `${SUPPOSE} `}utilise ${franc(l.vers)}${ditDe(l) ? `, ${ditDe(l)}` : ''}</em>`))) + (r.total > r.liens.length ? `<p class="note">Et ${plural(r.total - r.liens.length, 'autre')}.</p>` : ''));
}

// ── D'un fichier à un agent : rien ne part, la saisie est seulement préparée ──

function sujet(chemin, cible = '') { // un nom de fichier peut porter n'importe quoi : rien n'en sort de ses guillemets
  const net = chemin.replace(CACHES, '').replace(/\s+/g, ' '), nom = net.includes('`') ? `« ${net} »` : `\`${net}\``;
  return `À propos de ${nom}${E.branche && E.branche !== cible ? `, sur la branche \`${E.branche}\`` : ''} : `;
}

function ajouter(nom, chemin) {
  const deja = (drafts[nom] || '').trimEnd();
  openBranch(nom, 'conversation');
  ecrireDans(deja ? `${deja}\n\n${sujet(chemin, nom)}` : sujet(chemin, nom));
}

function choisirConversation(chemin) {
  const siennes = suivies().filter(canWrite); // les discussions aussi : elles lisent ce fichier
  if (siennes.some((b) => b.nom === E.branche)) return ajouter(E.branche, chemin);
  if (!siennes.length) return toast('Aucune conversation ouverte : crée une tâche');
  return voir(() => ouvrirVue(franc(chemin), 'À quelle conversation ?', `<p class="note">Son nom s'ajoute à ce que tu écris. Rien ne part tout seul.</p>${liste(siennes.map((b) => `<button class="tou-ligne"${geste('confier', { nom: b.nom, chemin })}><b>${esc(titleOf(b))}</b><small>${esc(b.nom)}</small></button>`))}`));
}

// ── Les gestes ────────────────────────────────────────────────────────────────

function partir(branche, tete = '') {
  E = { branche: branche === BRANCHE ? '' : branche, commit: tete };
  [demande, trouve] = ['', null];
  lus.clear();
}

const voirDossier = (chemin, comment) => voir(() => montrerDossier(chemin), adresseDe(chemin && `${chemin}/`), comment);
const voirComposants = (comment) => voir(montrerComposants, `composants${E.branche && `@${E.branche}`}`, comment);
const racine = (composants, comment) => (composants ? voirComposants(comment) : voirDossier('', comment));

export function ouvrirExplorateur(adresse = '') { // « branche:fichier », « branche:dossier/», « composants », « composants@branche » ; vide : la racine
  const [, tous, une] = /^(composants)(?:@([^]*))?$/.exec(adresse) || [], [, branche = '', chemin = ''] = /^([^:]*):([^]*)$/.exec(adresse) || [];
  partir(une || branche);
  return tous || !chemin ? racine(tous) : chemin.endsWith('/') ? voirDossier(chemin.slice(0, -1)) : fichier(chemin);
}

// Depuis le détail d'une PR (impact.js) ou une note (memoire.js) : ce fichier, ou ce dossier, à cette version.
export function ouvrirFichier({ branche = '', tete, chemin, dossier }) {
  partir(branche, tete);
  return dossier ? voirDossier(chemin) : fichier(chemin);
}

const GESTES = {
  ouvrir: ({ branche = '', vue: quoi }) => { if (!proprio()) return undefined; partir(branche); return racine(quoi === 'composants'); },
  accueil: ({ vue: quoi }) => racine(quoi === 'composants', remplacer),
  dossier: ({ chemin }) => { demande = ''; trouve = null; return voirDossier(chemin.replace(/\/$/, '')); },
  fichier: ({ chemin, volet }) => fichier(chemin, volet),
  volet: ({ vue: quoi }) => { ouvert.volet = quoi; return refaire(); },
  montrer: () => { ouvert.montrer = '1'; return refaire(); },
  suite: () => { ouvert.lignes += LIGNES; return garderPlace(); },
  composant: ({ nom }) => voir(() => montrerComposant(nom), 'composants'),
  entre: ({ de, vers }) => voir(() => montrerEntre(de, vers), 'composants'),
  note: ({ chemin }) => ouvrirMemoire(chemin),
  conversation: () => choisirConversation(ouvert.chemin),
  confier: ({ nom, chemin }) => ajouter(nom, chemin),
  tache: () => { toast(ouvrirNeuf(sujet(ouvert.chemin), { chantier: chantierPour(E.branche) }) ? 'Écris ta demande, puis envoie. Ton autre texte est gardé dans Brouillons' : 'Écris ta demande, puis envoie'); },
  refaire: () => refaire()
};
export const gererExplorateur = (el) => GESTES[el.dataset.explorer](el.dataset);

document.addEventListener('input', (e) => {
  if (e.target.id !== 'ex-q') return;
  demande = e.target.value;
  trouve = null;
  clearTimeout(frappe);
  frappe = setTimeout(chercher, FRAPPE);
  dessinerListe();
});
document.addEventListener('change', (e) => { // une autre branche : la même vue, depuis sa racine
  if (e.target.id !== 'ex-branche') return;
  const composants = !!$('#ex-ensemble');
  partir(e.target.value);
  racine(composants, remplacer);
});
