// La page d'attente de « Tester » : l'onglet que le propriétaire vient d'ouvrir y patiente pendant que sa version se prépare, puis part vers l'app.
const moi = document.currentScript, ou = document.getElementById('ou'), {id, depart, partir} = moi.dataset;
const PAS = 2000, ESSAIS = 5; // ms entre deux demandes ; silences du service supportés d'affilée

async function demander() {
  let rates = 0;
  for (;;) {
    const r = await fetch(partir, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id, depart}), credentials: 'same-origin'}).catch(() => null);
    const dit = r ? await r.json().catch(() => ({})) : {};
    if (r?.status === 200) { ou.textContent = 'Elle s\'ouvre.'; location.replace(dit.ouvrir); return; }
    if (r && r.status < 500 && !r.ok || ++rates > ESSAIS && r?.status !== 202) { ou.textContent = `Pas de test : ${dit.erreur ?? 'le service ne répond pas'}.`; return; }
    if (r?.status === 202) { rates = 0; ou.textContent = `La version se prépare${dit.etape ? ` (${dit.etape})` : ''}… Elle s'ouvrira ici.`; }
    await new Promise(f => { setTimeout(f, PAS); });
  }
}
demander();
