// Le fil principal : quand il était pris, quand il était libre, et ce qu'on ne sait pas (docs/lab.md, « Occupé, libre, inconnu »). Chargé pour une
// session ou un profil, jamais au repos. Aucun navigateur ne dit cette occupation à une page ; partout, Safari sur iPhone compris, elle se déduit :
//
// - la tâche : un message posté quand une tâche commence (une image, un geste) ne revient que quand le fil se libère. Entre les deux, il était pris.
// - le battement : un minuteur de 8 ms. À l'heure, le fil était libre ; en retard, autre chose le tenait. Ce qui a commencé entre deux
//   battements n'a pas d'heure exacte : ce reste-là est « inconnu », jamais rangé d'un côté ou de l'autre.
//
// « Pris » n'est pas « calcule » : un fil bloqué à attendre la carte graphique au milieu d'un dessin est pris, lui aussi.
export const PAS = 8, TOLERANCE = 4; // ms : entre deux battements ; ce qu'un minuteur à l'heure peut avoir de retard, une horloge arrondie à 1 ms comprise
const us = ms => Math.round(ms * 1000);

// ── Pendant : écrire des heures, et rien d'autre ──────────────────────────────────────────────

export function veiller({heure = () => performance.now(), plusTard = setTimeout} = {}) {
  const canal = globalThis.MessageChannel ? new MessageChannel() : null, vide = () => ({taches: [], battements: []});
  let ouverte = -1, arretee = !canal, note = vide(), reveils = 0;
  if (canal) canal.port1.onmessage = () => { if (ouverte >= 0) note.taches.push(ouverte, heure()); ouverte = -1; reveils++; };
  const battre = () => { const arme = heure(); plusTard(() => { if (arretee) return; note.battements.push(arme, heure()); reveils++; battre(); }, PAS); };
  if (!arretee) { battre(); canal.port2.postMessage(0); } // le premier message d'un canal peut traîner : celui-là ne compte pas
  return {
    entrer() { if (arretee || ouverte >= 0) return; ouverte = heure(); canal.port2.postMessage(0); },
    // Ce qui s'est noté jusqu'à `t`, et la suite sur une feuille neuve. La tâche en cours compte des deux côtés, chacun pour sa part.
    prendre(t) { const dite = note; note = vide(); if (ouverte >= 0) dite.taches.push(ouverte, t); return dite; },
    // Ce que ses réveils ont pris, en ms, depuis la dernière fois : leur nombre, à ce que coûte ici d'en armer un. Ce que le navigateur
    // dépense autour pour réveiller la page ne se voit pas d'ici.
    cout() { const n = reveils; reveils = 0; return n * unitaire(heure, plusTard); },
    arreter() { arretee = true; canal?.port1.close(); },
  };
}
let prix = null;
function unitaire(heure, plusTard) {
  if (prix !== null) return prix;
  const debut = heure(), notes = [];
  for (let k = 0; k < 500; k++) { notes.push(heure(), heure()); clearTimeout(plusTard(() => {}, 1000)); }
  return prix = (heure() - debut) / 500;
}

// ── Après : des intervalles triés, disjoints, à plat [début, fin, …], en µs entières ───────────

export function unir(paires) {
  const faits = [];
  for (const [d, f] of paires.filter(([d, f]) => f > d).sort((x, y) => x[0] - y[0])) {
    if (faits.length && d <= faits.at(-1)) faits[faits.length - 1] = Math.max(f, faits.at(-1));
    else faits.push(d, f);
  }
  return faits;
}
const enPaires = plat => Array.from({length: plat.length / 2}, (_, k) => [plat[2 * k], plat[2 * k + 1]]);

// Le rang du premier intervalle qui finit après `t`.
function apres(plat, t) {
  let bas = 0, haut = plat.length / 2;
  while (bas < haut) { const k = (bas + haut) >> 1; if (plat[2 * k + 1] > t) haut = k; else bas = k + 1; }
  return bas;
}
// Combien de ce temps tombe entre `a` et `b`.
export function dans(plat, a, b) {
  let somme = 0;
  for (let k = apres(plat, a); 2 * k < plat.length && plat[2 * k] < b; k++) somme += Math.min(b, plat[2 * k + 1]) - Math.max(a, plat[2 * k]);
  return somme;
}
function moins(plat, trous) {
  const faits = [];
  for (let k = 0; k < plat.length; k += 2) {
    let d = plat[k];
    for (let i = apres(trous, d); 2 * i < trous.length && trous[2 * i] < plat[k + 1]; i++) { if (trous[2 * i] > d) faits.push(d, trous[2 * i]); d = Math.max(d, trous[2 * i + 1]); }
    if (d < plat[k + 1]) faits.push(d, plat[k + 1]);
  }
  return faits;
}

// Les heures où le fil a rendu la main, à coup sûr : aucun code synchrone ne tournait.
export const rendu = ({taches, battements}) => [...taches, ...battements].filter((_, k) => k % 2).map(us).sort((a, b) => a - b);
// `heures` en a-t-elle une entre ces deux-là, bords exclus d'une ms ? Alors ce qui dure de l'une à l'autre n'est pas un calcul : il attend.
export function rendEntre(heures, d, f) {
  let bas = 0, haut = heures.length;
  while (bas < haut) { const k = (bas + haut) >> 1; if (heures[k] > d + 1000) haut = k; else bas = k + 1; }
  return bas < heures.length && heures[bas] < f - 1000;
}

// {pris, libre} : deux listes qui ne se recouvrent jamais ; ce qui n'est dans aucune est inconnu. `prouves` : [[début, fin]] de ce que d'autres
// sources montrent sur ce fil (ce que l'app nomme, les tâches longues de Chrome).
export function etablir(note, prouves) {
  // Un battement venu avant le message : le fil s'était déjà libéré, et le message a traîné.
  const venus = note.battements.filter((_, k) => k % 2);
  let v = 0;
  const taches = unir(enPaires(note.taches).map(([d, f]) => { while (venus[v] <= d) v++; return [us(d), us(Math.min(f, venus[v] ?? f))]; })), surs = unir([...enPaires(taches), ...prouves]), pris = enPaires(surs), libres = [];
  const coups = enPaires(note.battements).map(([arme, venu]) => [us(arme), us(arme + PAS), us(venu)]), retards = coups.map(([, prevu, venu]) => venu - prevu).sort((a, b) => a - b);
  // Aucun n'est à l'heure : l'appareil bride ses minuteurs (économie d'énergie). Ils ne disent plus rien du fil.
  const brides = retards.length > 20 && retards[Math.floor(retards.length / 20)] > us(TOLERANCE);
  for (const [arme, prevu, venu] of brides ? [] : coups) {
    if (venu - prevu <= us(TOLERANCE)) { libres.push([arme, venu]); continue; }
    const k = apres(surs, prevu);
    if (surs[2 * k] <= prevu) libres.push([arme, prevu]); // une tâche connue l'a retenu : il n'apprend rien de plus
    else if (!(surs[2 * k] < venu)) pris.push([prevu, venu]); // rien de connu ne l'explique : autre chose tenait le fil
  }
  const tous = unir(pris);
  return {pris: tous, libre: moins(unir(libres), tous), brides};
}
