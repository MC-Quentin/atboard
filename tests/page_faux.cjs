// La vraie page devant un service inventé, avec Node seul : un petit DOM, juste ce que la page emploie (ce n'est pas un
// navigateur : ni mise en page, ni styles, ni chargement). `repondre(adresse, options)` : sa réponse, une promesse, ou rien
// (objet vide). Un parcours rend en JSON ce qu'il a envoyé et montré ; lancé par test_page_modules.py.
const fs = require('fs'), path = require('path'), { pathToFileURL } = require('url');

const VIDES = new Set('area base br col embed hr img input link meta source track wbr'.split(' '));
const ENTITES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: '\u00a0' };
const lu = (t) => t.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (tout, e) => (e[0] !== '#' ? ENTITES[e] ?? tout : String.fromCodePoint(e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : +e.slice(1))));
const ecrit = (t, attribut) => String(t).replace(/&/g, '&amp;').replace(/\u00a0/g, '&nbsp;').replace(attribut ? /"/g : /[<>]/g, (c) => ({ '"': '&quot;', '<': '&lt;', '>': '&gt;' })[c]);
const tiret = (k) => 'data-' + k.replace(/[A-Z]/g, (c) => '-' + c.toLowerCase());

// ── Les événements ────────────────────────────────────────────────────────────────────────────
class Evenement {
  constructor(type, init = {}) { Object.assign(this, init, { type, bubbles: !!init.bubbles, cancelable: !!init.cancelable, defaultPrevented: false, target: null, currentTarget: null }); }
  preventDefault() { if (this.cancelable) this.defaultPrevented = true; }
  stopPropagation() { this.arrete = true; }
  stopImmediatePropagation() { this.arrete = this.net = true; }
}
class Cible {
  addEventListener(type, fn, options) { ((this.ecoutes ||= {})[type] ||= []).push({ fn, une: !!(options && options.once), aller: options === true || !!(options && options.capture) }); }
  removeEventListener(type, fn) { const l = (this.ecoutes || {})[type] || []; const i = l.findIndex((x) => x.fn === fn); if (i >= 0) l.splice(i, 1); }
  dispatchEvent(e) { // de la cible jusqu'à la fenêtre ; s'il ne remonte pas, seuls ses ancêtres qui écoutent à l'aller le voient
    e.target = this;
    const chemin = [];
    for (let n = this; n; n = n.parentNode || (n.nodeType === 9 ? n.defaultView : null)) chemin.push(n);
    for (const n of chemin) {
      const ici = e.bubbles || n === this;
      e.currentTarget = n;
      for (const x of ((n.ecoutes || {})[e.type] || []).filter((l) => ici || l.aller)) { if (x.une) n.removeEventListener(e.type, x.fn); x.fn.call(n, e); if (e.net) break; }
      if (ici && typeof n['on' + e.type] === 'function') n['on' + e.type](e);
      if (e.arrete) break;
    }
    return !e.defaultPrevented;
  }
}

// ── Les sélecteurs : #id, .classe, balise, [attribut(=valeur)], :checked, :first-child, :last-child, :not(…), « a b », « a > b », « a, b »
const MORCEAU = /^(?:([a-zA-Z*][\w-]*)|#([\w-]+)|\.([\w-]+)|\[\s*([\w-]+)\s*(?:([~^$*]?=)\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)'|([^\]\s]+)))?\s*\]|:([\w-]+)(?:\(((?:[^()]|\([^()]*\))*)\))?)/;
const connus = new Map();
function selecteur(texte) { // [[{ lien: ' ' | '>', tests: [fonction] }, …], …] : une liste par virgule, de gauche à droite
  if (connus.has(texte)) return connus.get(texte);
  const listes = [];
  let reste = texte.trim(), liste = [], lien = ' ';
  while (reste) {
    const tests = [];
    for (let m; (m = MORCEAU.exec(reste)); reste = reste.slice(m[0].length)) {
      const [, balise, id, classe, attribut, op, v1, v2, v3, pseudo, dans] = m, valeur = (v1 ?? v2 ?? v3 ?? '').replace(/\\(.)/g, '$1');
      if (balise) tests.push(balise === '*' ? () => true : (el) => el.localName === balise.toLowerCase());
      else if (id) tests.push((el) => el.id === id);
      else if (classe) tests.push((el) => el.classList.contains(classe));
      else if (attribut) tests.push(!op ? (el) => el.hasAttribute(attribut) : (el) => { const a = el.getAttribute(attribut); return a !== null && ({ '=': a === valeur, '^=': a.startsWith(valeur), '$=': a.endsWith(valeur), '*=': a.includes(valeur), '~=': a.split(/\s+/).includes(valeur) })[op]; });
      else if (pseudo === 'checked') tests.push((el) => (el.localName === 'option' ? el.selected : el.checked === true));
      else if (pseudo === 'first-child') tests.push((el) => !!el.parentNode && el.parentNode.children[0] === el);
      else if (pseudo === 'last-child') tests.push((el) => !!el.parentNode && el.parentNode.children.at(-1) === el);
      else if (pseudo === 'not') tests.push((el) => !el.matches(dans));
      else throw new Error(`sélecteur inconnu de ce faux DOM : « ${texte} »`);
    }
    if (!tests.length) throw new Error(`sélecteur illisible : « ${texte} »`);
    liste.push({ lien, tests });
    const suite = /^\s*([>,]?)\s*/.exec(reste);
    reste = reste.slice(suite[0].length);
    if (suite[1] === ',') { listes.push(liste); liste = []; lien = ' '; } else lien = suite[1] || ' ';
  }
  listes.push(liste);
  connus.set(texte, listes);
  return listes;
}
function tient(el, liste, k = liste.length - 1) { // l'élément répond-il au morceau k, et ses ancêtres à ceux d'avant ?
  if (!liste[k].tests.every((t) => t(el))) return false;
  if (!k) return true;
  for (let p = el.parentElement; p; p = p.parentElement) { if (tient(p, liste, k - 1)) return true; if (liste[k].lien === '>') return false; }
  return false;
}

// ── Les nœuds ─────────────────────────────────────────────────────────────────────────────────
class Noeud extends Cible {
  constructor(doc) { super(); this.ownerDocument = doc; this.parentNode = null; this.childNodes = []; }
  get parentElement() { return this.parentNode && this.parentNode.nodeType === 1 ? this.parentNode : null; }
  get isConnected() { for (let n = this; n; n = n.parentNode) if (n.nodeType === 9) return true; return false; }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes.at(-1) || null; }
  get children() { return this.childNodes.filter((n) => n.nodeType === 1); }
  get firstElementChild() { return this.children[0] || null; }
  get lastElementChild() { return this.children.at(-1) || null; }
  get nextElementSibling() { const l = this.parentNode ? this.parentNode.children : []; return l[l.indexOf(this) + 1] || null; }
  get previousElementSibling() { const l = this.parentNode ? this.parentNode.children : []; return l[l.indexOf(this) - 1] || null; }
  contains(n) { for (; n; n = n.parentNode) if (n === this) return true; return false; }
  remove() { if (this.parentNode) { this.parentNode.childNodes.splice(this.parentNode.childNodes.indexOf(this), 1); this.parentNode = null; } }
  pose(noeuds, avant) { // des nœuds ou du texte, devant le nœud `avant` (ou à la fin)
    for (const x of noeuds) {
      const n = typeof x === 'string' ? new Texte(this.ownerDocument || this, x) : x;
      n.remove();
      const i = avant ? this.childNodes.indexOf(avant) : -1;
      this.childNodes.splice(i < 0 ? this.childNodes.length : i, 0, n);
      n.parentNode = this;
    }
  }
  append(...x) { this.pose(x); }
  prepend(...x) { this.pose(x, this.firstChild); }
  appendChild(n) { this.pose([n]); return n; }
  before(...x) { this.parentNode.pose(x, this); }
  after(...x) { const suivant = this.parentNode.childNodes[this.parentNode.childNodes.indexOf(this) + 1]; this.parentNode.pose(x, suivant); }
  replaceWith(...x) { this.parentNode.pose(x, this); this.remove(); }
  get textContent() { return this.childNodes.map((n) => n.textContent).join(''); }
  set textContent(t) { this.vider(); if (t !== '' && t != null) this.pose([String(t)]); }
  vider() { for (const n of this.childNodes) n.parentNode = null; this.childNodes = []; }
  dedans(sortie = []) { for (const n of this.childNodes) if (n.nodeType === 1) { sortie.push(n); n.dedans(sortie); } return sortie; }
  querySelectorAll(s) { const listes = selecteur(s); return this.dedans().filter((el) => listes.some((l) => tient(el, l))); }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
}
class Texte extends Noeud {
  constructor(doc, data) { super(doc); this.data = data; this.nodeType = 3; }
  get textContent() { return this.data; }
  set textContent(t) { this.data = String(t); }
}

const REFLETS = ['hidden', 'disabled', 'open', 'multiple', 'required', 'readonly']; // présents ou absents
const TEXTES = { id: 'id', className: 'class', name: 'name', title: 'title', placeholder: 'placeholder', src: 'src', rel: 'rel', download: 'download', alt: 'alt' };
const NULS = ['offsetHeight', 'offsetWidth', 'offsetTop', 'offsetLeft', 'clientHeight', 'clientWidth', 'scrollHeight', 'scrollWidth']; // aucune mise en page ici

class Element extends Noeud {
  constructor(doc, balise) { super(doc); this.localName = balise.toLowerCase(); this.nodeType = 1; this.attrs = new Map(); this.scrollTop = this.scrollLeft = 0; }
  get tagName() { return this.localName.toUpperCase(); }
  get nodeName() { return this.tagName; }
  getAttribute(a) { return this.attrs.has(a) ? this.attrs.get(a) : null; }
  setAttribute(a, v) { this.attrs.set(a, String(v)); }
  removeAttribute(a) { this.attrs.delete(a); }
  hasAttribute(a) { return this.attrs.has(a); }
  toggleAttribute(a, force) { const mis = force ?? !this.attrs.has(a); if (mis) this.attrs.set(a, ''); else this.attrs.delete(a); return mis; }
  get dataset() {
    return (this.donnees ||= new Proxy({}, {
      get: (_, k) => (typeof k === 'string' && this.attrs.has(tiret(k)) ? this.attrs.get(tiret(k)) : undefined),
      set: (_, k, v) => { this.attrs.set(tiret(k), String(v)); return true; },
      has: (_, k) => this.attrs.has(tiret(k)),
      deleteProperty: (_, k) => { this.attrs.delete(tiret(k)); return true; },
      ownKeys: () => [...this.attrs.keys()].filter((a) => a.startsWith('data-')).map((a) => a.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())),
      getOwnPropertyDescriptor: (_, k) => (this.attrs.has(tiret(k)) ? { value: this.attrs.get(tiret(k)), enumerable: true, configurable: true, writable: true } : undefined)
    }));
  }
  get classList() {
    const el = this, lire = () => (el.attrs.get('class') || '').split(/\s+/).filter(Boolean), poser = (l) => el.attrs.set('class', l.join(' '));
    return { contains: (c) => lire().includes(c), add: (...c) => poser([...new Set([...lire(), ...c])]), remove: (...c) => poser(lire().filter((x) => !c.includes(x))),
      toggle(c, force) { const mis = force ?? !lire().includes(c); if (mis) this.add(c); else this.remove(c); return mis; }, get length() { return lire().length; }, [Symbol.iterator]: () => lire()[Symbol.iterator]() };
  }
  get style() { return (this.styles ||= Object.create({ setProperty(k, v) { this[k] = String(v); }, removeProperty(k) { delete this[k]; }, getPropertyValue(k) { return this[k] || ''; } })); }
  matches(s) { return selecteur(s).some((l) => tient(this, l)); }
  closest(s) { for (let el = this; el; el = el.parentElement) if (el.matches(s)) return el; return null; }
  get innerHTML() { return this.childNodes.map((n) => (n.nodeType === 3 ? ecrit(n.data) : n.outerHTML)).join(''); }
  set innerHTML(html) { this.vider(); lireHtml(String(html), this); }
  get outerHTML() {
    const debut = `<${this.localName}${[...this.attrs].map(([a, v]) => ` ${a}="${ecrit(v, true)}"`).join('')}>`;
    return VIDES.has(this.localName) ? debut : `${debut}${this.localName === 'textarea' ? ecrit(this.value) : this.innerHTML}</${this.localName}>`;
  }
  insertAdjacentHTML(ou, html) {
    const boite = new Element(this.ownerDocument, 'div');
    lireHtml(String(html), boite);
    const n = [...boite.childNodes];
    if (ou === 'beforeend') this.pose(n); else if (ou === 'afterbegin') this.pose(n, this.firstChild); else if (ou === 'beforebegin') this.before(...n); else this.after(...n);
  }
  // Les champs : ce qu'on y a écrit ou coché depuis prime sur ce que dit le HTML.
  get type() { return this.attrs.get('type') || { input: 'text', button: 'submit', textarea: 'textarea', select: 'select-one' }[this.localName] || ''; }
  set type(x) { this.attrs.set('type', String(x)); }
  get options() { return this.localName === 'select' ? this.querySelectorAll('option') : undefined; }
  get selected() { const s = this.closest('select'); return s ? s.options[s.selectedIndex] === this : this.attrs.has('selected'); }
  get selectedIndex() { const o = this.options; if (this.choisi !== undefined) return o.indexOf(this.choisi); const dit = o.filter((x) => x.attrs.has('selected')).at(-1); return dit ? o.indexOf(dit) : o.length ? 0 : -1; }
  set selectedIndex(i) { this.choisi = this.options[i] || null; }
  get value() {
    if (this.localName === 'select') { const o = this.options[this.selectedIndex]; return o ? o.value : ''; }
    if (this.localName === 'option') return this.attrs.has('value') ? this.attrs.get('value') : this.textContent;
    return this.ecrite ?? (this.localName === 'textarea' ? this.textContent.replace(/^\n/, '') : this.attrs.get('value') ?? (['checkbox', 'radio'].includes(this.type) ? 'on' : ''));
  }
  set value(v) {
    if (this.localName === 'select') { this.choisi = this.options.find((o) => o.value === String(v)) || null; return; }
    this.ecrite = String(v ?? '');
    this.selectionStart = this.selectionEnd = this.ecrite.length; // le curseur va au bout de ce qu'on vient d'y mettre
  }
  get checked() { return this.cochee ?? this.attrs.has('checked'); }
  set checked(v) {
    this.cochee = !!v;
    if (v && this.type === 'radio' && this.attrs.get('name')) for (const x of this.ownerDocument.querySelectorAll('input')) if (x !== this && x.type === 'radio' && x.attrs.get('name') === this.attrs.get('name')) x.cochee = false;
  }
  setSelectionRange(a, b) { this.selectionStart = a; this.selectionEnd = b; }
  select() { this.setSelectionRange(0, this.value.length); }
  set href(x) { this.attrs.set('href', String(x)); }
  get href() { const h = this.attrs.get('href'); return h == null ? '' : new URL(h, this.ownerDocument.defaultView.location.href).href; }
  get tabIndex() { return this.attrs.has('tabindex') ? +this.attrs.get('tabindex') : ['a', 'button', 'input', 'select', 'textarea', 'summary'].includes(this.localName) ? 0 : -1; }
  focus() { // seulement ce qui peut l'avoir ; l'ancien le perd d'abord
    const doc = this.ownerDocument, avant = doc.activeElement;
    if (this.tabIndex < 0 && !this.attrs.has('tabindex') || this.disabled || avant === this || !this.isConnected) return;
    if (avant && avant !== doc.body) avant.dispatchEvent(new Evenement('focusout', { bubbles: true }));
    doc.actif = this;
    this.dispatchEvent(new Evenement('focusin', { bubbles: true }));
  }
  blur() { if (this.ownerDocument.activeElement === this) { this.dispatchEvent(new Evenement('focusout', { bubbles: true })); this.ownerDocument.actif = null; } }
  click() { this.dispatchEvent(new Evenement('click', { bubbles: true, cancelable: true })); }
  showModal() { this.attrs.set('open', ''); }
  show() { this.attrs.set('open', ''); }
  close() { if (this.attrs.delete('open')) this.dispatchEvent(new Evenement('close')); }
  getBoundingClientRect() { return { x: 0, y: 0, top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0 }; }
  scrollIntoView() {} scrollTo() {} scrollBy() {} setPointerCapture() {} releasePointerCapture() {}
}
for (const a of REFLETS) Object.defineProperty(Element.prototype, a, { get() { return this.attrs.has(a); }, set(v) { if (v) this.attrs.set(a, ''); else this.attrs.delete(a); } });
for (const [p, a] of Object.entries(TEXTES)) Object.defineProperty(Element.prototype, p, { get() { return this.attrs.get(a) || ''; }, set(v) { this.attrs.set(a, String(v)); } });
for (const p of NULS) Object.defineProperty(Element.prototype, p, { get() { return 0; }, configurable: true });

class Document extends Noeud {
  constructor(fenetre) { super(null); this.nodeType = 9; this.defaultView = fenetre; this.hidden = false; this.visibilityState = 'visible'; this.titre = ''; }
  get documentElement() { return this.children[0]; }
  get head() { return this.querySelector('head'); }
  get body() { return this.querySelector('body'); }
  get title() { return this.titre; }
  set title(t) { this.titre = String(t); }
  get activeElement() { return this.actif && this.actif.isConnected ? this.actif : this.body; } // ce qui a quitté la page n'a plus rien
  createElement(balise) { return new Element(this, balise); }
  createTextNode(t) { return new Texte(this, String(t)); }
  getElementById(id) { return this.dedans().find((el) => el.id === id) || null; }
}

// Du HTML à des nœuds, sous `parent`. Une balise fermante ferme la plus proche du même nom ; `/>` ferme toute balise (les SVG).
const BALISE = /<!--[\s\S]*?-->|<![^>]*>|<\/([a-zA-Z][\w-]*)\s*>|<([a-zA-Z][\w-]*)((?:\s+[^\s=>/]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?)*)\s*(\/?)>/g;
function lireHtml(html, parent) {
  const doc = parent.ownerDocument || parent, pile = [parent];
  let ou = 0;
  const texte = (t) => { if (t) pile.at(-1).pose([new Texte(doc, lu(t))]); };
  for (const m of html.matchAll(BALISE)) {
    if (m.index < ou) continue; // dans un script : du texte
    texte(html.slice(ou, m.index));
    ou = m.index + m[0].length;
    if (m[1]) { const i = pile.findLastIndex((el) => el.localName === m[1].toLowerCase()); if (i > 0) pile.length = i; }
    else if (m[2]) {
      const el = new Element(doc, m[2]);
      for (const a of m[3].matchAll(/([^\s=>/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g)) el.attrs.set(a[1].toLowerCase(), lu(a[2] ?? a[3] ?? a[4] ?? ''));
      pile.at(-1).pose([el]);
      if (!m[4] && !VIDES.has(el.localName)) pile.push(el);
      if (el.localName === 'script') { const debut = ou; ou = html.indexOf('</script', debut); el.pose([new Texte(doc, html.slice(debut, ou))]); }
    }
  }
  texte(html.slice(ou));
}

class Garde { // localStorage, sessionStorage : ce qu'on y met se lit comme les clés de l'objet
  getItem(k) { return Object.hasOwn(this, k) ? this[k] : null; }
  setItem(k, v) { this[k] = String(v); }
  removeItem(k) { delete this[k]; }
  clear() { for (const k of Object.keys(this)) delete this[k]; }
  key(i) { return Object.keys(this)[i] ?? null; }
  get length() { return Object.keys(this).length; }
}

// L'adresse et l'historique de l'onglet, comme un navigateur les tient : `pushState` ajoute une étape, une adresse au fragment changé aussi (son
// état est vide), et `go` ne répond qu'après coup, par `popstate`, puis par `hashchange` si le fragment change.
function parcourir(fenetre, adresse, passe) {
  const lieu = { reload() {}, assign(x) { this.href = x; }, replace(x) { this.href = x; } }, etapes = passe || [{ etat: null, url: adresse }];
  let ici = etapes.length - 1, diese = '';
  const etre = (url) => { const u = new URL(url); for (const k of ['href', 'origin', 'protocol', 'host', 'hostname', 'pathname', 'search']) lieu[k] = u[k]; diese = u.hash; };
  const dire = (avant) => { fenetre.dispatchEvent(new Evenement('popstate', { state: fenetre.history.state })); if (avant !== diese) fenetre.dispatchEvent(new Evenement('hashchange')); };
  const ajouter = (etat, url) => { etapes.length = ici + 1; etapes.push({ etat, url }); ici += 1; etre(url); };
  const versUrl = (vers) => new URL(vers || lieu.href, lieu.href).href;
  Object.defineProperty(lieu, 'hash', { enumerable: true, get: () => diese, set(x) {
    const avant = diese, u = new URL(lieu.href);
    u.hash = x;
    if (u.hash === avant) return;
    ajouter(null, u.href);
    setTimeout(() => dire(avant), 0);
  } });
  fenetre.location = lieu;
  fenetre.history = {
    scrollRestoration: 'auto',
    get state() { return etapes[ici].etat; },
    get length() { return etapes.length; },
    pushState(etat, _, vers) { ajouter(structuredClone(etat), versUrl(vers)); },
    replaceState(etat, _, vers) { etapes[ici] = { etat: structuredClone(etat), url: versUrl(vers) }; etre(etapes[ici].url); },
    go(n) { setTimeout(() => { if (!n || !etapes[ici + n]) return; const avant = diese; ici += n; etre(etapes[ici].url); dire(avant); }, 0); },
    back() { this.go(-1); },
    forward() { this.go(1); }
  };
  etre(etapes[ici].url);
}

// La page ouverte : son HTML sans ses scripts ni ses styles (`entiere` : avec, à charger par l'appelant), la fenêtre et ce que le navigateur fournit d'ordinaire, posés pour les modules.
exports.navigateur = (html, adresse = 'https://dev.example.org/', entiere = false, passe = null) => {
  const fenetre = new Cible(), document = new Document(fenetre);
  lireHtml(entiere ? html : html.replace(/<script[^>]*>[\s\S]*?<\/script>|<link[^>]*>/g, ''), document);
  class Rien { observe() {} unobserve() {} disconnect() {} }
  class Image_ { set src(x) { this.adresse = x; } get src() { return this.adresse || ''; } }
  // L'image suivante vient tout de suite (requestAnimationFrame) : un parcours touche en quelques millisecondes ce qu'une main
  // touche bien après le dessin, la fiche ouverte pour de bon.
  Object.assign(fenetre, { window: fenetre, document, localStorage: new Garde(), sessionStorage: new Garde(), Event: Evenement, MouseEvent: Evenement, KeyboardEvent: Evenement, CustomEvent: Evenement, Image: Image_,
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }), getComputedStyle: () => new Proxy({}, { get: (_, k) => (k === 'getPropertyValue' ? () => '' : '') }),
    requestAnimationFrame: (f) => setTimeout(() => f(performance.now()), 0), cancelAnimationFrame: (n) => clearTimeout(n), scrollBy() {},
    scrollTo(x, y) { fenetre.scrollY = globalThis.scrollY = Math.max(0, (typeof x === 'object' ? x.top : y) || 0); },
    CSS: { escape: (x) => String(x).replace(/["\\\]]/g, '\\$&') }, ResizeObserver: Rien, IntersectionObserver: Rien, scrollY: 0, innerWidth: 390, innerHeight: 844 });
  parcourir(fenetre, new URL(adresse).href, passe);
  for (const [nom, value] of Object.entries(fenetre)) if (nom !== 'ecoutes') Object.defineProperty(globalThis, nom, { value, configurable: true, writable: true });
  return fenetre;
};

// Une branche part jugée, comme du vrai service, quel que soit l'état où le scénario l'a mise.
const { jugee } = require('./page_donnees.cjs');
exports.rendre = (body, status = 200) => ({ ok: status < 300, status, json: async () => {
  const dit = structuredClone(body);
  if (dit && Array.isArray(dit.branches)) dit.branches.forEach(jugee);
  return dit;
} });
exports.souffle = (ms = 5) => new Promise((ok) => setTimeout(ok, ms));
// Une horloge que le parcours avance lui-même : un garde-fou de 0,8 s se vérifie sans dépendre de la charge de la machine.
exports.horloge = () => { let t = Date.now(); Date.now = () => t; return (ms) => { t += ms; }; };

// `options` : { donnees : ce que rend /__versions/donnees, garde : ce que ce navigateur a retenu, onglet : cet onglet, adresse, passe : les étapes qu'il garde d'avant un rechargement, [{ etat, url }], installation : (I) => { … } qui
// règle l'installation de CET essai avant que la page ne la lise (un compte de plus, un module de moins…) }.
exports.ouvrir = async (page, repondre, options = {}) => {
  const window = exports.navigateur(fs.readFileSync(path.join(page, 'index.html'), 'utf8'), options.adresse, false, options.passe), donnees = options.donnees || {};
  for (const [cle, valeur] of Object.entries(options.garde || {})) window.localStorage.setItem(cle, valeur);
  for (const [cle, valeur] of Object.entries(options.onglet || {})) window.sessionStorage.setItem(cle, valeur);
  globalThis.fetch = (url, opts) => { try { return Promise.resolve(repondre(url, opts) || exports.rendre(url.endsWith('/donnees') ? donnees : {})); } catch (e) { return Promise.reject(e); } };
  const $ = (s) => window.document.querySelector(s), module = (nom) => import(pathToFileURL(path.join(page, `js/${nom}.js`)));
  const clic = async (s) => { if (!$(s)) throw new Error(`absent : ${s}`); $(s).click(); await exports.souffle(); };
  const ecrire = (s, valeur, genre = 'input') => { if (!$(s)) throw new Error(`absent : ${s}`); $(s).value = valeur; $(s).dispatchEvent(new Evenement(genre, { bubbles: true })); };
  const { INSTALLATION } = await module('installation');
  if (options.installation) options.installation(INSTALLATION);
  await module('main');
  await exports.souffle();
  const retour = async () => { if ($('#sheet-retour').hidden) throw new Error('aucun « Retour » dans cette fenêtre'); await clic('#sheet-retour'); await exports.souffle(); }; // le navigateur y revient un instant après
  return { window, donnees, $, clic, ecrire, retour, module, INSTALLATION };
};

exports.finir = (parcours) => parcours().then((x) => { console.log(JSON.stringify(x)); process.exit(0); }).catch((e) => { console.error(e); process.exit(1); });
