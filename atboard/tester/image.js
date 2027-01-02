// Une image de ce que montre la page, sans rien demander à personne : les surfaces de dessin lues juste après leur dessin, et l'interface redessinée d'après
// la page et ses styles. Ce n'est pas une capture d'écran : ce qui n'a pas pu se lire est compté et rendu avec elle, jamais passé sous silence.
//
// Aucun champ n'y montre ce qu'il contient, et ce qui vient d'être saisi n'y paraît pas en clair dans l'interface.
const COTE = 1600, OCTETS = 680_000, GUET = 1500, RELANCE = 250; // px du plus grand côté ; octets du JPEG, avant base64 ; ms à attendre un dessin, et avant d'en demander un
const ELEMENTS = 15_000, IMAGES = 200, FEUILLES = 4_000_000; // au-delà, l'interface n'est pas redessinée, ou l'est sans ces images ou ces styles
const MUETS = new Set(['button', 'submit', 'reset', 'checkbox', 'radio', 'range', 'color', 'image']); // ceux dont la valeur n'est pas écrite par quelqu'un
const POSE = ['position', 'top', 'left', 'right', 'bottom', 'width', 'height', 'margin', 'padding', 'border', 'border-radius', 'box-sizing', 'display', 'transform', 'transform-origin', 'opacity', 'z-index', 'object-fit', 'object-position', 'flex', 'align-self', 'justify-self', 'grid-area', 'filter', 'mix-blend-mode', 'visibility', 'float', 'vertical-align'];
const XHTML = 'http://www.w3.org/1999/xhtml';

export function brancher(o, suivi) {
  const {fenetre: f, plusTard} = o, {document} = f;
  const toile = (l, h) => Object.assign(document.createElement('canvas'), {width: Math.max(1, Math.round(l)), height: Math.max(1, Math.round(h))});
  const pause = ms => new Promise(r => { plusTard(r, ms); });
  const montre = e => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1 && r.bottom > 0 && r.right > 0 && r.top < f.innerHeight && r.left < f.innerWidth; };

  // Une seule couleur d'un bord à l'autre (noire, vide) : rien n'y a été dessiné, ou rien ne s'y lit. Lève si la surface est protégée.
  function unie(c) {
    const petite = toile(24, 24), g = petite.getContext('2d', {willReadFrequently: true});
    g.drawImage(c, 0, 0, 24, 24);
    const d = g.getImageData(0, 0, 24, 24).data;
    for (let k = 4; k < d.length; k++) if (Math.abs(d[k] - d[k % 4]) > 3) return false;
    return true;
  }

  // ── Les surfaces ────────────────────────────────────────────────────────────────────────────

  // Une surface 3D ne garde son dessin que jusqu'à la fin de l'image : il se copie dans la foulée de l'app (`apres`, dans lab/sonde.js).
  async function surfaces() {
    const lot = [...document.querySelectorAll('canvas, video')].filter(montre).map(e => ({e, copie: null, etat: 'vide'}));
    const copier = s => {
      const l = s.e.videoWidth ?? s.e.width, h = s.e.videoHeight ?? s.e.height;
      if (!l || !h) return;
      const part = Math.min(1, COTE / Math.max(l, h)), c = toile(l * part, h * part);
      try {
        c.getContext('2d').drawImage(s.e, 0, 0, c.width, c.height);
        const vide = unie(c);
        if (vide && s.copie) return;
        s.copie = c;
        s.etat = vide ? 'unie' : 'vue';
      } catch (e) { s.etat = e.name === 'SecurityError' ? 'protegee' : 'illisible'; }
    };
    const restent = () => lot.filter(s => s.etat === 'vide' || s.etat === 'unie');
    lot.forEach(copier);
    if (restent().length) {
      let occupe = false;
      o.apres = () => { if (!occupe) { occupe = true; try { restent().forEach(copier); } finally { occupe = false; } } };
      try {
        for (let t = 0; t < GUET && restent().length; t += 50) {
          if (t === RELANCE) f.dispatchEvent(new f.Event('resize')); // une carte au repos ne redessine pas d'elle-même
          await pause(50);
        }
      } finally { o.apres = () => {}; }
    }
    return lot;
  }

  // ── L'interface ─────────────────────────────────────────────────────────────────────────────

  function styles(manques) {
    let css = '';
    for (const s of [...document.styleSheets, ...document.adoptedStyleSheets ?? []]) {
      if (s.disabled) continue;
      try { for (const r of s.cssRules) css += `${r.cssText}\n`; } catch { manques.feuilles++; }
      if (css.length > FEUILLES) { manques.feuilles++; break; }
    }
    return css.replace(/:root\b/g, 'html').replace(/@font-face\s*{[^}]*}/g, () => { manques.polices++; return ''; }); // rien ne se charge dans une image ; `:root` y serait le SVG
  }

  function copieDe(image, l, h) { // ce qui est déjà à l'écran, en données ; null : il vient d'un autre site
    const part = Math.min(1, COTE / 2 / Math.max(l, h)), c = toile(l * part, h * part);
    try { c.getContext('2d').drawImage(image, 0, 0, c.width, c.height); return c.toDataURL(); } catch { return null; }
  }

  function interfaceDe(lot, manques) {
    const surface = new Map(lot.map(s => [s.e, s])), couvert = suivi.hote();
    let images = 0;
    const poser = (de, src, tout) => {
      const i = document.createElementNS(XHTML, 'img'), dits = f.getComputedStyle(de);
      for (const nom of ['class', 'id', 'alt', ...tout ? [] : ['width', 'height', 'style']]) if (de.hasAttribute(nom)) i.setAttribute(nom, de.getAttribute(nom));
      if (tout) i.setAttribute('style', POSE.map(p => `${p}:${dits.getPropertyValue(p)}`).join(';'));
      if (src) i.setAttribute('src', src);
      return i;
    };
    const copier = e => {
      if (e.nodeType === 3) return document.createTextNode(suivi.masquer(e.data).replace(/[^\t\n\r\u0020-\uD7FF\uE000-\uFFFD\u{10000}-\u{10FFFF}]/gu, ' '));
      if (e.nodeType !== 1 || e === couvert) return null;
      const nom = e.localName;
      if (/^(script|noscript|style|link|meta|base|template|object|embed|title)$/.test(nom)) return null;
      if (nom === 'iframe') { if (montre(e)) manques.cadres++; return null; }
      if (surface.has(e)) { const s = surface.get(e); return poser(e, s.etat === 'vue' ? s.copie.toDataURL() : '', true); }
      if (nom === 'img') {
        if (!montre(e) || !e.naturalWidth) return poser(e, '', false);
        const src = ++images <= IMAGES ? copieDe(e, e.naturalWidth, e.naturalHeight) : null;
        if (!src) manques.images++;
        return poser(e, src, true);
      }
      if (e.shadowRoot && montre(e)) manques.ombres++;
      const copie = document.createElementNS(e.namespaceURI, nom), champ = nom === 'textarea' || nom === 'input' && !MUETS.has(e.type) || e.isContentEditable;
      for (const {name, value, namespaceURI} of e.attributes) {
        if (/^on|^(src|srcset|href|action|nonce)$/i.test(name) && !(name === 'href' && value.startsWith('#')) || name === 'value' && champ) continue;
        if (!namespaceURI && /^[a-zA-Z_][\w.-]*$/.test(name)) copie.setAttribute(name, suivi.masquer(value));
      }
      if (nom === 'input' && e.checked) copie.setAttribute('checked', '');
      if (champ) return copie;
      for (const x of e.childNodes) { const y = copier(x); if (y) copie.appendChild(y); }
      const haut = e.scrollTop, gauche = e.scrollLeft, premier = copie.firstElementChild;
      if ((haut || gauche) && premier && e !== document.documentElement && e !== document.body) premier.setAttribute('style', `${premier.getAttribute('style') ?? ''};margin-top:${-haut}px;margin-left:${-gauche}px`);
      return copie;
    };
    const html = copier(document.documentElement), feuille = document.createElementNS(XHTML, 'style');
    feuille.textContent = `${styles(manques)}\n*,*::before,*::after{animation:none!important;transition:none!important}`;
    html.insertBefore(feuille, html.firstChild);
    const fond = e => e ? f.getComputedStyle(e).backgroundColor : '', vide = /^(transparent|rgba\(0, 0, 0, 0\)|)$/; // le fond de la page entière, que le navigateur prend à `html`, sinon à `body`
    html.setAttribute('style', `${html.getAttribute('style') ?? ''};min-height:${f.innerHeight}px;${vide.test(fond(document.documentElement)) ? `background-color:${fond(document.body)};` : ''}position:relative;top:${-f.scrollY}px;left:${-f.scrollX}px`);
    for (const e of document.querySelectorAll('body, body *')) if (/url\((?!["']?(data:|#))/.test(f.getComputedStyle(e).backgroundImage) && montre(e)) manques.fonds++;
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${f.innerWidth}" height="${f.innerHeight}"><foreignObject x="0" y="0" width="100%" height="100%">${new f.XMLSerializer().serializeToString(html)}</foreignObject></svg>`;
  }

  const charger = (src, patience = 8000) => Promise.race([
    new Promise((r, non) => { const i = new f.Image(); i.onload = () => r(i); i.onerror = () => non(new Error('illisible')); i.src = src; }),
    pause(patience).then(() => { throw new Error('trop long'); }),
  ]);

  // Ce que dessine `dessiner`, en pixels de la page : {octets (JPEG, base64), unie}. Lève si le navigateur juge que l'image pourrait trahir un autre site.
  function sortir(part, dessiner) {
    const c = toile(f.innerWidth * part, f.innerHeight * part), g = c.getContext('2d');
    g.setTransform(part, 0, 0, part, 0, 0);
    g.fillStyle = '#fff';
    g.fillRect(0, 0, f.innerWidth, f.innerHeight);
    dessiner(g);
    for (const q of [0.85, 0.6, 0.35]) {
      const url = c.toDataURL('image/jpeg', q);
      if (url.startsWith('data:image/jpeg') && url.length * 0.75 < OCTETS) return {octets: url.slice(url.indexOf(',') + 1), unie: unie(c)};
    }
    throw new Error('trop lourde');
  }

  // {octets, dit} ; `dit` : {fait, largeur, hauteur, interface, unie, raison, surfaces: [{largeur, hauteur, etat}], manques}.
  async function prendre() {
    const manques = {images: 0, fonds: 0, feuilles: 0, polices: 0, cadres: 0, ombres: 0}, lot = await surfaces(), part = Math.min(f.devicePixelRatio || 1, COTE / Math.max(f.innerWidth, f.innerHeight));
    const dit = {fait: false, largeur: Math.round(f.innerWidth * part), hauteur: Math.round(f.innerHeight * part), interface: false, unie: false, raison: '', manques, surfaces: lot.map(({e, etat}) => ({largeur: Math.round(e.clientWidth), hauteur: Math.round(e.clientHeight), etat}))};
    let prise = null;
    try {
      if (document.getElementsByTagName('*').length > ELEMENTS) throw new Error('trop d\'éléments');
      const vue = await charger(`data:image/svg+xml;charset=utf-8,${encodeURIComponent(interfaceDe(lot, manques))}`);
      prise = sortir(part, g => g.drawImage(vue, 0, 0, f.innerWidth, f.innerHeight));
      dit.interface = true;
    } catch (e) {
      dit.raison = e.name === 'SecurityError' ? 'ce navigateur n\'exporte pas l\'interface redessinée' : `l'interface ne s'est pas redessinée (${String(e.message).slice(0, 80)})`;
      const vues = lot.filter(s => s.etat === 'vue'); // à défaut de l'interface, ce qui est dessous
      if (vues.length) prise = sortir(part, g => { for (const {e: x, copie} of vues) { const r = x.getBoundingClientRect(); g.drawImage(copie, r.left, r.top, r.width, r.height); } });
    }
    return {octets: prise?.octets ?? '', dit: {...dit, fait: !!prise, unie: !!prise?.unie}};
  }

  return {prendre};
}
