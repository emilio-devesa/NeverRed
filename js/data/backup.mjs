/* NeverRed — exportación, importación y borrado de datos. */
import { NR } from '../core/nr.mjs';
import { MAX_FILE_MB, STORAGE_KEY } from '../core/constants.mjs';
import { payloadOf, repairDocument, validateDocument } from '../core/document.mjs';
import { t, tn } from '../i18n/i18n.mjs';

const CONFLICT_HELP = () => t('Hay dos copias distintas de tus datos. Elige cuál conservar en el aviso de la parte superior y repite la importación si hace falta.');
const SESSION_HELP = () => t('Tu sesión ha caducado y el archivo no se ha importado. Vuelve a entrar e inténtalo de nuevo.');
const OFFLINE_HELP = () => t('Sin conexión con el servidor no se puede guardar la copia previa, así que no se ha importado nada. Inténtalo de nuevo cuando vuelva la conexión.');

/** Celda de texto. Una hoja de cálculo ejecutaría como fórmula lo que empiece
 *  por estos caracteres: el apóstrofo lo deja como texto (S-14). */
function csvText(value) {
  const text = String(value ?? '');
  return `"${(/^[=+\-@\t\r\n]/.test(text) ? "'" : '') + text.replaceAll('"', '""')}"`;
}
const csvAmount = n => Number(n || 0).toFixed(2).replace('.', ',');

/** Balance de comprobación para hojas de cálculo en español: `;`, coma decimal
 *  y marca UTF-8, sin la que Excel rompe las tildes (D-54). */
export function trialBalanceCsv(accounts, totals) {
  const rows = [['codigo', 'cuenta', 'tipo', 'debe', 'haber', 'saldo'].map(csvText)];
  for (const a of accounts) {
    const sums = totals[a.id] || { debit: 0, credit: 0 };
    rows.push([csvText(a.code), csvText(a.name), csvText(a.type),
      csvAmount(sums.debit), csvAmount(sums.credit), csvAmount(NR.balanceOf(a, totals))]);
  }
  return '﻿' + rows.map(r => r.join(';')).join('\r\n');
}

/** Un número de asiento que se puede importar: los mismos que en la app nativa. */
const isEntryNumber = n => Number.isInteger(n) && n >= 1 && n <= 1e9;

/** Deja cada asiento importado con un número suyo y el contador por encima de todos: si no,
 *  los siguientes repetían los que ya había (D-149). Los repetidos y los que no valen se
 *  numeran tras los demás, por fecha. No va en `repairDocument()`: el servidor no lo exige,
 *  y cambiaría los números de libros ya guardados. */
function numberEntries(doc, notes) {
  const used = new Set(), loose = [];
  for (const e of doc.entries) {
    if (!e || typeof e !== 'object') continue; // lo rechaza la validación
    if (isEntryNumber(e.n) && !used.has(e.n)) used.add(e.n);
    else loose.push(e);
  }
  let last = 0;
  for (const n of used) last = Math.max(last, n);
  loose.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
  for (const e of loose) e.n = ++last;
  if (!isEntryNumber(doc.seq) || doc.seq <= last) doc.seq = last + 1;
  if (loose.length) {
    notes.push(tn(loose.length, '1 asiento tenía un número repetido o no válido y se ha vuelto a numerar.',
      '{n} asientos tenían un número repetido o no válido y se han vuelto a numerar.'));
  }
}

export function createBackup(ctx) {
  let lastExport = null; // segundos, 0 si nunca, null si no se sabe

  async function logExport() {
    // Marca la copia para el recordatorio (silencioso: no bloquea la descarga).
    // Si el servidor no la apunta, el aviso sigue ahí (D-55).
    try {
      const res = await fetch(ctx.api('/api/export-log'), { method: 'POST', headers: ctx.authHeaders() });
      if (!res.ok) return;
      lastExport = Math.floor(Date.now() / 1000);
      renderBackupReminder();
    } catch {}
  }

  /** `known` es la fecha que ya vino con la sesión; sin ella, se pide (D-111). */
  async function refreshBackupBanner(known = null) {
    if (!ctx.currentUser) return;
    lastExport = known;
    if (known === null) {
      try {
        const res = await fetch(ctx.api('/api/me'), { headers: ctx.authHeaders() });
        if (res.ok) lastExport = (await res.json()).last_export || 0;
      } catch {}
    }
    renderBackupReminder();
  }

  function renderBackupReminder() {
    const card = document.getElementById('backupCard');
    if (!card) return;
    const days = lastExport ? Math.floor((Date.now() / 1000 - lastExport) / 86400) : 999;
    if (lastExport === null || days < 30 || !ctx.state.entries.length) { card.hidden = true; return; }
    document.getElementById('backupText').textContent = lastExport
      ? t('Llevas {n} días sin exportar copia. Tarda 5 segundos.', { n: days })
      : t('Aún no has exportado ninguna copia. Tarda 5 segundos.');
    card.hidden = false;
  }

  function exportJson() {
    // El export sigue en decimales para que 2.8.0 pueda importarlo; el blob
    // interno del servidor es el que usa céntimos enteros (schema_version 2).
    const dump = { ...ctx.state, currency: ctx.state.user.currency, schema_version: 2, amount_unit: 'decimal' };
    const blob = new Blob([JSON.stringify(dump, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = `neverred-${ctx.todayISO()}.json`; a.click();
    URL.revokeObjectURL(a.href);
    ctx.track('export_json');
    if (!ctx.isDemo) ctx.track('hito_primera_copia');
    logExport();
  }

  /** Lee el archivo sobre una copia. Lanza un Error con el motivo si no vale. */
  function readImport(text, notes) {
    let data;
    try { data = JSON.parse(text); } catch { throw new Error(t('No es un archivo JSON.')); }
    if (!data || !Array.isArray(data.accounts) || !Array.isArray(data.entries)) {
      throw new Error(t('Faltan las cuentas o los asientos.'));
    }
    const format = data.schema_version;
    if (format !== undefined && (!Number.isInteger(format) || format < 1 || format > 2)) {
      throw new Error(t('Versión de formato no soportada.'));
    }
    // La versión 2 también existe en céntimos (documento interno): sin la unidad,
    // los importes podrían leerse multiplicados por cien (D-52).
    if (format === 2 && !data.amount_unit) throw new Error(t('Falta la unidad de los importes (amount_unit).'));
    if (data.amount_unit && data.amount_unit !== 'decimal') throw new Error(t('Unidad de importe no soportada.'));
    const next = repairDocument({
      user: { ...ctx.state.user },
      accounts: data.accounts,
      entries: data.entries,
      seq: data.seq,
      budgets: (data.budgets && typeof data.budgets === 'object') ? data.budgets : {},
      recurring: Array.isArray(data.recurring) ? data.recurring : [],
    }, notes);
    // La 2.9.2 y anteriores solo escribían la divisa dentro de `user` (D-50).
    next.user.currency = data.currency || (data.user && data.user.currency) || next.user.currency;
    numberEntries(next, notes);
    const problem = validateDocument(payloadOf(next));
    if (problem) throw new Error(problem);
    if (!canRender(next)) throw new Error(t('Contiene datos que la aplicación no puede mostrar.'));
    return next;
  }

  /** Prueba a pintar el documento y deja la pantalla como estaba. Es síncrono:
   *  no hay momento en que se pueda editar la copia de prueba. */
  function canRender(next) {
    const current = ctx.state;
    try {
      ctx.state = next;
      for (const name of ['dashboard', 'journal', 'ledger', 'accounts', 'reports']) ctx.views[name].render();
      return true;
    } catch { return false; }
    finally { ctx.state = current; ctx.renderAll(); }
  }

  /** Lo que se borra sigue en las copias que hace el servidor, y hay que decirlo antes (N-23). */
  const copiesKeep = () => (ctx.server.backup
    ? '\n\n' + t('Las copias de seguridad que ya se han hecho conservan estos datos hasta que se borran.') : '');

  const accountsText = n => tn(n, '{n} cuenta', '{n} cuentas');
  const entriesText = n => tn(n, '{n} asiento', '{n} asientos');
  const counts = doc => t('{a} y {b}', { a: accountsText(doc.accounts.length), b: entriesText(doc.entries.length) });

  /** Lo que trae el archivo y lo que se pierde, antes de confirmar (D-51). */
  function importSummary(next, unsaved, notes) {
    const dates = next.entries.map(e => e.date).sort();
    const range = dates.length
      ? t(', del {from} al {to}', { from: NR.fmtDateES(dates[0]), to: NR.fmtDateES(dates[dates.length - 1]) }) : '';
    return t('El archivo contiene:') + '\n• ' + accountsText(next.accounts.length) +
      '\n• ' + entriesText(next.entries.length) + range +
      '\n• ' + t('Divisa: {currency}', { currency: next.user.currency }) +
      (notes.length ? '\n\n' + t('Al leerlo se han corregido datos incompletos:') + '\n• ' + notes.join('\n• ') : '') +
      '\n\n' + t('Sustituirá toda tu contabilidad actual ({counts}). Antes se guardará una copia de lo que hay en el servidor, que podrás restaurar desde el historial.', { counts: counts(ctx.state) }) +
      (unsaved ? t('\n\n⚠︎ Tienes cambios que no se han guardado en el servidor: se perderán y esa copia no los incluye.') : '');
  }

  /** Guarda en el historial el estado del servidor (RC-19) o, si se da, `data`
   *  (D-103). Devuelve null si la copia está hecha; si no, 'session', 'offline' o
   *  el código del error. */
  async function takeSnapshot(reason = 'import', data = undefined) {
    try {
      const res = await fetch(ctx.api('/api/data/snapshots'), {
        method: 'POST', headers: ctx.authHeaders(),
        body: JSON.stringify({ reason, data }),
      });
      if (res.ok) return null;
      if (res.status === 401) { ctx.endSession(true); return 'session'; }
      return res.status;
    } catch {
      return 'offline';
    }
  }

  const snapshotHelp = failure => ({ session: SESSION_HELP(), offline: OFFLINE_HELP() }[failure] ||
    t('El servidor ha fallado al guardar la copia previa (error {code}) y no se ha importado nada. Tu archivo puede estar bien: inténtalo de nuevo más tarde.', { code: failure }));

  /** Importa sin tocar los datos actuales hasta saber que el archivo vale, que
   *  hay una copia previa y que el servidor lo acepta (D-38, D-51). Cada fallo
   *  dice su causa: solo se culpa al archivo si el problema está en él (D-53). */
  async function importJson(text) {
    const tell = message => ctx.showAlert(message, t('Importar'));
    const notes = [];
    let next;
    try { next = readImport(text, notes); }
    catch (e) {
      ctx.track('import_rechazado');
      await tell(t('Archivo no válido. ') + e.message + t('\n\nTus datos no han cambiado.'));
      return;
    }
    const user = ctx.currentUser;
    if (ctx.sync.conflict) { await tell(CONFLICT_HELP()); return; }
    if (ctx.sync.offline) { await tell(OFFLINE_HELP()); return; }
    const saved = await ctx.sync.flush();
    // Una sesión caducada ya ha cerrado la contabilidad: no hay nada que tocar.
    if (!user || ctx.currentUser !== user) return;
    if (!await ctx.showConfirm(importSummary(next, !saved, notes), {
      title: t('Importar'), ok: saved ? t('Sustituir mis datos') : t('Sustituir y perder los cambios'),
    })) return;
    if (ctx.currentUser !== user) return;
    const failure = await takeSnapshot();
    if (failure) { await tell(snapshotHelp(failure)); return; }
    if (ctx.currentUser !== user) return;
    const res = await ctx.sync.replace(payloadOf(next));
    // Tras un 401 no hay usuario: no se repone ni se pinta nada (S-18).
    if (ctx.currentUser !== user) { await tell(SESSION_HELP()); return; }
    if (res.kind === 'rejected') {
      ctx.track('import_rechazado');
      await tell(t('El servidor no ha aceptado la copia: ') + (res.error || `error ${res.status}`) + t('\n\nTus datos no han cambiado.'));
      return;
    }
    if (res.kind === 'conflict') { await tell(CONFLICT_HELP()); return; }
    ctx.state = next;
    if (res.kind === 'ok') {
      ctx.store.persist({ synced: true });
      ctx.sync.markSynced();
      ctx.renderAll();
      await tell(t('Datos importados correctamente.'));
    } else {
      // El dato está a salvo en este navegador, pero no consta que se haya
      // subido. No se puede afirmar que ya está sincronizado.
      ctx.save(); ctx.renderAll();
      await tell((res.status ? t('El servidor ha fallado (error {code}).', { code: res.status }) : t('Sin conexión con el servidor.')) + ' ' +
        t('Los datos del archivo están guardados solo en este navegador y se subirán cuando el servidor responda.'));
    }
    ctx.track('import_json', { n_asientos: next.entries.length });
  }

  function bind() {
    document.getElementById('btnBackupNow').addEventListener('click', () => {
      document.getElementById('btnExport').click();
    });
    document.getElementById('btnExport').addEventListener('click', exportJson);
    document.getElementById('btnImport').addEventListener('click', () => document.getElementById('fileImport').click());
    document.getElementById('fileImport').addEventListener('change', ev => {
      const f = ev.target.files[0]; if (!f) return;
      ev.target.value = '';
      if (f.size > MAX_FILE_MB * 1024 * 1024) { // leerlo entero podría colgar la página (D-108)
        ctx.showAlert(t('El archivo pesa demasiado: como máximo, {n} MB.', { n: MAX_FILE_MB }) + t('\n\nTus datos no han cambiado.'), t('Importar'));
        return;
      }
      const r = new FileReader();
      r.onload = () => importJson(r.result);
      r.onerror = () => ctx.showAlert(t('No se ha podido leer el archivo. Tus datos no han cambiado.'), t('Importar'));
      r.readAsText(f);
    });
    document.getElementById('btnCsvTrial').addEventListener('click', () => {
      const csv = trialBalanceCsv(ctx.state.accounts, ctx.totalsByAccount());
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
      a.download = `neverred-balance-${ctx.todayISO()}.csv`; a.click();
      URL.revokeObjectURL(a.href);
      ctx.track('informe_exportado_csv');
    });
    document.getElementById('btnWipe').addEventListener('click', async () => {
      if (!await ctx.showConfirm(t('¿Borrar TODOS los datos de NeverRed? El historial de versiones se vaciará y solo quedará una copia de lo que borras, que podrás restaurar desde «Historial de versiones».') + copiesKeep(), { title: t('Borrar todo'), ok: t('Borrar todo') })) return;
      // D-85: como al eliminar la cuenta, se pide la contraseña.
      // RC-18: datos y snapshots se borran juntos en el servidor; sin
      // conexión no se borra nada (no queda una purga pendiente ni copias
      // del estado supuestamente eliminado).
      const resumeSaving = () => { if (ctx.sync.hasUnsaved()) ctx.sync.queueSync(); };
      try {
        const answer = await ctx.twofactor.prove(t('Escribe tu contraseña actual para confirmar el borrado:'),
          { title: t('Borrar todo'), ok: t('Borrar todo'), okClass: 'btn danger' }, async proof => {
            // Un guardado en curso volvería a crear los datos después de borrarlos.
            await ctx.sync.settle();
            return fetch(ctx.api('/api/data'), {
              method: 'DELETE', headers: ctx.authHeaders(), body: JSON.stringify(proof),
            });
          });
        if (!answer) { resumeSaving(); return; }
        const { res, data: body } = answer;
        if (res.status === 401) { ctx.endSession(true); return; }
        if (!res.ok) {
          resumeSaving();
          await ctx.showAlert(res.status === 403 ? t('No se ha borrado nada: la contraseña no es correcta.')
            : (t(body.error) || t('No se pudo borrar: inténtalo de nuevo.')), t('Borrar todo'));
          return;
        }
        ctx.sync.etag = body.etag || null;
        ctx.sync.leaveOffline();
        ctx.sync.conflict = null;
        ctx.sync.markSynced();
        try { localStorage.removeItem(STORAGE_KEY); } catch {}
        ctx.store.forgetQuick();
        ctx.state = ctx.store.freshState('');
        ctx.save(); ctx.renderAll();
        await ctx.showAlert(t('Datos borrados. Se empieza de cero con el plan de cuentas base. Si te arrepientes, restaura la copia «Antes de borrar todo» desde «Historial de versiones».'), t('Borrar todo'));
      } catch {
        resumeSaving();
        await ctx.showAlert(t('Sin conexión con el servidor: no se ha borrado nada. Inténtalo de nuevo cuando vuelva la conexión.'), t('Borrar todo'));
      }
    });
  }

  return { bind, copiesKeep, exportJson, importJson, takeSnapshot, refreshBackupBanner, logExport, renderBackupReminder };
}
