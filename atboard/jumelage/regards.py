"""Les seuls scripts que le compagnon joue dans une page, écrits ici et nulle part ailleurs. Ce qu'un agent donne (un sélecteur, une longueur) leur arrive en
argument, jamais dans leur texte. Ils tournent à part du code de l'app : elle ne peut ni les voir, ni les changer."""

SCRIPTS = {
    # Le centre de ce que nomme un sélecteur, amené à l'écran ; `couvert` : autre chose est posé dessus.
    "ou": """(quoi, montrer) => {
  let lot;
  try { lot = document.querySelectorAll(quoi); } catch { return {erreur: 'sélecteur illisible'}; }
  const boite = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden' ? r : null; };
  const e = [...lot].find(boite);
  if (!e) return {nombre: lot.length};
  let r = boite(e);
  if (montrer && (r.top < 0 || r.left < 0 || r.bottom > innerHeight || r.right > innerWidth)) { e.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'}); r = boite(e) || r; }
  const x = Math.min(innerWidth - 1, Math.max(0, r.left + r.width / 2)), y = Math.min(innerHeight - 1, Math.max(0, r.top + r.height / 2)), la = document.elementFromPoint(x, y);
  return {nombre: lot.length, x, y, couvert: !!la && la !== e && !e.contains(la) && !la.contains(e)};
}""",
    # Après un toucher, avant de saisir : est-ce un champ ? Tout y choisir, s'il faut remplacer. Jamais ce qu'il contient.
    "champ": """(tout) => {
  let e = document.activeElement;
  while (e && e.shadowRoot && e.shadowRoot.activeElement) e = e.shadowRoot.activeElement;
  const champ = !!e && (e.isContentEditable || e.tagName === 'TEXTAREA' || (e.tagName === 'INPUT' && !['button', 'checkbox', 'color', 'file', 'image', 'radio', 'range', 'reset', 'submit'].includes(e.type)));
  if (champ && tout) { if (e.isContentEditable) getSelection().selectAllChildren(e); else e.select(); }
  return champ;
}""",
    # Ce que la page montre : son texte, et ce qui se touche. Un champ ne dit que son nom, jamais ce qu'on y a écrit.
    "lire": """(long, combien) => {
  const court = (t, n) => String(t || '').replace(/\\s+/g, ' ').trim().slice(0, n);
  const unique = s => { try { return document.querySelectorAll(s).length === 1; } catch { return false; } };
  const choix = e => {
    for (const a of ['id', 'data-testid', 'name', 'aria-label']) {
      const v = e.getAttribute(a), s = !v || v.length > 80 ? '' : a === 'id' ? `#${CSS.escape(v)}` : `${e.tagName.toLowerCase()}[${a}="${CSS.escape(v)}"]`;
      if (s && unique(s)) return s;
    }
    return '';
  };
  const lot = [];
  for (const e of document.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea, summary, canvas, [role=button], [role=link], [role=tab], [contenteditable=true]')) {
    if (lot.length >= combien) break;
    const r = e.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || r.bottom < 0 || r.right < 0 || r.top > innerHeight || r.left > innerWidth) continue;
    const champ = /^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName);
    lot.push({sorte: e.tagName.toLowerCase() + (e.tagName === 'INPUT' ? ` ${e.type}` : ''), nom: court(e.getAttribute('aria-label') || (champ ? (e.labels && e.labels[0] && e.labels[0].innerText) || e.placeholder : e.innerText) || e.title, 80),
      x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2), selecteur: choix(e)});
  }
  const texte = (document.body ? document.body.innerText : '').replace(/[ \\t]+/g, ' ').replace(/\\n\\s*\\n+/g, '\\n').trim();
  return {titre: court(document.title, 200), adresse: location.origin + location.pathname, texte: texte.slice(0, long), coupe: texte.length > long, a_toucher: lot, largeur: innerWidth, hauteur: innerHeight,
    echelle: devicePixelRatio, defile: Math.round(scrollY), haut: document.documentElement.scrollHeight, visible: document.visibilityState === 'visible', etat: document.readyState};
}""",
    # La carte graphique sert-elle ? Ce qu'en disent WebGL et `navigator.gpu`, comme à l'app.
    "carte": """async () => {
  const dit = {webgl: null, moteur: '', gpu: null, secours: false};
  try {
    const c = new OffscreenCanvas(1, 1), deux = c.getContext('webgl2'), g = deux || new OffscreenCanvas(1, 1).getContext('webgl');
    if (g) {
      const x = g.getExtension('WEBGL_debug_renderer_info');
      dit.webgl = deux ? 'WebGL 2' : 'WebGL 1';
      dit.moteur = String(g.getParameter(x ? x.UNMASKED_RENDERER_WEBGL : g.RENDERER) || '').slice(0, 200);
      const perdu = g.getExtension('WEBGL_lose_context');
      if (perdu) perdu.loseContext();
    }
  } catch { /* pas de WebGL ici */ }
  try {
    const a = navigator.gpu && await Promise.race([navigator.gpu.requestAdapter(), new Promise(f => setTimeout(f, 4000, null))]);
    if (a) {
      const i = a.info || {};
      dit.gpu = [i.vendor, i.architecture, i.description].filter(Boolean).join(' ').slice(0, 200) || 'oui';
      dit.secours = !!(a.isFallbackAdapter || i.isFallbackAdapter);
    }
  } catch { /* pas de navigator.gpu ici */ }
  return dit;
}""",
    # Une même heure dans la trace, dans la page et dans la session du Lab. `depart` : celui de la session, null si elle n'a pas commencé.
    "horloge": """() => {
  let s = null;
  try { s = JSON.parse(sessionStorage.getItem('atboard-lab-direct')); } catch { /* pas de session */ }
  const m = performance.mark('atboard-horloge');
  performance.clearMarks('atboard-horloge');
  return {quand: performance.timeOrigin + m.startTime, depart: s && typeof s.depart === 'number' ? s.depart : null, visible: document.visibilityState === 'visible'};
}""",
}  # fmt: skip
