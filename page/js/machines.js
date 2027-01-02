// Le volet « Machines » des réglages : celles que tu jumelles (atboard/jumelage/), et celles que ton ssh connaît (atboard/ci/machines.py). Pour toi ce
// sont des machines ; comment on les joint n'est qu'un détail de leur fiche. Où passent les tests se choisit dans « Tests ».
import { $, busy, esc, fail, num, toast } from './base.js';
import { D } from './etat.js';
import { attendre, recharger, refaire } from './parametres.js';
import { CHEZ, JUMELAGE, PAGE_INSTALLEE, vers } from './reglages.js';
import { api, post, schedule } from './reseau.js';
import { fullDate, hhmm, plural, rel } from './textes.js';

const VITE = 3000, CALME = 15000; // ms entre deux regards : une machine est attendue, ou non
const DUREES = { toujours: "Jusqu'à ce que je la retire", heure: 'Une heure', jour: 'Un jour', semaine: 'Une semaine' };
let jumelles = null, ssh = null, neuve = null, suivi = null; // neuve : le code qui vient d'être donné, et ses lignes ; il ne se relit pas
const go = (n) => `${Math.round(num(n) / 2 ** 30)} Go`;
const bouton = (geste, mot, cls = 'sec sm', plus = '') => `<button class="btn ${cls}" data-regler="machine" data-geste="${geste}"${plus}>${esc(mot)}</button>`;
const ligneHtml = (titre, code) => `<p><b>${titre}</b></p><div class="court"><code>${esc(code)}</code><button class="btn sec sm" data-copier="${esc(code)}">Copier</button></div>`;
const avec = (...x) => x.filter(Boolean).join(' · ');

function infosHtml(i) {
  const carte = i.carte && i.carte !== i.processeur && `carte graphique ${i.carte}`;
  return `<p class="note">${esc(avec(i.systeme, i.processeur, i.coeurs && plural(num(i.coeurs), 'cœur'), i.memoire && `${go(i.memoire)} de mémoire`, carte))}</p>
    <p class="note">${i.navigateurs.length ? `Navigateurs : ${esc(i.navigateurs.join(', '))}` : 'Aucun navigateur vu'}</p>`;
}

// Elle a rendu le code : c'est ici que le propriétaire dit que c'est bien la sienne.
const attenteHtml = (m) => `<div class="pas" data-machine="${esc(m.id)}"><p><b>${esc(m.infos.nom)}</b> demande à être jumelée</p>${infosHtml(m.infos)}
  <p class="nombre"><b>${esc(m.nombre)}</b></p><p>Le même nombre s'affiche sur la machine ? Sinon, refuse : ce n'est pas la tienne.</p>
  <div class="actions">${bouton('confirmer', 'Confirmer', '', ` data-id="${esc(m.id)}"`)}${bouton('retirer', 'Refuser', 'sec', ` data-id="${esc(m.id)}"`)}</div></div>`;

function jumelleHtml(m) {
  const [cls, mot] = m.en_ligne ? ['ok', 'En ligne'] : m.arretee ? ['wait', 'Arrêtée sur place'] : ['wait', 'Hors ligne'];
  const activite = m.en_cours.length ? `En ce moment : ${m.en_cours.join(', ')}.` : m.navigateur?.ouverture ? '' : "Rien n'y tourne en ce moment.";
  const ici = m.en_ligne ? activite : `Dernières nouvelles ${rel(m.vu)}. Elle revient seule si son compagnon tourne encore.`;
  return `<div class="pas" data-machine="${esc(m.id)}"><p><b>${esc(m.infos.nom)}</b> <span class="chip ${cls}">${mot}</span></p>${infosHtml(m.infos)}
    <p class="note">${esc(ici)} ${m.fin ? `Jumelée jusqu'au ${esc(fullDate(m.fin))}.` : 'Jumelée sans limite de temps.'}</p>
    ${m.capacites.map((c) => `<p class="permission-machine"><span>${esc(c.nom)} : ${esc(c.dit)}. ${esc(c.manque || 'Prête')}.</span> ${bouton('accorder', c.accordee ? 'Révoquer l’accès' : 'Accorder', 'sec sm', ` data-id="${esc(m.id)}" data-capacite="${esc(c.id)}"${c.accordee ? '' : ' data-oui="1"'}`)}</p>`).join('')}
    ${navigateurHtml(m)}${journalHtml(m)}<div class="actions">${bouton('retirer', 'Retirer', 'sec sm', ` data-id="${esc(m.id)}"`)}</div></div>`;
}

// Le navigateur des agents sur cette machine : qui s'en sert, où, ce qu'on y a vu en dernier, et de quoi l'arrêter.
function navigateurHtml(m) {
  const n = m.navigateur, c = m.capacites.find((x) => x.id === 'navigateur');
  if (!n || !c || !c.accordee) return '';
  const o = n.ouverture, id = ` data-id="${esc(m.id)}"`, windows = m.infos.famille === 'windows';
  const compagnon = windows ? 'py "$HOME\\.atboard\\compagnon.py"' : 'python3 ~/.atboard/compagnon.py';
  const dit = n.arretee === 'page' ? `<p>Navigateur arrêté : aucun agent ne peut le rouvrir.</p>${bouton('arreter', 'Laisser reprendre', 'sec sm', id)}`
    : n.arretee ? '<p>Navigateur fermé sur la machine. Pour laisser les agents reprendre, relance le compagnon là-bas.</p>'
      : o ? `<p><b>${esc(o.tache || 'Quelqu\'un, en terminal')}</b> se sert du navigateur${o.version ? `, version ${esc(o.version)}` : ''}, sur ${esc(o.adresse)}. Dernier geste ${rel(o.vu)}.</p>${bouton('arreter', 'Arrêter le navigateur', 'sm', `${id} data-oui="1"`)}`
        : n.ligne ? `<p>Il reste ton accord sur la machine. Arrête le compagnon qui y tourne (Ctrl+C), puis colle :</p>${ligneHtml(windows ? 'Dans PowerShell' : 'Dans Terminal', n.ligne)}` : '<p class="note">Aucun agent ne se sert du navigateur.</p>';
  const image = n.image ? `<details class="others" id="vu-${esc(m.id)}"><summary>Dernière image, ${rel(n.image.t)}</summary><img src="${esc(vers(`/__versions/jumelage/image/${m.id}/${n.image.id}`))}" alt="Ce que montrait le navigateur" loading="lazy" style="max-width:100%"></details>` : '';
  const entrer = n.ligne ? '' : `<details class="others" id="entrer-${esc(m.id)}"><summary>Si l'app demande une connexion</summary><p class="note">Connecte-toi toi-même, une fois, dans ce navigateur à part. Aucun agent ne le voit pendant ce temps. Sur la machine :</p>
    ${ligneHtml('Se connecter', `${compagnon} connexion`)}${ligneHtml('Effacer ce profil', `${compagnon} effacer`)}</details>`;
  return `<div data-navigateur="${esc(m.id)}">${dit}${image}${entrer}</div>`;
}

const journalHtml = (m) => `<details class="others" id="journal-${esc(m.id)}"><summary>Journal</summary>${[...m.journal].reverse().map(([t, mot]) => `<p class="note">${esc(fullDate(t))} : ${esc(mot)}</p>`).join('')}</details>`;

const sshHtml = (m) => {
  const pret = !m.manque.length, vu = avec(m.coeurs && plural(num(m.coeurs), 'cœur'), m.memoire && `${go(m.memoire)} de mémoire`, m.place && `${go(m.place)} libres`, m.verifiee && `vérifiée ${rel(m.verifiee)}`);
  return `<div class="pas" data-machine="${esc(m.nom)}"><p><b>${esc(m.nom)}</b> <span class="chip ${pret ? 'ok' : 'wait'}">${pret ? 'Prête' : 'Pas prête'}</span></p><p class="note">${esc(avec('Par ssh, pour les tests', vu))}</p>
    ${pret ? '' : `<p>Il lui manque, à toi de l'y mettre :</p><ul>${m.manque.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`}
    <div class="actions">${bouton('ssh', 'Vérifier', 'sec sm', ` data-nom="${esc(m.nom)}"`)}${bouton('ssh', 'Retirer', 'sec sm', ` data-nom="${esc(m.nom)}" data-retirer="1"`)}</div></div>`;
};

function jumelerHtml() {
  const titre = '<h4>Jumeler un ordinateur</h4>', bloc = (corps) => `<section class="bloc" id="jumeler">${titre}${corps}</section>`;
  if (CHEZ) return bloc('<p class="note">Cela se fait depuis le premier projet de cette page : ses machines servent à tous.</p>');
  if (PAGE_INSTALLEE) return bloc(`<p class="note">Le jumelage et le navigateur des agents se gèrent depuis la page installée.</p>
    <a class="relier" href="${esc(PAGE_INSTALLEE)}#reglages=machines" target="_blank" rel="noopener">Ouvrir les réglages des machines</a>`);
  if (!JUMELAGE) return bloc(`<p class="note">Ton Mac, ton PC : Atboard en montre l'état ici, et un agent peut y ouvrir un vrai navigateur si tu l'accordes. Éteint pour l'instant : aucune machine ne peut joindre Atboard.</p>
    <div class="actions">${bouton('allumer', 'Allumer le jumelage', '')}</div>`);
  const ouverte = jumelles.invitation;
  if (ouverte && neuve) return bloc(`<div class="pas"><p>Colle la ligne de ta machine dans son terminal, avant ${esc(hhmm(ouverte.fin))}. Elle te demandera ton accord, pour la jumeler puis pour le navigateur des agents, et tu confirmeras ici.</p>
    ${ligneHtml('Mac ou Linux, dans Terminal', neuve.lignes.unix)}${ligneHtml('Windows, dans PowerShell', neuve.lignes.windows)}
    <p class="note">Il y faut Python 3.9 et le réseau privé d'où tu ouvres cette page. Un Mac récent peut te demander si tu veux vraiment coller. Aucun mot de passe d'administrateur n'est demandé. Code : ${esc(neuve.code)}.</p>
    ${attendre('En attente de la machine')}<div class="actions">${bouton('annuler', 'Annuler')}</div></div>`);
  return bloc(`<div class="pas">${ouverte ? '<p class="note">Un code est encore ouvert, mais il ne se montre qu\'une fois : en demander un autre le remplace.</p>' : ''}
    <div class="champs"><label>Pour combien de temps<select id="jumelage-duree">${Object.entries(DUREES).map(([k, mot]) => `<option value="${k}">${mot}</option>`).join('')}</select></label></div>
    <div class="actions">${bouton('inviter', 'Jumeler', '')}</div></div>
    <p class="note">Une ligne à coller sur la machine, ton accord là-bas, ta confirmation ici. Elle appelle Atboard ; aucun port ne s'ouvre chez elle. Tu la retires d'ici ou de là-bas, tout de suite.</p>
    ${bouton('eteindre', 'Éteindre le jumelage')}`);
}

function rendre() {
  const corps = $('#machines-liste');
  if (!corps) return;
  if (!ssh || (JUMELAGE && !CHEZ && !jumelles)) { corps.innerHTML = attendre('Lecture des machines'); return; }
  const de = (etat) => (jumelles ? jumelles.machines.filter((m) => m.etat === etat) : []), finies = de('finie');
  const h = `${de('attente').map(attenteHtml).join('')}<section class="bloc"><h4>Tes machines</h4>${de('jumelee').map(jumelleHtml).join('')}${ssh.map(sshHtml).join('')}
    ${de('jumelee').length || ssh.length ? '' : '<p class="note">Aucune pour l\'instant. Tout se passe sur le serveur d\'Atboard.</p>'}</section>
    ${jumelerHtml()}
    <details class="others" id="machines-ssh"><summary>Ajouter un serveur Linux par ssh</summary><div class="pas"><div class="champs"><label>Nom ssh<input id="machine-nom" maxlength="61" placeholder="celui de ta configuration ssh" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="done"></label></div>
    <div class="actions">${bouton('ssh', 'Ajouter', 'sec', ' id="machine-ajouter"')}</div>
    <p class="note">Le serveur d'Atboard doit déjà savoir s'y connecter seul, par <code>ssh &lt;nom&gt;</code>. Il ne lit pas ta clé, vérifie ce qu'il y faut et n'y installe rien. Les tests peuvent y passer.</p></div></details>
    ${finies.length ? `<details class="others" id="machines-finies"><summary>Machines retirées</summary>${finies.map((m) => `<p class="note">${esc(m.infos.nom)} : ${esc(m.dit)}</p>${journalHtml(m)}`).join('')}</details>` : ''}`;
  if (h === rendre.html) return;
  const ouverts = [...corps.querySelectorAll('details')].filter((x) => x.open).map((x) => x.id);
  refaire(corps, rendre.html = h);
  corps.querySelectorAll('details').forEach((x) => { x.open = ouverts.includes(x.id); });
}

async function lire() {
  clearTimeout(suivi);
  const r = await api('jumelage/etat').catch(() => null);
  if (!$('#machines-liste')) return;
  if (r && r.ok) { jumelles = r.body; if (!jumelles.invitation) neuve = null; }
  else if (!jumelles) return fail((r && r.body.erreur) || 'Service injoignable');
  rendre();
  suivi = setTimeout(lire, jumelles.invitation || jumelles.machines.some((m) => m.etat === 'attente' || (m.navigateur && m.navigateur.ouverture)) ? VITE : CALME);
}

export async function montrerMachines(el) {
  el.innerHTML = '<div id="machines-liste"></div>';
  jumelles = ssh = neuve = null;
  rendre.html = '';
  rendre();
  if (JUMELAGE && !CHEZ) lire();
  const r = await api('tests/reglages').catch(() => null);
  if (!$('#machines-liste')) return;
  if (!r || !r.ok) fail((r && r.body.erreur) || 'Service injoignable');
  ssh = r && r.ok ? r.body.machines : []; // les jumelées se montrent quand même
  rendre();
}

async function envoyer(btn, mot, route, demande, dit) {
  const r = await busy(btn, mot, () => post(`jumelage/${route}`, demande).catch(() => null));
  if (!r || !r.ok) { fail((r && r.body.erreur) || 'Service injoignable'); return lire(); }
  jumelles = r.body;
  if (route === 'inviter') neuve = r.body;
  if (dit) toast(dit);
  rendre();
  clearTimeout(suivi);
  suivi = setTimeout(lire, VITE);
}

async function regler(btn, actif) { // la page l'a lu en s'ouvrant (js/installation.js) : elle se relit
  const r = await busy(btn, 'Un instant', () => post('ajuster', { valeurs: { 'jumelage.actif': actif } }).catch(() => null));
  return r && r.ok ? recharger('machines') : fail(`Pas changé : ${(r && r.body.erreur) || 'service injoignable'}`);
}

async function parSsh(btn) {
  const { retirer } = btn.dataset, nom = btn.dataset.nom || $('#machine-nom').value.trim();
  if (!nom) return $('#machine-nom').focus();
  const r = await busy(btn, retirer ? 'Retrait' : 'Vérification', () => post('tests/machine', { nom, ...(retirer ? { retirer: true } : {}) }).catch(() => null));
  if (!r || !r.ok) return fail(`${nom} : ${(r && r.body.erreur) || 'service injoignable'}`);
  ssh = r.body.machines;
  D.tests = { lieu: r.body.lieu, lieux: r.body.lieux };
  rendre();
  const elle = ssh.find((m) => m.nom === nom);
  toast(retirer ? `${nom} retirée` : elle && elle.manque.length ? `${nom} n'est pas encore prête` : `${nom} est prête`);
  schedule(2500);
}

const GESTES = {
  ssh: parSsh, allumer: (btn) => regler(btn, true), eteindre: (btn) => regler(btn, false),
  inviter: (btn) => envoyer(btn, 'Un code', 'inviter', { duree: $('#jumelage-duree').value }),
  annuler: (btn) => envoyer(btn, 'Annulation', 'annuler', {}, 'Ce code ne vaut plus rien'),
  confirmer: (btn) => envoyer(btn, 'Jumelage', 'confirmer', { id: btn.dataset.id }, 'Jumelée'),
  retirer: (btn) => envoyer(btn, 'Retrait', 'retirer', { id: btn.dataset.id }, 'Son jeton ne vaut plus rien'),
  arreter: (btn) => envoyer(btn, 'Un instant', 'arreter', { id: btn.dataset.id, oui: !!btn.dataset.oui }, btn.dataset.oui ? 'Navigateur arrêté' : 'Les agents peuvent reprendre'),
  accorder: (btn) => envoyer(btn, 'Un instant', 'accorder', { id: btn.dataset.id, capacite: btn.dataset.capacite, oui: !!btn.dataset.oui })
};
export const gererMachine = (btn) => GESTES[btn.dataset.geste](btn);
