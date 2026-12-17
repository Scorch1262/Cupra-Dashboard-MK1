'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const da = w => w !== null && w !== undefined && w !== '';
const zahl = w => da(w) ? w.toLocaleString('de-DE') : '–';
const zeit = t => t ? new Date(t * 1000).toLocaleString('de-DE', {day:'2-digit', month:'2-digit', hour:'2-digit', minute:'2-digit'}) : '–';
const uhrzeit = t => new Date(t * 1000).toLocaleTimeString('de-DE', {hour:'2-digit', minute:'2-digit'});
const dauer = min => { const h = Math.floor(min / 60), m = Math.round(min % 60); return h ? `${h} h ${String(m).padStart(2,'0')} min` : `${m} min`; };
const feld = (name, wert) => da(wert) ? `<div><span>${name}</span><b>${esc(wert)}</b></div>` : '';
let tab = 'uebersicht', tage = 7, punkte = [], werte = [], gezeigt = '';

async function api(pfad, koerper){
  const opt = koerper === undefined ? undefined : {method:'POST', body:JSON.stringify(koerper),
    headers:{'X-Cupra-Dashboard':'1', 'Content-Type':'application/json'}};
  const r = await fetch(pfad, opt);
  const d = await r.json();
  if (!r.ok) throw new Error(d.fehler || 'Fehler ' + r.status);
  return d;
}

function ring(f){
  const u = 2 * Math.PI * 56, p = f.soc ?? 0, laedt = f.laden.laeuft;
  let ziel = '';
  if (da(f.laden.ziel)){
    const w = (f.laden.ziel / 100 * 360 - 90) * Math.PI / 180;
    ziel = `<line class="ziel" x1="${66 + 50 * Math.cos(w)}" y1="${66 + 50 * Math.sin(w)}" x2="${66 + 62 * Math.cos(w)}" y2="${66 + 62 * Math.sin(w)}"/>`;
  }
  return `<svg class="ring" viewBox="0 0 132 132"><circle class="bahn" cx="66" cy="66" r="56"/>
    <circle class="wert ${laedt ? 'laedt' : p <= 15 ? 'leer-fast' : ''}" cx="66" cy="66" r="56" transform="rotate(-90 66 66)" stroke-dasharray="${u}" stroke-dashoffset="${u * (1 - p / 100)}"/>
    ${ziel}<text x="66" y="71" font-size="24">${da(f.soc) ? f.soc + ' %' : '–'}</text><text class="unten" x="66" y="88">AKKU</text></svg>`;
}

const marke = (wert, gut, schlecht) => wert === null ? '' :
  `<span class="badge ${wert ? 'ok' : 'warn'}">${wert ? gut : schlecht}</span>`;
const mit = (wert, einheit) => da(wert) ? zahl(wert) + ' ' + einheit : null;
const janein = (wert, ja, nein) => wert === null ? null : wert ? ja : nein;

function karten(f){
  const l = f.laden, s = f.schloss, k = f.klima, a = f.akku, w = f.wartung;
  const akku = `<article class="panel ${l.laeuft ? 'laeuft' : ''}">
    <div class="kopf"><div><h2>${esc(f.name)}</h2><div class="sub">${f.vin_ende ? 'VIN …' + esc(f.vin_ende) : ''}</div></div>
      ${da(l.zustand) ? `<span class="badge ${l.laeuft ? 'ok' : l.zustand === 'Ladefehler' ? 'err' : ''}">${esc(l.zustand)}</span>` : ''}</div>
    <div class="haupt">${ring(f)}<div><div class="gross">${zahl(f.reichweite_km)} <small>km</small></div>
      <div class="klein">Reichweite</div>
      <div class="klein">${f.km_stand !== null ? 'Kilometerstand ' + zahl(f.km_stand) + ' km' : ''}</div></div></div></article>`;

  let gross = l.zustand || '–', klein = '';
  if (l.laeuft){
    gross = da(l.leistung_kw) ? zahl(l.leistung_kw) + ' kW' : 'Lädt';
    if (l.restzeit_min) klein = `noch ${dauer(l.restzeit_min)} · fertig gegen ${uhrzeit((f.stand_fahrzeug || Date.now() / 1000) + l.restzeit_min * 60)}`;
  }
  const laden = `<article class="panel"><h2>Laden</h2><div class="gross">${esc(gross)}</div><div class="klein">${esc(klein)}</div>
    <div class="kv">${feld('Ladeziel', mit(l.ziel, '%'))}${feld('Ladeart', l.art)}
      ${feld('Tempo', l.laeuft && l.tempo_kmh ? mit(l.tempo_kmh, 'km/h') : null)}
      ${feld('Stecker', janein(l.stecker, 'Eingesteckt', 'Nicht eingesteckt'))}
      ${feld('Steckerschloss', janein(l.stecker_verriegelt, 'Verriegelt', 'Offen'))}
      ${feld('Akku-Schonmodus', janein(l.schonmodus, da(l.schonziel) ? 'Ein (' + l.schonziel + ' %)' : 'Ein', 'Aus'))}</div></article>`;

  const marken = marke(s.verriegelt, 'Verriegelt', 'Nicht verriegelt') + marke(s.tueren_zu, 'Türen zu', 'Tür offen')
    + marke(s.fenster_zu, 'Fenster zu', 'Fenster offen') + marke(s.kofferraum_zu, 'Kofferraum zu', 'Kofferraum offen')
    + marke(s.haube_zu, 'Haube zu', 'Haube offen');
  const schloss = `<article class="panel"><h2>Fahrzeugzustand</h2>
    <div class="gross">${s.verriegelt === null ? '–' : s.verriegelt ? 'Abgeschlossen' : 'Offen'}</div>
    <div class="meldungen">${marken || '<span class="leer">Keine Angaben empfangen.</span>'}</div></article>`;

  const klima = `<article class="panel"><h2>Klima</h2><div class="gross">${esc(k.zustand || '–')}</div>
    <div class="kv">${feld('Innen', mit(k.innen, '°C'))}${feld('Außen', mit(k.aussen, '°C'))}
      ${feld('Scheibenheizung', janein(k.scheiben, 'Ein', 'Aus'))}</div></article>`;

  const temp = da(a.temp_min) && da(a.temp_max) ? `${zahl(a.temp_min)} – ${zahl(a.temp_max)} °C` : null;
  const technik = feld('Akkutemperatur', temp) + feld('Energie im Akku', mit(a.energie_kwh, 'kWh'))
    + feld('Nutzbar gesamt', mit(a.maximal_kwh, 'kWh')) + feld('12-V-Bordnetz', mit(a.bordnetz_v, 'V'))
    + feld('Inspektion in', mit(w.inspektion_tage, 'Tagen')) + feld('oder in', mit(w.inspektion_km, 'km'));
  const wartung = `<article class="panel"><h2>Akku und Wartung</h2>${technik ? `<div class="kv">${technik}</div>` : '<div class="leer">Keine Angaben empfangen.</div>'}</article>`;
  return akku + laden + schloss + klima + wartung;
}

function banner(texte, rot){
  $('banner').hidden = !texte.length;
  $('banner').className = 'banner' + (rot ? ' rot' : '');
  $('banner').textContent = texte.join(' · ');
}

async function laden(){
  try {
    const d = await api('api/data');
    $('version').textContent = 'MK1 · v' + d.version;
    $('uhr').textContent = new Date().toLocaleTimeString('de-DE');
    const texte = [];
    if (d.demo) texte.push('Demo-Modus: erfundene Daten.');
    if (d.fehler) texte.push(d.fehler + (d.abruf ? ' Angezeigt wird der Stand von ' + zeit(d.abruf) + '.' : ''));
    if (d.hinweis) texte.push(d.hinweis);
    banner(texte, !!d.fehler);
    const html = d.fahrzeug ? karten(d.fahrzeug) : `<div class="panel breitkarte"><h2>${d.eingerichtet ? 'Noch keine Daten' : 'Noch nicht eingerichtet'}</h2>
      <div class="leer">${d.eingerichtet ? 'Der erste Abruf läuft oder ist fehlgeschlagen.' : 'Unter „Einstellungen“ das Cupra-Konto eintragen oder eine Datei importieren.'}</div></div>`;
    if (html !== gezeigt) $('karten').innerHTML = gezeigt = html;   // sonst flackert das Fahrzeugbild
    const fuss = [];
    if (d.abruf) fuss.push('Abgerufen ' + zeit(d.abruf));
    if (d.fahrzeug && d.fahrzeug.stand_fahrzeug) fuss.push('Auto meldete zuletzt ' + zeit(d.fahrzeug.stand_fahrzeug));
    if (d.laeuft) fuss.push('Abruf läuft …');
    else if (d.naechste) fuss.push('Nächste ' + uhrzeit(Math.max(d.naechste, d.jetzt)));
    $('fuss').textContent = fuss.join(' · ');
    $('jetzt').hidden = d.demo || !d.eingerichtet;
  } catch (e) {
    banner(['Keine Verbindung zum Dashboard-Programm.'], true);
  }
}

function diagramm(){
  const svg = $('diagramm'), b = svg.clientWidth || 800, h = 240, l = 34, r = 8, o = 8, u = 22;
  svg.setAttribute('viewBox', `0 0 ${b} ${h}`);
  const bis = Date.now() / 1000, von = bis - tage * 86400;
  const x = t => l + (t - von) / (bis - von) * (b - l - r), y = v => o + (1 - v / 100) * (h - o - u);
  let s = [0,25,50,75,100].map(v => `<line class="gitter" x1="${l}" x2="${b - r}" y1="${y(v)}" y2="${y(v)}"/><text x="${l - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join('');
  const marken = b < 500 ? 3 : 6;
  for (let i = 0; i <= marken; i++){
    const t = von + (bis - von) * i / marken;
    const text = tage === 1 ? uhrzeit(t) : new Date(t * 1000).toLocaleDateString('de-DE', {day:'2-digit', month:'2-digit'});
    s += `<text x="${x(t)}" y="${h - 6}" text-anchor="${i === 0 ? 'start' : i === marken ? 'end' : 'middle'}">${text}</text>`;
  }
  let weg = '', vorher = null;
  for (const p of punkte){
    if (p.l && vorher && p.t - vorher.t < 3 * 3600)
      s += `<rect class="lade" x="${x(vorher.t)}" y="${o}" width="${Math.max(1, x(p.t) - x(vorher.t))}" height="${h - o - u}"/>`;
    weg += `${weg ? 'L' : 'M'}${x(p.t).toFixed(1)} ${y(p.soc).toFixed(1)}`;
    vorher = p;
  }
  s += `<path class="kurve" d="${weg}"/><line class="zeiger" id="zeiger" y1="${o}" y2="${h - u}" x1="-9" x2="-9"/>`;
  if (!punkte.length) s += `<text x="${b / 2}" y="${h / 2}" text-anchor="middle">Noch keine Werte in diesem Zeitraum.</text>`;
  svg.innerHTML = s;
  const zeigen = ev => {
    if (!punkte.length) return;
    const t = von + ((ev.clientX - svg.getBoundingClientRect().left) - l) / (b - l - r) * (bis - von);
    const p = punkte.reduce((a, c) => Math.abs(c.t - t) < Math.abs(a.t - t) ? c : a);
    $('zeiger').setAttribute('x1', x(p.t)); $('zeiger').setAttribute('x2', x(p.t));
    $('ablesen').textContent = `${zeit(p.t)} · ${p.soc} % · ${zahl(p.km)} km Reichweite` + (p.l && p.kw ? ` · ${zahl(p.kw)} kW` : '');
  };
  svg.onpointermove = svg.onpointerdown = zeigen;
}

async function verlauf(){
  const d = await api('api/verlauf?tage=' + tage);
  punkte = d.punkte;
  diagramm();
  $('ladungen').innerHTML = d.ladungen.length ? '<table class="tbl auto"><tr><th>Beginn</th><th>Dauer</th><th>Akku</th><th>Max.</th></tr>' +
    d.ladungen.map(v => `<tr><td>${zeit(v.start)}</td><td>${v.ende > v.start ? dauer((v.ende - v.start) / 60) : 'gerade begonnen'}</td><td>${v.von} → ${v.bis} %</td><td>${v.max_kw ? zahl(v.max_kw) + ' kW' : '–'}</td></tr>`).join('') + '</table>'
    : '<div class="leer">Noch kein Ladevorgang erfasst.</div>';
}

function zeigeWerte(){
  const q = $('suche').value.toLowerCase();
  const liste = werte.filter(w => w.name.toLowerCase().includes(q));
  $('rohwerte').innerHTML = liste.length ? '<table class="tbl">' + liste.map(w => `<tr><td>${esc(w.name)}</td><td class="w">${esc(w.wert)}</td><td class="z">${zeit(w.zeit)}</td></tr>`).join('') + '</table>'
    : '<div class="leer">Keine Werte.</div>';
}

async function konfig(){
  const d = await api('api/konfig');
  $('email').value = d.email; $('vin').value = d.vin; $('ordner').textContent = d.ordner;
  $('passwort').value = '';
  $('passwort').placeholder = d.passwort_da ? 'gespeichert – leer lassen zum Behalten' : '';
  $('intervall').innerHTML = d.intervalle.map(m => `<option value="${m}" ${m === d.intervall ? 'selected' : ''}>${m} Minuten</option>`).join('');
}

function meldung(id, text, art){ $(id).textContent = text; $(id).className = 'msg ' + (art || ''); }

let themen = [], themenHtml = '';

async function mqttStand(formular){
  const d = await api('api/mqtt'), k = d.konfig, z = d.zustand;
  if (formular){   // nur beim Öffnen und Speichern, sonst würden Eingaben überschrieben
    $('m-aktiv').checked = k.aktiv; $('m-retain').checked = k.retain;
    $('m-host').value = k.host; $('m-port').value = k.port; $('m-benutzer').value = k.benutzer; $('m-basis').value = k.basis;
    $('m-passwort').value = '';
    $('m-passwort').placeholder = k.passwort_da ? 'gespeichert – leer lassen zum Behalten' : '';
  }
  const [text, art] = !k.aktiv ? ['aus', ''] : z.verbunden ? ['verbunden', 'ok'] : z.fehler ? [z.fehler, 'err'] : ['verbindet …', 'warn'];
  $('m-status').textContent = text; $('m-status').className = 'badge ' + art;
  themen = d.themen;
  const html = themen.map((t, i) => `<tr class="${t.senden ? '' : 'ab'}"><td><label class="wahl"><input type="checkbox" data-nr="${i}" ${t.senden ? 'checked' : ''}>
    <span>${esc(t.name)}<br><span class="sub">${esc(t.voll)}</span></span></label></td><td class="w">${esc(t.wert ?? '–')}</td></tr>`).join('');
  if (html !== themenHtml) $('m-themen').innerHTML = themenHtml = html;
}

async function waehlen(namen, senden){
  try { await api('api/mqtt/auswahl', {themen: namen, senden}); meldung('m-wahlmeldung', 'Gespeichert.', 'ok'); }
  catch (e) { meldung('m-wahlmeldung', e.message, 'err'); themenHtml = ''; }
  await mqttStand(false);
}
$('m-themen').onchange = e => waehlen([themen[+e.target.dataset.nr].thema], e.target.checked);
$('m-alle').onclick = () => waehlen(themen.map(t => t.thema), true);
$('m-keine').onclick = () => waehlen(themen.map(t => t.thema), false);
$('m-speichern').onclick = async () => {
  try {
    await api('api/mqtt', {aktiv: $('m-aktiv').checked, retain: $('m-retain').checked, host: $('m-host').value,
      port: Number($('m-port').value), benutzer: $('m-benutzer').value, passwort: $('m-passwort').value, basis: $('m-basis').value});
    await mqttStand(true);
    meldung('m-meldung', 'Gespeichert.', 'ok');
  } catch (e) { meldung('m-meldung', e.message, 'err'); }
};

async function reiter(){
  try {
    if (tab === 'verlauf') await verlauf();
    if (tab === 'werte'){ werte = (await api('api/werte')).werte; zeigeWerte(); }
  } catch (e) { banner([e.message], true); }
}

document.querySelectorAll('[data-tab]').forEach(k => k.onclick = () => {
  tab = k.dataset.tab;
  document.querySelectorAll('[data-tab]').forEach(e => e.classList.toggle('on', e === k));
  document.querySelectorAll('main > section').forEach(e => e.hidden = e.id !== tab);
  if (tab === 'einstellungen') konfig().catch(e => meldung('konfigmsg', e.message, 'err'));
  if (tab === 'mqtt') mqttStand(true).catch(e => meldung('m-meldung', e.message, 'err'));
  reiter();
});
document.querySelectorAll('[data-tage]').forEach(k => k.onclick = () => {
  tage = +k.dataset.tage;
  document.querySelectorAll('[data-tage]').forEach(e => e.classList.toggle('on', e === k));
  reiter();
});
$('suche').oninput = zeigeWerte;
window.onresize = () => { if (tab === 'verlauf') diagramm(); };
$('jetzt').onclick = async () => {
  try { meldung('jetztmsg', (await api('api/aktualisieren', {})).meldung); }
  catch (e) { meldung('jetztmsg', e.message, 'err'); }
  setTimeout(() => { laden(); meldung('jetztmsg', ''); }, 4000);
};
$('speichern').onclick = async () => {
  try {
    await api('api/konfig', {email: $('email').value, passwort: $('passwort').value, vin: $('vin').value, intervall: +$('intervall').value});
    await konfig();
    meldung('konfigmsg', 'Gespeichert.', 'ok');
    setTimeout(laden, 1500);
  } catch (e) { meldung('konfigmsg', e.message, 'err'); }
};
$('datei').onchange = async () => {
  const meldungen = [];
  let art = 'ok';
  for (const datei of [...$('datei').files].sort((a, b) => a.name.localeCompare(b.name))){
    meldung('importmsg', 'Lade ' + datei.name + ' …');
    try {
      const r = await fetch('api/import', {method:'POST', body:datei,
        headers:{'X-Cupra-Dashboard':'1', 'X-Dateiname':encodeURIComponent(datei.name)}});
      const d = await r.json();
      if (!r.ok) throw new Error(datei.name + ': ' + d.fehler);
      meldungen.push(d.meldung);
    } catch (e) { meldungen.push(e.message); art = 'err'; }
  }
  meldung('importmsg', meldungen.join(' · '), art);
  $('datei').value = '';
  laden();
};

laden();
setInterval(laden, 5000);
setInterval(() => { if (tab === 'mqtt') mqttStand(false).catch(() => {}); }, 3000);
setInterval(() => { if (tab === 'verlauf') reiter(); }, 60000);
