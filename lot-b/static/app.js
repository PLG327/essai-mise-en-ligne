'use strict';
const $ = (s) => document.querySelector(s);
const el = (t, p = {}, ...e) => { const n = Object.assign(document.createElement(t), p); n.append(...e.filter((x) => x != null)); return n; };
const bilan = { b1: [], b2: [], b3: [], b4: { lus: [], manques: 0 }, b6: [], b7: [] };
const modele = () => (navigator.userAgent.match(/\(([^)]+)\)/) || [])[1] || 'inconnu';

async function api(methode, url, corps, entetes = {}) {
  const brut = corps instanceof Blob;
  const r = await fetch('api/' + url, { method: methode, headers: { 'X-Essai': '1', ...(corps ? { 'Content-Type': brut ? 'image/jpeg' : 'application/json' } : {}), ...entetes }, body: corps ? (brut ? corps : JSON.stringify(corps)) : undefined });
  const j = await r.json().catch(() => ({ message: 'Réponse illisible.' }));
  if (!r.ok) throw new Error(j.message || 'Une erreur est survenue.');
  return j;
}
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
const occupe = async (b, f) => { b.disabled = true; try { await f(); } finally { b.disabled = false; } };

/* Onglets */
function onglet() {
  const id = location.hash.slice(1) || 'planning';
  document.querySelectorAll('section').forEach((s) => s.classList.toggle('vu', s.id === id));
  document.querySelectorAll('nav a').forEach((a) => a.hash === '#' + id ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  if (id !== 'boite') arreterScan();
  if (id === 'controles' || id === 'boite') etatListe();
  scrollTo(0, 0);
}
addEventListener('hashchange', onglet);

/* B7. Photos allegees : redessiner la photo retire la position et les autres informations cachees */
async function ouvrirImage(f) {
  try { return await createImageBitmap(f, { imageOrientation: 'from-image' }); } catch (e) {
    const u = URL.createObjectURL(f);
    try { const i = new Image(); i.src = u; await i.decode(); return i; } finally { setTimeout(() => URL.revokeObjectURL(u), 1000); }
  }
}
async function alleger(source, maxi, poidsMax, cadre) {
  const w0 = source.naturalWidth || source.width, h0 = source.naturalHeight || source.height;
  const c = cadre || { x: 0, y: 0, w: w0, h: h0 };
  const k = Math.min(1, maxi / Math.max(c.w, c.h));
  const t = el('canvas', { width: Math.round(c.w * k), height: Math.round(c.h * k) });
  const g = t.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, t.width, t.height);
  g.imageSmoothingQuality = 'high'; g.drawImage(source, c.x, c.y, c.w, c.h, 0, 0, t.width, t.height);
  let q = 0.85, b;
  do { b = await new Promise((r) => t.toBlob(r, 'image/jpeg', q)); q -= 0.1; } while (poidsMax && b.size > poidsMax && q > 0.3);
  return { blob: b, w: t.width, h: t.height, w0, h0 };
}
/* Cherche une position GPS dans un JPEG. Renvoie true, false, ou null si le format n'est pas un JPEG. */
async function aPosition(blob) {
  const d = new DataView(await blob.arrayBuffer());
  if (d.byteLength < 4 || d.getUint16(0) !== 0xffd8) return null;
  let p = 2;
  while (p + 4 < d.byteLength && d.getUint8(p) === 0xff) {
    const m = d.getUint8(p + 1), n = d.getUint16(p + 2);
    if (m === 0xda) break;
    if (m === 0xe1 && d.getUint32(p + 4) === 0x45786966) {
      const b = p + 10, le = d.getUint16(b) === 0x4949, ifd = b + d.getUint32(b + 4, le), nb = d.getUint16(ifd, le);
      for (let i = 0; i < nb; i++) if (d.getUint16(ifd + 2 + i * 12, le) === 0x8825) {
        const g = b + d.getUint32(ifd + 10 + i * 12, le), ng = d.getUint16(g, le);
        for (let j = 0; j < ng; j++) if ([2, 4].includes(d.getUint16(g + 2 + j * 12, le))) return true;
      }
    }
    p += 2 + n;
  }
  return false;
}
const ko = (n) => Math.round(n / 1024) + ' Ko';
$('#f-photos').onchange = async (ev) => {
  bilan.b7 = []; $('#f-res').replaceChildren();
  for (const f of ev.target.files) {
    const boite = el('div', { className: 'fiche' }); $('#f-res').append(boite);
    try {
      const av = await aPosition(f), im = await ouvrirImage(f), r = await alleger(im, 800, 200 * 1024), ap = await aPosition(r.blob);
      const ok = r.blob.size < 200 * 1024 && ap === false;
      bilan.b7.push({ ok, avant: av, poids: r.blob.size });
      const img = el('img', { src: URL.createObjectURL(r.blob), alt: 'Photo allégée', style: 'max-width:100%;max-height:220px' });
      boite.append(img, el('p', {}, `${ko(f.size)} → ${ko(r.blob.size)}, ${r.w} × ${r.h}`),
        el('p', {}, `Position : ${av ? 'présente avant' : av === false ? 'déjà absente avant (retrait non prouvé)' : 'non lisible avant'}, ${ap ? 'PRÉSENTE après' : 'absente après'}. ${ok ? 'Réussi.' : 'Échec.'}`), el('p', { className: 'aide' }, "Vérifiez que l'image est dans le bon sens."));
    } catch (e) { bilan.b7.push({ ok: false }); boite.append('Photo illisible par ce navigateur.'); }
  }
};

/* B2. Cadrage */
let image = null, cadre = null, envoyee = null, urlPhoto = null;
const toile = $('#p-toile');
function dessiner() {
  const g = toile.getContext('2d'), k = toile.width / image.w, c = { x: cadre.x * k, y: cadre.y * k, w: cadre.w * k, h: cadre.h * k };
  g.drawImage(image.src, 0, 0, toile.width, toile.height); g.fillStyle = 'rgba(0,0,0,.55)';
  g.fillRect(0, 0, toile.width, c.y); g.fillRect(0, c.y + c.h, toile.width, toile.height); g.fillRect(0, c.y, c.x, c.h); g.fillRect(c.x + c.w, c.y, toile.width, c.h);
  g.strokeStyle = '#fff'; g.lineWidth = 3; g.strokeRect(c.x, c.y, c.w, c.h); g.fillStyle = '#fff';
  for (const [x, y] of [[c.x, c.y], [c.x + c.w, c.y], [c.x, c.y + c.h], [c.x + c.w, c.y + c.h]]) { g.beginPath(); g.arc(x, y, 13, 0, 7); g.fill(); }
}
$('#p-photo').onchange = async (ev) => {
  const f = ev.target.files[0]; ev.target.value = ''; if (!f) return;
  try {
    const s = await ouvrirImage(f); image = { src: s, w: s.naturalWidth || s.width, h: s.naturalHeight || s.height };
  } catch (e) { $('#p-etat').textContent = 'Photo illisible. Reprenez-la.'; return; }
  cadre = { x: image.w * 0.04, y: image.h * 0.04, w: image.w * 0.92, h: image.h * 0.92 };
  $('#p-etat').textContent = ''; $('#p-verif').hidden = true; $('#p-choix').hidden = true; $('#p-cadre').hidden = false;
  const l = Math.min($('main').clientWidth - 32, 600), h = Math.min(l * image.h / image.w, innerHeight * 0.62);
  toile.width = Math.round(h * image.w / image.h); toile.height = Math.round(h); dessiner();
};
let prise = null;
toile.onpointerdown = (e) => {
  const r = toile.getBoundingClientRect(), k = image.w / r.width, x = (e.clientX - r.left) * k, y = (e.clientY - r.top) * k;
  const coins = { hg: [cadre.x, cadre.y], hd: [cadre.x + cadre.w, cadre.y], bg: [cadre.x, cadre.y + cadre.h], bd: [cadre.x + cadre.w, cadre.y + cadre.h] };
  const [nom, dist] = Object.entries(coins).map(([n, c]) => [n, Math.hypot(c[0] - x, c[1] - y)]).sort((a, b) => a[1] - b[1])[0];
  prise = { coin: dist < 45 * k ? nom : 'tout', x, y, c: { ...cadre }, k }; toile.setPointerCapture(e.pointerId);
};
toile.onpointermove = (e) => {
  if (!prise) return;
  const r = toile.getBoundingClientRect(), dx = (e.clientX - r.left) * prise.k - prise.x, dy = (e.clientY - r.top) * prise.k - prise.y, c = prise.c, m = image.w * 0.15;
  const borne = (v, a, b) => Math.min(Math.max(v, a), b);
  if (prise.coin === 'tout') { cadre.x = borne(c.x + dx, 0, image.w - c.w); cadre.y = borne(c.y + dy, 0, image.h - c.h); } else {
    let x1 = c.x, y1 = c.y, x2 = c.x + c.w, y2 = c.y + c.h;
    if (prise.coin[1] === 'g') x1 = borne(x1 + dx, 0, x2 - m); else x2 = borne(x2 + dx, x1 + m, image.w);
    if (prise.coin[0] === 'h') y1 = borne(y1 + dy, 0, y2 - m); else y2 = borne(y2 + dy, y1 + m, image.h);
    cadre = { x: x1, y: y1, w: x2 - x1, h: y2 - y1 };
  }
  dessiner();
};
toile.onpointerup = toile.onpointercancel = () => { prise = null; };
const oublier = () => { image = null; envoyee = null; if (urlPhoto) URL.revokeObjectURL(urlPhoto); urlPhoto = null; $('#p-image').removeAttribute('src'); $('#p-liste').replaceChildren(); $('#p-verif').hidden = true; $('#p-cadre').hidden = true; $('#p-choix').hidden = false; };
$('#p-annuler').onclick = oublier;

/* Lecture : envoi, puis suivi. L'hebergeur coupe une demande sans reponse au bout de 30 secondes. */
async function lire(blob, dire, noms = prenoms, panne = false) {
  const connus = btoa(unescape(encodeURIComponent(JSON.stringify([...noms]))));
  const { id } = await api('POST', 'lecture', blob, { 'X-Connus': connus, ...(panne ? { 'X-Panne': '1' } : {}) });
  const t = Date.now(); let ratees = 0;
  for (;;) {
    await attendre(2000);
    let r; try { r = await api('GET', 'lecture/' + id); ratees = 0; } catch (e) { if (++ratees > 5) throw new Error('Connexion perdue. Reprenez la photo.'); continue; }
    if (r.etat === 'fini') return r;
    if (r.etat !== 'en cours') throw new Error(r.message);
    dire(`Lecture en cours, ${Math.round((Date.now() - t) / 1000)} secondes. Gardez cette page ouverte.`);
  }
}
const prenoms = new Set();
$('#p-lire').onclick = async () => {
  const r = await alleger(image.src, 1540, 0, cadre); envoyee = r.blob; $('#p-cadre').hidden = true;
  try {
    const res = await lire(envoyee, (t) => { $('#p-etat').textContent = t; });
    bilan.b1.push({ s: res.secondes, mo: res.memoire_mo }); $('#p-etat').textContent = `Lu en ${res.secondes} secondes.`; verifier(res);
  } catch (e) { $('#p-etat').textContent = e.message; $('#p-choix').hidden = false; }
};
function ligne(p) {
  const champ = (nom, cle, type, classe) => el('label', { className: classe || '' }, nom, el('input', { type, value: p[cle], oninput: (e) => { p[cle] = e.target.value; } }));
  const d = el('div', { className: 'passage' + (p.doutes.length ? ' doute' : '') });
  d.p = p;
  if (p.doutes.length) { const t = p.doutes.join(', '); d.append(el('p', {}, 'À vérifier : ' + t)); }
  d.append(champ('Date', 'date', 'date', 'j'), champ('Début', 'debut', 'time'), champ('Fin', 'fin', 'time'), el('div', { className: 'l2' }, champ('Prénom', 'prenom', 'text'), champ('Prestation', 'prestation', 'text')),
    el('button', { className: 'second', textContent: 'Retirer ce passage', onclick: () => d.remove() }));
  return d;
}
function verifier(res) {
  urlPhoto = URL.createObjectURL(envoyee); $('#p-image').src = urlPhoto; $('#p-verif').hidden = false; $('#p-vu').checked = false;
  const al = [...res.alertes]; if (!res.assurance) al.push('Assurance de lecture inconnue : vérifiez chaque ligne.');
  $('#p-alertes').replaceChildren(...al.map((t) => el('p', { className: 'alerte' }, t)));
  $('#p-liste').replaceChildren(...res.passages.map(ligne));
  $('#p-vu-l').hidden = !al.length && !res.passages.some((p) => p.doutes.length);
}
$('#p-ajout').onclick = () => $('#p-liste').append(ligne({ date: '', debut: '', fin: '', prenom: '', prestation: '', doutes: [] }));
$('#p-jeter').onclick = () => { oublier(); $('#p-etat').textContent = 'Rien n\'a été inscrit.'; };
$('#p-valider').onclick = (ev) => occupe(ev.target, async () => {
  const ps = [...$('#p-liste').children].map((d) => d.p);
  if (!$('#p-vu-l').hidden && !$('#p-vu').checked) { $('#p-etat').textContent = 'Comparez d\'abord les passages signalés, puis cochez la case.'; $('#p-vu').focus(); return; }
  if (!ps.length || ps.some((p) => !p.date || !p.debut || !p.fin || !p.prenom.trim() || p.fin <= p.debut)) { $('#p-etat').textContent = 'Complétez la date, les heures et le prénom de chaque passage.'; return; }
  try { const r = await api('POST', 'passages', { passages: ps }); ps.forEach((p) => prenoms.add(p.prenom.trim())); oublier(); $('#p-etat').textContent = `${r.inscrits} passages inscrits. Photo oubliée.`; } catch (e) { $('#p-etat').textContent = e.message; }
});

/* B2. Serie comparee a la reponse attendue */
const cle = (p) => [p.date, p.debut, p.fin, p.prenom.normalize('NFC')].join('|');
function comparer(attendus, lus) {
  const reste = new Map(); attendus.forEach((p) => reste.set(cle(p), (reste.get(cle(p)) || 0) + 1));
  let exacts = 0, caches = 0, signales = 0, inutiles = 0;
  for (const p of lus) {
    const n = reste.get(cle(p));
    if (n) { exacts++; reste.set(cle(p), n - 1); if (p.doutes.length) inutiles++; } else if (p.doutes.length) signales++; else caches++;
  }
  return { total: attendus.length, exacts, caches, signales, inutiles, manquants: Math.max(0, attendus.length - lus.length) };
}
$('#c-serie').onchange = async (ev) => {
  const fs = [...ev.target.files].sort((a, b) => a.name.localeCompare(b.name)), zone = $('#c-b2'); ev.target.value = '';
  const csv = (await (await fetch('static/attendu.csv')).text()).replace(/^\ufeff/, '').trim().split(/\r?\n/).slice(1).map((l) => l.split(';'));
  const t = el('tbody'); const info = el('p', { role: 'status' });
  zone.replaceChildren(info, el('table', {}, el('thead', {}, el('tr', {}, ...['Photo', 'Exacts', 'Faux cachés', 'Temps', 'Mémoire'].map((x) => el('th', {}, x)))), t));
  bilan.b2 = [];
  for (const f of fs) {
    const nom = (f.name.match(/planning_\d\d/) || [])[0], att = csv.filter((l) => l[0] === nom + '.jpg').map((l) => ({ date: l[1].split('/').reverse().join('-'), debut: l[2], fin: l[3], prenom: l[4] }));
    if (!att.length) { t.append(el('tr', {}, el('td', { colSpan: 5 }, f.name + ' : nom non reconnu'))); continue; }
    try {
      const r = await alleger(await ouvrirImage(f), 1540, 0), res = await lire(r.blob, (m) => { info.textContent = `${nom}. ${m}`; }, []), c = comparer(att, res.passages);
      c.alerte = res.alertes.length; bilan.b2.push(c); bilan.b1.push({ s: res.secondes, mo: res.memoire_mo });
      t.append(el('tr', {}, ...[nom.slice(-2), `${c.exacts}/${c.total}`, String(c.caches), res.secondes + ' s', res.memoire_mo + ' Mo'].map((x) => el('td', {}, x))));
    } catch (e) { bilan.b2.push({ total: att.length, exacts: 0, caches: 0, signales: 0, inutiles: 0, manquants: att.length, alerte: 1 }); t.append(el('tr', {}, el('td', {}, nom.slice(-2)), el('td', { colSpan: 4 }, e.message))); }
  }
  info.textContent = resumeB2();
};
const somme = (l, k) => l.reduce((a, x) => a + x[k], 0);
function resumeB2() {
  const b = bilan.b2; if (!b.length) return 'non fait';
  const e = somme(b, 'exacts'), t = somme(b, 'total'), c = somme(b, 'caches');
  const muets = b.filter((x) => x.manquants && !x.alerte).length;
  return `${e} exacts sur ${t} (${Math.round(1000 * e / t) / 10} %), ${c} faux non signalés, ${somme(b, 'signales')} faux signalés, ${somme(b, 'manquants')} manquants dont ${muets} photo(s) sans alerte, ${somme(b, 'inutiles')} exacts signalés pour rien. ${e / t >= 0.95 && !c && !muets ? 'Seuil atteint.' : 'Seuil non atteint.'}`;
}

/* B3. Effacement */
let tracee = null;
$('#c-trace').onchange = async (ev) => {
  const f = ev.target.files[0]; ev.target.value = ''; if (!f) return;
  const z = $('#c-b3'); tracee = (await alleger(await ouvrirImage(f), 1540, 0)).blob; $('#c-chercher').disabled = false;
  try { const r = await lire(tracee, (m) => { z.textContent = m; }, prenoms, $('#c-panne').checked); z.textContent = `Lecture réussie (${r.passages.length} passages, aucun inscrit). Cherchez maintenant les traces.`; } catch (e) { z.textContent = e.message + ' Cherchez maintenant les traces.'; }
};
$('#c-chercher').onclick = (ev) => occupe(ev.target, async () => {
  const z = $('#c-b3'); z.textContent = 'Recherche en cours.';
  try {
    const o = new Uint8Array(await tracee.arrayBuffer()); let s = ''; for (let i = 0; i < o.length; i += 8192) s += String.fromCharCode(...o.subarray(i, i + 8192));
    const r = await api('POST', 'trace', { mots: ['TRACE-B3', 'Gwenaëlle'], photo: btoa(s) });
    const t = `Base : ${r.base} trace. Fichiers : ${r.fichiers} trace sur ${r.lus} lus${r.non_lus ? `, ${r.non_lus} non lisibles` : ''}.`; bilan.b3.push(t); const ou = r.ou.length ? 'Trouvé dans : ' + r.ou.join(', ') : '';
    z.replaceChildren(el('p', {}, t), ou ? el('p', { className: 'alerte' }, ou) : '', el('p', { className: 'aide' }, 'Journaux : cherchez « TRACE-B3 » et « Gwenaëlle » dans les journaux de Scalingo.'));
  } catch (e) { z.textContent = e.message; }
});

/* B4. Boite */
let flux = null, scan = 0, debutScan = 0;
function cip13(txt) { /* carre de points GS1 : 01 + 0 + 13 chiffres. Lot, peremption et numero de serie sont ignores. */
  const m = String(txt).replace(/^\](d2|C1|Q3)/, '').replace(/^[\x1d\u241d]+/, '').match(/^\(?01\)?0(34009\d{8})/); return m ? m[1] : null;
}
async function lecteur() {
  if ('BarcodeDetector' in window) { try { if ((await BarcodeDetector.getSupportedFormats()).includes('data_matrix')) { const d = new BarcodeDetector({ formats: ['data_matrix'] }); return async (v) => (await d.detect(v)).map((c) => c.rawValue); } } catch (e) { /* bibliotheque ci-dessous */ } }
  ZXingWASM.prepareZXingModule({ overrides: { locateFile: () => new URL('static/zxing_reader.wasm', document.baseURI).href } });
  const t = el('canvas');
  return async (v) => {
    const c = Math.min(v.videoWidth, v.videoHeight); t.width = t.height = Math.min(c, 1000); const g = t.getContext('2d', { willReadFrequently: true });
    g.drawImage(v, (v.videoWidth - c) / 2, (v.videoHeight - c) / 2, c, c, 0, 0, t.width, t.height);
    return (await ZXingWASM.readBarcodes(g.getImageData(0, 0, t.width, t.height), { formats: ['DataMatrix'], tryHarder: true, maxNumberOfSymbols: 2 })).map((x) => x.text);
  };
}
function arreterScan() { scan++; if (flux) flux.getTracks().forEach((p) => p.stop()); flux = null; $('#b-video').hidden = true; }
$('#b-stop').onclick = arreterScan;
$('#b-scan').onclick = async () => {
  arreterScan(); const moi = scan; dire('');
  try { flux = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment', width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false }); } catch (e) { dire('Caméra non disponible. Tapez les 13 chiffres ou écrivez le nom.'); return; }
  const v = $('#b-flux'); v.srcObject = flux; $('#b-video').hidden = false; await v.play(); debutScan = performance.now();
  let lit; try { lit = await lecteur(); } catch (e) { arreterScan(); dire('Lecture du code impossible sur ce téléphone. Tapez les 13 chiffres.'); return; }
  while (moi === scan) {
    let codes = []; try { if (v.videoWidth) codes = await lit(v); } catch (e) { codes = []; }
    const c = codes.map(cip13).find(Boolean);
    if (c && moi === scan) { const s = (performance.now() - debutScan) / 1000; arreterScan(); if (navigator.vibrate) navigator.vibrate(60); $('#b-texte').value = c; await chercher(s); return; }
    await attendre(120);
  }
};
const dire = (...n) => $('#b-rep').replaceChildren(...n);
const mesures = () => { const l = bilan.b4.lus; return `${l.length} codes lus, ${bilan.b4.manques} non lus. Le plus long : ${l.length ? Math.max(...l).toFixed(1) : 0} s. ${l.filter((x) => x < 10).length} en moins de 10 s.`; };
async function chercher(secondes) {
  const t = $('#b-texte').value.trim(); if (!t) { dire('Écrivez un nom ou tapez les 13 chiffres.'); return; }
  let r; try { r = await api('POST', 'medicament', { texte: t }); } catch (e) { dire(e.message); return; }
  const fin = (nom) => { dire(el('div', { className: 'fiche' }, el('b', { className: 'n' }, nom), 'Nom retenu.')); $('#b-texte').value = ''; };
  if (r.type === 'code') {
    if (secondes != null) { bilan.b4.lus.push(secondes); $('#b-mesures').textContent = mesures(); }
    dire(el('div', { className: 'fiche' }, el('b', { className: 'n' }, r.nom), 'Est-ce bien le nom écrit sur la boîte ?', el('div', { className: 'rang' }, el('button', { textContent: 'Oui, valider', onclick: () => fin(r.nom) }), el('button', { className: 'second', textContent: 'Non', onclick: () => { $('#b-texte').value = ''; dire('Écrivez le nom lu sur la boîte.'); $('#b-texte').focus(); } }))));
  } else if (r.type === 'nom') {
    if (r.proposition) dire(el('div', { className: 'fiche' }, 'Vouliez-vous dire', el('b', { className: 'n' }, r.proposition + ' ?'), el('div', { className: 'rang' }, el('button', { textContent: 'Oui', onclick: () => fin(r.proposition) }), el('button', { className: 'second', textContent: 'Garder « ' + r.nom + ' »', onclick: () => fin(r.nom) }))));
    else dire(el('div', { className: 'fiche' }, el('b', { className: 'n' }, r.nom), el('button', { textContent: 'Valider ce nom', onclick: () => fin(r.nom) })));
  } else dire(r.message);
}
$('#b-ok').onclick = () => chercher(); $('#b-texte').onkeydown = (e) => { if (e.key === 'Enter') chercher(); };
$('#b-manque').onclick = () => { bilan.b4.manques++; $('#b-mesures').textContent = mesures(); };

/* B5. Liste officielle */
async function etatListe() {
  let e; try { e = await api('GET', 'liste'); } catch (x) { $('#c-liste').textContent = x.message; return; }
  const s = e.etat, texte = e.boites ? `Source : ${e.source}, mise à jour du ${s.date_presentations || 'date inconnue'}.` : 'Liste officielle absente.';
  $('#b-source').textContent = texte;
  $('#c-liste').replaceChildren(el('p', {}, texte), el('p', {}, `${e.boites} boîtes. Dernière vérification : ${(s.verifiee || 'jamais').replace('T', ' à ')}.`),
    ...(s.incident ? [el('p', { className: 'alerte' }, s.incident)] : []), ...(e.alerte_prete ? [] : [el('p', { className: 'alerte' }, 'Aucune adresse d\'alerte : un refus s\'affiche ici mais n\'est pas envoyé.')]),
    el('p', {}, e.lecture ? (e.lecture_prete ? 'Lecture des plannings : prête.' : 'Lecture des plannings : en démarrage.') : 'Lecture des plannings : arrêtée.'));
}
$('#c-maj').onclick = (ev) => occupe(ev.target, async () => { try { await api('POST', 'liste/maj'); } catch (e) { /* affiche par etatListe */ } await etatListe(); });
$('#c-tronque').onclick = (ev) => occupe(ev.target, async () => {
  let t; try { const r = await api('POST', 'liste/tronque'); t = `Fichier ${r.refuse ? 'refusé' : 'ACCEPTÉ'}, ancienne liste ${r.gardee ? 'gardée' : 'PERDUE'}, alerte ${r.alerte ? 'envoyée' : 'non envoyée'}.`; bilan.b5 = t; } catch (e) { t = e.message; }
  await etatListe(); $('#c-liste').append(el('p', {}, t));
});
$('#c-vider').onclick = async () => { try { await api('DELETE', 'passages'); $('#c-vider').textContent = 'Passages effacés'; } catch (e) { $('#c-vider').textContent = e.message; } };

/* B6. Retour dicte */
const phrases = ["Tout s'est bien passé, elle a mangé de bon appétit.", "Yanis est arrivé à l'heure et ils ont fait une petite promenade.", 'Je suis partie à seize heures quinze, la porte est fermée à clé.', 'Elle était fatiguée ce matin, nous avons fait la toilette au lavabo.', "Il ne reste plus de lait ni de pain, pensez à en racheter."];
let np = 0, t0 = 0;
const phrase = () => { $('#r-phrase').textContent = `${np + 1}. ${phrases[np]}`; };
$('#r-texte').onfocus = () => { if (!t0) { t0 = Date.now(); $('#r-temps').textContent = 'Le temps est parti.'; } };
function noterRetour(juste) {
  if (!t0 || !$('#r-texte').value.trim()) { $('#r-temps').textContent = 'Dictez d\'abord la phrase.'; return; }
  const s = Math.round((Date.now() - t0) / 1000), lieu = document.querySelector('[name=lieu]:checked').value;
  bilan.b6 = bilan.b6.filter((x) => x.n !== np + 1 || x.lieu !== lieu); bilan.b6.push({ n: np + 1, lieu, juste, s });
  $('#r-texte').value = ''; t0 = 0; np = (np + 1) % 5; phrase(); $('#r-temps').textContent = `Noté : ${s} secondes.`;
  $('#r-res').replaceChildren(...['Calme', 'Télévision'].map((l) => el('p', {}, resumeB6(l))));
}
const resumeB6 = (l) => { const x = bilan.b6.filter((y) => y.lieu === l); return `${l} : ${x.filter((y) => y.juste).length} justes sur ${x.length}${x.length ? `, au plus ${Math.max(...x.map((y) => y.s))} s` : ''}`; };
$('#r-juste').onclick = () => noterRetour(true); $('#r-corrige').onclick = () => noterRetour(false);

/* Bilan */
$('#c-bilan').onclick = async () => {
  const b1 = bilan.b1, b7 = bilan.b7;
  const t = ['Téléphone : ' + modele(), 'B1 : ' + (b1.length ? `${b1.length} lectures, de ${Math.min(...b1.map((x) => x.s))} à ${Math.max(...b1.map((x) => x.s))} s, ${Math.max(...b1.map((x) => x.mo))} Mo au plus` : 'non fait'),
    'B2 : ' + resumeB2(), 'B3 : ' + (bilan.b3.join(' / ') || 'non fait'), 'B4 : ' + mesures(), 'B5 : ' + (bilan.b5 || 'non fait'), 'B6 : ' + ['Calme', 'Télévision'].map(resumeB6).join(' ; '),
    'B7 : ' + (b7.length ? `${b7.filter((x) => x.ok).length} réussies sur ${b7.length}, dont ${b7.filter((x) => x.ok && x.avant).length} avec position présente avant` : 'non fait')].join('\n');
  const z = $('#c-texte'); z.hidden = false; z.value = t; try { await navigator.clipboard.writeText(t); $('#c-bilan').textContent = 'Bilan copié'; } catch (e) { z.select(); }
};
phrase(); onglet();
