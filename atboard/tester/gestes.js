// Les gestes d'un agent dans la page, et eux seuls : la même liste que celle du navigateur des agents (atboard/jumelage/gestes.py). Un agent nomme un geste et
// un lieu ; il n'envoie jamais de code.
//
// Ce sont des gestes simulés : la page les reçoit avec `isTrusted` faux. Ce que le navigateur fait lui-même après un vrai geste (suivre un lien, défiler, écrire,
// envoyer un formulaire) est refait ici quand l'app ne l'a pas empêché ; ce qu'il réserve à un vrai geste (plein écran, son, fenêtre, presse-papiers) ne l'est pas.
import {champ, ou} from './regards.js';

export class Manque extends Error {} // ce geste n'a pas pu se faire : son message dit pourquoi

const TOUCHES = {Entree: ['Enter', 13], Tab: ['Tab', 9], Echap: ['Escape', 27], Espace: [' ', 32], Effacer: ['Backspace', 8], Haut: ['ArrowUp', 38], Bas: ['ArrowDown', 40], Gauche: ['ArrowLeft', 37], Droite: ['ArrowRight', 39]};
const POINTEUR = 7001, PINCER = 400, ECART = 60, CRANS = 12; // le numéro de nos pointeurs ; ms d'un pincement ; px entre le centre et chaque doigt ; coups de molette
const PARAITRE = 5000; // ms laissées à ce que nomme un sélecteur pour paraître

// `o` : ce que prête la sonde ; `suivi` : ce que prête le pilote ; `arret()` lève si le propriétaire a arrêté, `pose()` : l'app reçoit maintenant. Rend `faire(geste)`.
export function brancher(o, suivi) {
  const {fenetre: f, heure, image, plusTard} = o, {document} = f;
  const doigts = !!f.matchMedia?.('(pointer: coarse)').matches && typeof f.Touch === 'function' && typeof f.TouchEvent === 'function';

  const pause = ms => new Promise(r => { plusTard(r, ms); });
  // La prochaine image ; un onglet caché n'en dessine plus, et un geste ne doit pas y rester pris.
  const tour = () => Promise.race([new Promise(r => { image(r); }), pause(250)]).then(() => suivi.arret());

  // ── Où ──────────────────────────────────────────────────────────────────────────────────────

  async function lieu(quoi, patience = PARAITRE) {
    if (Array.isArray(quoi)) {
      if (quoi[0] >= f.innerWidth || quoi[1] >= f.innerHeight) throw new Manque(`cette position est hors de la fenêtre, de ${f.innerWidth} × ${f.innerHeight}`);
      return quoi;
    }
    for (const fin = heure() + patience; ;) {
      const vu = ou(quoi, true);
      if (vu.erreur) throw new Manque(vu.erreur);
      if (vu.x !== undefined && !(vu.couvert && document.elementFromPoint(vu.x, vu.y) !== suivi.hote())) return [vu.x, vu.y];
      if (heure() > fin) throw new Manque(vu.couvert ? 'autre chose est posé par-dessus' : vu.nombre ? 'ce que nomme ce sélecteur ne se voit pas' : 'rien ne répond à ce sélecteur');
      await pause(100);
      suivi.arret();
    }
  }
  const sous = ([x, y]) => document.elementsFromPoint(x, y).find(e => e !== suivi.hote()) ?? document.documentElement; // le bandeau n'est pas à l'app

  // ── Les événements ──────────────────────────────────────────────────────────────────────────

  const commun = ([x, y], plus) => ({bubbles: true, cancelable: true, composed: true, view: f, clientX: x, clientY: y, screenX: x, screenY: y, ...plus});
  const souris = (cible, type, p, plus) => cible.dispatchEvent(new f.MouseEvent(type, commun(p, {detail: 1, ...plus})));
  function pointeur(cible, type, p, k = 0, plus = {}) {
    const bas = type !== 'pointerup' && type !== 'pointercancel';
    return cible.dispatchEvent(new f.PointerEvent(type, commun(p, {pointerId: POINTEUR + k, pointerType: doigts ? 'touch' : 'mouse', isPrimary: !k, width: 1, height: 1, pressure: bas ? 0.5 : 0, button: type === 'pointermove' ? -1 : 0, buttons: bas ? 1 : 0, ...plus})));
  }
  const toucher = (cible, type, leurs) => {
    const tous = leurs.map(([x, y], k) => new f.Touch({identifier: POINTEUR + k, target: cible, clientX: x, clientY: y, screenX: x, screenY: y, pageX: x + f.scrollX, pageY: y + f.scrollY})), la = type === 'touchend' ? [] : tous;
    return cible.dispatchEvent(new f.TouchEvent(type, {bubbles: true, cancelable: true, composed: true, touches: la, targetTouches: la, changedTouches: tous}));
  };

  // Une app retient souvent le pointeur d'un glissement (`setPointerCapture`) ; le navigateur refuse les nôtres, qu'il ne connaît pas. Le temps du geste, c'est nous
  // qui les retenons, et la suite va où l'app l'a demandé.
  async function retenir(faire) {
    const P = f.Element.prototype, noms = ['setPointerCapture', 'releasePointerCapture', 'hasPointerCapture'], avant = noms.map(n => Object.getOwnPropertyDescriptor(P, n)), pris = new Map();
    const notre = id => id >= POINTEUR && id < POINTEUR + 2, poser = (nom, notreFacon) => {
      const vrai = P[nom];
      Object.defineProperty(P, nom, {configurable: true, writable: true, value(id) { return notre(id) ? notreFacon(this, id) : vrai?.call(this, id); }});
    };
    poser(noms[0], (e, id) => { pris.set(id, e); });
    poser(noms[1], (e, id) => { if (pris.get(id) === e) pris.delete(id); });
    poser(noms[2], (e, id) => pris.get(id) === e);
    try { return await faire((k, sinon) => pris.get(POINTEUR + k) ?? sinon); } finally {
      noms.forEach((n, k) => { if (avant[k]) Object.defineProperty(P, n, avant[k]); else delete P[n]; });
    }
  }

  // Un ou deux doigts (ou la souris), posés, menés par `ici(part)` : leurs positions, de 0 à 1, puis levés. Rend ce qui était sous le premier, et
  // si un clic peut suivre : une app qui prend le toucher pour elle n'en veut pas.
  const mener = (ici, duree) => retenir(async retenu => {
    let la = ici(0);
    const cibles = la.map(sous), [cible] = cibles;
    const chacun = (type, p = la) => p.map((x, k) => pointeur(retenu(k, doigts ? cibles[k] : sous(x)), type, x, k));
    if (!doigts) { pointeur(cible, 'pointermove', la[0], 0, {buttons: 0, pressure: 0}); souris(cible, 'mouseover', la[0]); souris(cible, 'mousemove', la[0]); } // la souris y arrive d'abord
    suivi.pose();
    const libre = !chacun('pointerdown').includes(false);
    let clic = true;
    if (doigts) clic = toucher(cible, 'touchstart', la);
    else if (libre) { souris(cible, 'mousedown', la[0], {buttons: 1}); viser(cible); }
    try {
      for (const debut = heure(); duree;) {
        await tour();
        const part = Math.min(1, (heure() - debut) / duree);
        la = ici(part);
        chacun('pointermove');
        if (doigts) toucher(cible, 'touchmove', la);
        else if (libre) souris(sous(la[0]), 'mousemove', la[0], {buttons: 1});
        if (part === 1) break;
      }
    } finally { // jamais un doigt qui reste posé, même arrêté en route
      chacun('pointerup');
      if (doigts) clic = toucher(cible, 'touchend', la) && clic;
      else if (libre) souris(sous(la[0]), 'mouseup', la[0]);
    }
    return {cible, clic};
  });
  const viser = e => { const x = e.closest?.('a[href],button,input,select,textarea,[tabindex],[contenteditable=""],[contenteditable=true]'); if (x) x.focus({preventScroll: true}); else document.activeElement?.blur?.(); };

  async function roue(p, dy, plus = {}) {
    for (let k = 0; k < CRANS; k++) {
      const cible = sous(p), libre = cible.dispatchEvent(new f.WheelEvent('wheel', commun(p, {deltaX: 0, deltaY: dy / CRANS, deltaMode: 0, ...plus})));
      if (libre && !plus.ctrlKey) defilable(cible, dy)?.scrollBy({top: dy / CRANS, behavior: 'instant'});
      await tour();
    }
  }
  function defilable(e, dy) { // le plus proche qui peut encore défiler de ce côté
    for (; e && e !== document.body && e !== document.documentElement; e = e.parentElement) {
      if (/auto|scroll/.test(f.getComputedStyle(e).overflowY) && (dy < 0 ? e.scrollTop > 0 : e.scrollTop + e.clientHeight < e.scrollHeight - 1)) return e;
    }
    return document.scrollingElement ?? document.documentElement;
  }

  // ── Écrire ──────────────────────────────────────────────────────────────────────────────────

  function ecrire(texte) {
    let e = document.activeElement;
    while (e?.shadowRoot?.activeElement) e = e.shadowRoot.activeElement;
    if (document.execCommand?.('insertText', false, texte)) return;
    if (e.isContentEditable) throw new Manque('ce navigateur n\'écrit pas dans ce champ');
    // Une app qui suit ses champs (React) remplace leur `value` : on passe par celui du navigateur, puis on le lui dit.
    const P = e.tagName === 'TEXTAREA' ? f.HTMLTextAreaElement.prototype : f.HTMLInputElement.prototype, a = e.selectionStart ?? e.value.length, b = e.selectionEnd ?? a;
    Object.getOwnPropertyDescriptor(P, 'value').set.call(e, e.value.slice(0, a) + texte + e.value.slice(b));
    e.dispatchEvent(new f.InputEvent('input', {bubbles: true, composed: true, data: texte, inputType: 'insertText'}));
  }

  function touche(nom) {
    const [key, keyCode] = TOUCHES[nom], e = document.activeElement ?? document.body, dit = {key, code: key === ' ' ? 'Space' : key, keyCode, which: keyCode, bubbles: true, cancelable: true, composed: true, view: f};
    suivi.pose();
    const libre = e.dispatchEvent(new f.KeyboardEvent('keydown', dit)), bouton = e.matches?.('button,a[href],summary,input[type=button],input[type=submit],input[type=checkbox],input[type=radio]');
    if (libre) {
      if (nom === 'Entree' && e.tagName === 'INPUT' && !bouton) e.form?.requestSubmit?.();
      else if (nom === 'Entree' && bouton || nom === 'Espace' && bouton && e.tagName !== 'A') e.click();
      else if (nom === 'Entree' || nom === 'Espace') { if (champ(false)) ecrire(nom === 'Entree' ? '\n' : ' '); }
      else if (nom === 'Effacer') document.execCommand?.('delete');
      else if (nom === 'Tab') suivant(e);
    }
    e.dispatchEvent(new f.KeyboardEvent('keyup', dit));
  }
  function suivant(e) {
    const l = [...document.querySelectorAll('a[href],button,input:not([type=hidden]),select,textarea,summary,[tabindex]')].filter(x => !x.disabled && x.tabIndex >= 0 && x.getClientRects().length);
    l[(l.indexOf(e) + 1) % l.length]?.focus();
  }

  // ── Chaque geste ────────────────────────────────────────────────────────────────────────────

  async function taper(quoi) {
    const p = await lieu(quoi), {cible, clic} = await mener(() => [p], 0);
    if (!clic) return;
    if (doigts) { souris(cible, 'mousedown', p); viser(cible); souris(cible, 'mouseup', p); } // ce qu'un navigateur ajoute après un toucher
    if (cible.isConnected) souris(cible, 'click', p);
  }

  const FAIRE = {
    toucher: g => taper(g.ou),
    async glisser(g) {
      const a = await lieu(g.ou), b = await lieu(g.vers);
      await mener(t => [[a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]], g.duree);
    },
    async pincer(g) { // deux doigts ; à la souris, ce qu'un pavé tactile dit à une page : la molette, avec Ctrl
      const [x, y] = await lieu(g.ou);
      if (!doigts) return roue([x, y], -100 * Math.log(g.facteur), {ctrlKey: true});
      const de = g.facteur < 1 ? ECART / g.facteur : ECART, place = Math.min(1, Math.max(1, Math.min(x, f.innerWidth - x) - 2) / (de * Math.max(1, g.facteur)));
      await mener(t => { const d = de * place * (1 + (g.facteur - 1) * t); return [[x - d, y], [x + d, y]]; }, PINCER);
      return undefined;
    },
    async molette(g) { await roue(g.ou ? await lieu(g.ou) : [f.innerWidth / 2, f.innerHeight / 2], g.dy); },
    async saisir(g) {
      await taper(g.ou);
      if (!champ(g.remplacer)) throw new Manque('ce n\'est pas un champ où l\'on écrit');
      ecrire(g.texte);
    },
    async touche(g) { touche(g.touche); },
    async attendre(g) {
      if (typeof g.quoi === 'string') return lieu(g.quoi, 30_000);
      for (const fin = heure() + g.quoi; heure() < fin;) { await pause(Math.min(200, fin - heure())); suivi.arret(); }
      return undefined;
    },
  };

  return async g => {
    if (!Object.hasOwn(FAIRE, g.sorte)) throw new Manque('ce geste n\'existe pas');
    await FAIRE[g.sorte](g);
  };
}
