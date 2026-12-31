// Où passent les tests d'une PR : GitHub, cette machine, ou une machine associée (atboard/ci/lieux.py). Le choix du projet est dans les
// réglages, celui d'une PR dans sa fiche ; et ce que GitHub a refusé de lancer se dit sur sa carte (atboard/pr/refus.py).
import { poserAjustes } from './ajustes.js';
import { $, busy, esc, fail, num, toast, unfail } from './base.js';
import { ailleurs, branchByName, proprio } from './branches.js';
import { D } from './etat.js';
import { openSheet } from './fiche.js';
import { attendre, ouvrirReglages } from './parametres.js';
import { aller } from './parcours.js';
import { PROJET } from './reglages.js';
import { api, post, schedule } from './reseau.js';
import { dayMonth, dollars, hhmm, plural, rel } from './textes.js';

let lu = null; // les réglages, tels que le service vient de les dire
const nomDe = (id) => (((D && D.tests) || {}).lieux || []).find((x) => x.id === id)?.nom || id;

export const ouDit = (p) => nomDe(p.tests.lieu).replace(/^Cette/, 'cette');
export const refusDit = (p) => (p && p.refus ? `GitHub n'a pas lancé les tests : ${p.refus.raison}` : ailleurs(p) ? p.tests.dit || '' : '');

// Sur la carte d'une PR : GitHub la dit en échec, alors que rien n'a tourné. Personne n'a rien à y corriger.
export function refusHtml(b) {
  const p = b.pr;
  if (!p || p.etat !== 'OPEN' || p.ci !== 'refusee') return '';
  if (ailleurs(p)) return `<div class="ask"><b>Les tests n'ont pas tourné sur ${esc(ouDit(p))}</b>${esc(p.tests.dit || '')}</div>${reglable(p) ? `<div class="actions">${bouton('lancer', p, 'Relancer les tests', 'sec')}</div>` : ''}`;
  const autres = reglable(p) ? D.tests.lieux.filter((x) => x.id !== 'github' && !x.pas_prete) : [];
  return `<div class="ask"><b>GitHub n'a pas lancé les tests</b>${esc(p.refus.raison)}. Le code n'y est pour rien.</div>${autres.length ? `<div class="actions">${
    autres.map((x) => bouton('lancer', p, x.id === 'ici' ? 'Les lancer sur cette machine' : `Les lancer sur ${x.nom}`, 'sec', ` data-lieu="${esc(x.id)}"`)).join('')}</div>` : ''}`;
}
const bouton = (geste, p, mot, cls = '', plus = '') => `<button class="btn ${cls}" data-tests="${geste}" data-pr="${num(p.numero)}" data-tete="${esc(p.tete)}"${plus}>${esc(mot)}</button>`;

const choixHtml = (lieux, choisi, plus = '') => `<div class="seg rangees" role="group" aria-label="Où passent les tests">${lieux.map((x) =>
  `<button aria-pressed="${x.id === choisi}" data-tests="lieu" data-lieu="${esc(x.id)}"${plus}>${esc(x.nom)}</button>`).join('')}</div>`;

// Dans la fiche d'une PR : le même choix, pour elle seule.
const reglable = (p) => proprio() && D.tests && p && p.etat === 'OPEN' && !p.fork && p.tests;
export const lieuHtml = (b) => (reglable(b.pr) ? `<section class="bloc" id="lieu-pr">${lieuCorps(b)}</section>` : '');

function lieuCorps(b) {
  const p = b.pr, tests = D.tests;
  return `<h4>Où passent ses tests</h4>${p.tests.lieu === 'github' ? '' : passageHtml(p)}${choixHtml(tests.lieux, p.tests.lieu, ` data-pr="${num(p.numero)}" data-nom="${esc(b.nom)}"`)}
    <p class="note">${p.tests.propre ? `Pour cette PR seulement ; le projet : ${esc(nomDe(tests.lieu))}.` : 'Comme le projet. Un autre choix ne vaudra que pour cette PR.'}</p>`;
}

// Le passage de cette version, là où elle doit passer : ce que l'outil en a constaté, jamais présenté comme un contrôle de GitHub.
const DITS = { attend: ['wait', 'Ils attendent leur tour'], en_cours: ['acc', 'Ils tournent'], reussi: ['ok', 'Réussis'], echoue: ['ko', 'Échoués'], delai: ['ko', 'Trop longs, arrêtés'], arrete: ['wait', 'Arrêtés'], impossible: ['wait', "Ils n'ont pas tourné"] };
const enRoute = (t) => t.etat === 'attend' || t.etat === 'en_cours';

function etatHtml(t) {
  const [cls, mot] = DITS[t.etat] || ['', 'Pas encore lancés sur cette version'], quand = enRoute(t) ? t.debut || t.demande : t.fin;
  const suite = [t.dit, t.phase === 'preparation' && t.etat === 'en_cours' && 'préparation', quand && `${enRoute(t) ? 'depuis' : 'à'} ${hhmm(quand)}`, t.commande].filter(Boolean).join(' · ');
  return `<span class="chip ${cls}">${mot}</span>${suite ? `<p class="note">${esc(suite)}</p>` : ''}`;
}

function passageHtml(p) {
  const t = p.tests, geste = enRoute(t) ? bouton('arreter', p, 'Arrêter', 'sec') : bouton('lancer', p, t.etat ? 'Relancer' : 'Lancer les tests', t.etat === 'reussi' ? 'sec' : '');
  return `${etatHtml(t)}<div class="actions">${geste}${t.debut ? bouton('journal', p, 'Journal', 'sec') : ''}</div>`;
}

const SOURCES = { page: 'Choisi ici', fichier: 'Fichier de réglages', defaut: 'Par défaut' };

function rendre() {
  const corps = $('#tests-regles');
  if (!corps) return;
  corps.innerHTML = !lu ? attendre('Lecture des réglages') : `<section class="bloc"><h4>Où passent les tests de ${esc(PROJET)} <small>${SOURCES[lu.source] || ''}</small></h4>
    ${choixHtml(lu.lieux, lu.lieu)}
    <p class="note">Vaut pour toutes ses PR ; la fiche d'une PR peut en choisir un autre, pour elle seule. Celle d'un fork reste toujours chez GitHub.</p></section>
    <section class="bloc"><h4>Ailleurs que chez GitHub</h4>${commandeHtml()}<div data-ajustes="tests"></div>
    <p class="note">Ils tournent sur une copie propre du commit, à leur tour derrière les traitements lourds, avec ${esc(lu.memoire)} de mémoire au plus${lu.reseau ? '' : ', sans réseau'}. Leur code ne voit ni les jetons ni les fichiers d'Atboard.</p></section>
    ${machinesHtml()}${minutesHtml(lu.minutes)}`;
  if (lu) corps.querySelectorAll('[data-ajustes]').forEach((el) => poserAjustes(el, el.dataset.ajustes === 'tests' ? lu.ajustes : lu.minutes.ajustes));
}

// Les minutes de CI du compte GitHub : le compteur de GitHub, ou une estimation qui dit qu'elle en est une, et ce qui manque pour le vrai.
const nombre = (n) => num(n).toLocaleString('fr-FR');
function minutesHtml(m) {
  const corps = !m.source ? `<p class="note">${m.dit ? `${esc(m.dit)}.` : 'Pas encore relevées : le suivi des PR le fait dans les minutes qui viennent.'}</p>`
    : m.source === 'public' ? '<p>Dépôt public : ses tests ne consomment aucune minute.</p>' : compteHtml(m);
  return `<section class="bloc" id="minutes"><h4>Minutes de CI chez GitHub ${m.compte ? `<small>${esc(m.compte)}</small>` : ''}</h4>${corps}
    <div class="actions"><button class="btn sec sm" data-tests="minutes">Relever maintenant</button></div>${m.source === 'public' ? '' : '<div data-ajustes="minutes"></div>'}</section>`;
}

function compteHtml(m) {
  const estime = m.source === 'estimation', q = m.manque || {}, environ = estime ? 'Environ ' : '';
  const suite = [estime && `Estimation, d'après les travaux du mois dans ${plural(num(m.depots), 'dépôt')} privé${num(m.depots) > 1 ? 's' : ''} que ce compte GitHub voit${num(m.reste) ? ` ; ${plural(num(m.reste), 'passage')} encore à lire` : ''}.`,
    m.formule ? `Forfait « ${m.formule} ».` : 'GitHub ne dit pas la formule du compte : le forfait est celui réglé dessous.', 'Compté en minutes de Linux ; Windows et macOS en valent plusieurs.',
    num(m.facture) > 0 && `${dollars(num(m.facture))} facturés au-delà.`, m.dit && `${m.dit} : chiffres d'avant.`, `Relevé ${rel(m.vu)}.`].filter(Boolean).join(' ');
  return `<p><span class="chip ${m.part >= 100 ? 'ko' : m.alerte ? 'wait' : 'ok'}">${environ}${num(m.part)} %</span> ${nombre(m.utilisees)} utilisées sur ${nombre(m.incluses)}, <b>${nombre(m.restantes)} restantes</b></p>
    <p class="note">Remise à zéro le ${dayMonth(m.remise)}. ${esc(suite)}</p>
    ${estime && q.dit ? `<div class="pas"><p>Pour le vrai compteur, ${esc(q.dit)}${q.droit ? ` : <code>${esc(q.droit)}</code>. À lancer toi-même sur cette machine :` : '.'}</p>${q.commande ? ligneHtml(q.commande) : ''}</div>` : ''}`;
}

// Le seuil est passé : dit là où une CI va partir, et sur l'accueil.
export const minutesDites = () => { const m = D.tests && D.tests.minutes; return m ? `${m.source === 'estimation' ? 'Environ ' : ''}${num(m.part)} % des minutes de CI du mois utilisées` : ''; };

// Les machines associées : ce que la dernière vérification en a vu, et ce qui leur manque. Rien ne s'y installe d'ici.
function machinesHtml() {
  const go = (n) => `${Math.round(num(n) / 2 ** 30)} Go`;
  const une = (m) => {
    const pret = !m.manque.length, vu = [m.coeurs && plural(num(m.coeurs), 'cœur'), m.memoire && `${go(m.memoire)} de mémoire`, m.place && `${go(m.place)} libres`, m.verifiee && `vérifiée ${rel(m.verifiee)}`].filter(Boolean).join(' · ');
    return `<div class="pas" data-machine="${esc(m.nom)}"><p><b>${esc(m.nom)}</b> <span class="chip ${pret ? 'ok' : 'wait'}">${pret ? 'Prête' : 'Pas prête'}</span></p><p class="note">${esc(vu)}</p>
      ${pret ? '' : `<p>Il lui manque, à toi de l'y mettre :</p><ul>${m.manque.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`}
      <div class="actions"><button class="btn sec sm" data-tests="machine" data-nom="${esc(m.nom)}">Vérifier</button><button class="btn sec sm" data-tests="machine" data-nom="${esc(m.nom)}" data-retirer="1">Retirer</button></div></div>`;
  };
  return `<section class="bloc"><h4>Machines associées</h4>${lu.machines.map(une).join('')}
    <div class="pas"><div class="champs"><label>Nom ssh<input id="machine-nom" maxlength="61" placeholder="celui de ta configuration ssh" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="done"></label></div>
    <div class="actions"><button class="btn sec" id="machine-ajouter" data-tests="machine">Ajouter</button></div></div>
    <p class="note">Cette machine doit déjà savoir s'y connecter seule, par <code>ssh &lt;nom&gt;</code>. Atboard ne lit pas ta clé, vérifie ce qu'il y faut et n'y installe rien.</p></section>`;
}

const ligneHtml = (code) => `<div class="court"><code>${esc(code)}</code><button class="btn sec sm" data-copier="${esc(code)}">Copier</button></div>`;
function commandeHtml() {
  if (lu.commande) return `<div class="pas"><p>${lu.preparer ? `Après <code>${esc(lu.preparer)}</code>, la` : 'La'} commande qui les lance :</p><div class="court"><code>${esc(lu.commande)}</code></div></div>`;
  if (lu.module) return '<p class="note">Un module du projet donne la commande qui les lance.</p>';
  return `<div class="pas"><p>Il manque la commande qui les lance. À écrire dans ${lu.fichier ? `<code>${esc(lu.fichier)}</code>` : 'le fichier de réglages'}, puis relance l'installation :</p>${ligneHtml(lu.a_ecrire)}</div>`;
}

export async function montrerTests(el) {
  el.innerHTML = '<div id="tests-regles"></div>';
  lu = null;
  rendre();
  const r = await api('tests/reglages').catch(() => null);
  if (!$('#tests-regles')) return;
  if (!r || !r.ok) return fail((r && r.body.erreur) || 'Service injoignable');
  lu = r.body;
  rendre();
}

async function choisir(btn) {
  const { lieu, pr, nom } = btn.dataset, b = nom && branchByName(nom);
  if (btn.getAttribute('aria-pressed') === 'true') return;
  unfail();
  const r = await busy(btn, btn.textContent, () => post('tests/lieu', pr ? { pr: Number(pr), lieu: lieu === D.tests.lieu ? null : lieu } : { lieu }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas changé : ${(r && r.body.erreur) || 'service injoignable'}`);
  if (!pr) { lu = r.body; D.tests.lieu = lu.lieu; rendre(); }
  else if (b && b.pr && $('#lieu-pr')) { b.pr.tests = { ...b.pr.tests, lieu, propre: lieu !== D.tests.lieu }; $('#lieu-pr').innerHTML = lieuCorps(b); }
  toast(pr ? `Tests de la #${pr} : ${nomDe(lieu)}` : `Tests : ${nomDe(lieu)}`);
  schedule(2500); // le service finit de recalculer : plus tôt, il redirait l'ancien choix
}

// Lancés, ils tournent sur la machine sans attendre la page : sa carte dit la suite.
async function lancer(btn) {
  const { pr, tete, lieu } = btn.dataset;
  const r = await busy(btn, 'Départ', () => post('tests/lancer', { pr: Number(pr), tete, ...(lieu ? { lieu } : {}) }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas lancés : ${(r && r.body.erreur) || 'service injoignable'}`);
  reprendre(Number(pr), r.body.tests);
  toast(`Tests de la #${pr} : ils partent sur ${ouDit({ tests: r.body.tests })}`);
  schedule(2500);
}

async function arreter(btn) {
  const r = await busy(btn, 'Arrêt', () => post('tests/arreter', { tete: btn.dataset.tete }).catch(() => null));
  if (!r || !r.ok) return fail(`Pas arrêtés : ${(r && r.body.erreur) || 'service injoignable'}`);
  reprendre(Number(btn.dataset.pr), { etat: 'arrete', dit: 'arrêtés par le propriétaire' });
  schedule(2500);
}

function reprendre(numero, tests) { // la fiche ouverte dit la suite sans attendre la prochaine lecture
  const b = D.branches.find((x) => x.pr && x.pr.numero === numero);
  if (!b) return;
  b.pr.tests = { ...b.pr.tests, ...tests };
  if ($('#lieu-pr')) $('#lieu-pr').innerHTML = lieuCorps(b);
}

const SUIVI = 3000; // ms entre deux lectures du journal d'un passage en route
let relecture = null;

const ouvrirJournal = ({ dataset: { pr, tete } }) => aller(() => montrerJournal(pr, tete));

function montrerJournal(pr, tete) {
  openSheet(`<div class="kicker">${esc(tete.slice(0, 7))}</div><h3 id="sheet-title">Tests de la #${num(pr)}</h3>`, `<div id="journal-etat"></div><pre class="log" id="journal-tests">Lecture du journal</pre>`);
  return lireJournal(tete);
}

async function lireJournal(tete) {
  clearTimeout(relecture);
  const r = await api(`tests/journal?tete=${encodeURIComponent(tete)}`).catch(() => null);
  const el = $('#journal-tests');
  if (!el) return;
  if (!r || !r.ok) return fail(r && r.status === 404 ? "Ce passage n'est plus gardé" : 'Service injoignable');
  const bas = el.scrollTop + el.clientHeight >= el.scrollHeight - 40;
  $('#journal-etat').innerHTML = etatHtml(r.body.passage);
  el.textContent = r.body.texte.trim() || "Rien d'écrit pour l'instant";
  if (bas) el.scrollTop = el.scrollHeight; // il suit la fin, sauf si on remonte lire
  if (enRoute(r.body.passage)) relecture = setTimeout(lireJournal, SUIVI, tete);
}

async function machine(btn) {
  const { retirer } = btn.dataset, nom = btn.dataset.nom || $('#machine-nom').value.trim();
  if (!nom) return $('#machine-nom').focus();
  const r = await busy(btn, retirer ? 'Retrait' : 'Vérification', () => post('tests/machine', { nom, ...(retirer ? { retirer: true } : {}) }).catch(() => null));
  if (!r || !r.ok) return fail(`${nom} : ${(r && r.body.erreur) || 'service injoignable'}`);
  lu = r.body;
  D.tests = { lieu: lu.lieu, lieux: lu.lieux };
  rendre();
  const elle = lu.machines.find((m) => m.nom === nom);
  toast(retirer ? `${nom} retirée` : elle && elle.manque.length ? `${nom} n'est pas encore prête` : `${nom} est prête`);
  schedule(2500);
}

async function minutes(btn) {
  const r = await busy(btn, 'Relevé', () => post('tests/minutes').catch(() => null));
  if (!r || !r.ok) return fail(`Pas relevées : ${(r && r.body.erreur) || 'service injoignable'}`);
  lu = r.body;
  rendre();
}

const GESTES = { minutes, ouvrir: () => ouvrirReglages('tests'), machine, lieu: choisir, lancer, arreter, journal: ouvrirJournal };
export const gererTests = (el) => GESTES[el.dataset.tests](el);
