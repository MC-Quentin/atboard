// Un relevé du Lab, en clair : ce qui va, ce qui est à surveiller, ce qui pèse, puis chaque mesure et ce qui manque.
import { esc } from './base.js';
import { courbeHtml } from './labcourbe.js';
import { dayMonth, hhmm, plural } from './textes.js';

const ETATS = { bon: ['ok', '✓'], a_surveiller: ['wait', '!'], mauvais: ['ko', '!'] };
const VERDICTS = { mieux: ['ok', 'mieux'], moins_bien: ['ko', 'moins bien'], pas_net: ['', 'pas de différence nette'], sans_avis: ['', 'sans avis'] };
export const quand = (t) => `${dayMonth(t)} à ${hhmm(t)}`;
const bloc = (titre, h) => (h ? `<section class="bloc"><h4>${titre}</h4>${h}</section>` : '');
const liste = (l, cls = '') => (l.length ? `<ul class="constats ${cls}">${l.join('')}</ul>` : '');
const constat = (x) => `<li class="${ETATS[x.etat][0]}"><i aria-hidden="true">${ETATS[x.etat][1]}</i><span>${esc(x.texte)}</span></li>`;
const simple = (texte) => `<li><span>${esc(texte)}</span></li>`;

function ligneEcart(x) {
  const [cls, mot] = VERDICTS[x.verdict], net = x.verdict === 'mieux' || x.verdict === 'moins_bien';
  const pourcent = net && x.pourcent ? ` (${x.pourcent > 0 ? '+' : '−'}${Math.abs(Math.round(x.pourcent))} %)` : '';
  return `<li class="ecart"><span>${esc(x.titre)}</span><span class="chip ${cls}"${x.raison ? ` title="${esc(x.raison)}"` : ''}>${mot}${pourcent}</span><small>${esc(x.dits[0])} → ${esc(x.dits[1])}</small></li>`;
}

export function comparaisonHtml(c) {
  if (!c) return '<p class="note">Rien à quoi le comparer : c\'est le premier de cette cible, de ce scénario et de cet appareil.</p>';
  if (!c.comparable) return `<p class="note">Ces deux relevés ne se comparent pas : ${esc(c.obstacles.join(', '))}.</p>`;
  const net = c.lignes.filter((x) => x.verdict === 'mieux' || x.verdict === 'moins_bien'), reste = c.lignes.filter((x) => !net.includes(x));
  return `${net.length ? `<ul class="ecarts">${net.map(ligneEcart).join('')}</ul>` : '<p class="note">Aucune différence nette.</p>'}
    ${reste.length ? `<details class="repli"><summary>${plural(reste.length, 'mesure')} sans différence nette, ou sans avis</summary><ul class="ecarts">${reste.map(ligneEcart).join('')}</ul></details>` : ''}
    ${c.absents.map((x) => `<p class="note">${esc(x.titre)} : absent ${x.manque === 'apres' ? 'de ce relevé' : 'de l\'autre'}.</p>`).join('')}
    ${c.reserves.map((x) => `<p class="note">À garder en tête : ${esc(x)}.</p>`).join('')}`;
}

function mesureHtml(nom, d, ouverte) {
  const m = d.releve.mesures[nom], [valeur, min, max] = d.dits[nom], juge = d.synthese.juges[nom];
  const points = d.serie.filter((r) => r.valeurs[nom]).map((r) => ({ ...r, valeur: r.valeurs[nom][0], dit: r.valeurs[nom][1] }));
  const texte = [...d.synthese.va, ...d.synthese.surveiller].find((x) => x.mesure === nom);
  const borne = juge ? { valeur: juge.borne, dit: texte ? texte.texte.replace(/^.*\(|\)$/g, '') : '' } : null;
  return `<details class="mesure" data-mesure="${esc(nom)}"${ouverte ? ' open' : ''}><summary><span>${esc(m.titre)}</span>${juge ? `<i class="etat ${ETATS[juge.etat][0]}" title="${juge.etat === 'bon' ? 'va bien' : 'à surveiller'}">${ETATS[juge.etat][1]}</i>` : ''}<b>${esc(valeur)}</b></summary>
    <p class="note">${min === max ? `${plural(m.passages.length, 'passage')}, sans écart.` : `De ${esc(min)} à ${esc(max)}, sur ${plural(m.passages.length, 'passage')}.`} Source : ${esc(m.source)}.${juge && juge.source ? ` Repère : <a href="${esc(juge.source)}" target="_blank" rel="noopener">${esc(juge.d_ou)}</a>.` : ''}</p>
    ${courbeHtml(points, d.releve.id, borne)}</details>`;
}

// `ouvertes` : les mesures dépliées, qui le restent quand la fenêtre se redessine.
export function releveHtml(d, ouvertes) {
  const r = d.releve, s = d.synthese, v = r.version, absents = Object.entries(r.absents);
  const version = v.commit ? `${v.vue === 'apercu' ? 'Aperçu' : 'Commit'} <code>${esc(v.commit.slice(0, 8))}</code>${v.modifie ? ', modifié' : ''}` : 'Version non connue';
  return `<p class="note">${esc(r.conditions.nom || '')} · ${r.protocole.passages} × ${r.protocole.duree} s · ${version}</p>
    ${r.avertissements.map((x) => `<p class="prudence"><b>Attention</b> : ${esc(x)}.</p>`).join('')}
    ${bloc('À surveiller', liste(s.surveiller.map(constat)))}
    ${bloc('Ce qui va', liste(s.va.map(constat)))}
    ${bloc('Ce qui pèse le plus', liste(s.pese.map(simple), 'faits'))}
    ${bloc('Comparer', '<div id="lab-contre"></div><div id="lab-ecart"></div><div class="actions"><button class="btn sec" data-lab="reference"></button></div>')}
    ${bloc(`Les mesures <small>${s.surveiller.length + s.va.length ? '' : 'aucun repère ni budget : montrées sans avis'}</small>`, Object.keys(r.mesures).map((nom) => mesureHtml(nom, d, ouvertes.has(nom))).join(''))}
    ${absents.length ? `<details class="repli"><summary>${plural(absents.length, 'mesure')} absente${absents.length > 1 ? 's' : ''}</summary><ul class="constats faits">${absents.map(([nom, raison]) => simple(`${d.titres_absents[nom]} : ${raison}`)).join('')}</ul></details>` : ''}
    ${r.cout ? `<p class="note">Mesurer a coûté ${esc(String(r.cout.valeur).replace('.', ','))} ${esc(r.cout.unite)}.</p>` : ''}
    <button class="retirer" data-lab="effacer">Effacer ce relevé</button>`;
}
