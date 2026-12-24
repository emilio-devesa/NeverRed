/* NeverRed — telemetría: opt-in y cola local de eventos (A-04.1).
 * Apagada por defecto: `track()` no hace nada. La cola vive en memoria y se
 * envía por lotes al endpoint con allowlist del servidor. */
import { t } from '../i18n/i18n.mjs';
/** Tramo de una carga del libro (descarga + primer pintado): < 1 s, 1-3 s, > 3 s. */
export function loadBucket(ms) {
  return ms < 1000 ? 'carga_rapida' : ms <= 3000 ? 'carga_media' : 'carga_lenta';
}

/** Tramo de un guardado confirmado: < 0,5 s, 0,5-2 s, > 2 s. */
export function saveBucket(ms) {
  return ms < 500 ? 'guardado_rapido' : ms <= 2000 ? 'guardado_medio' : 'guardado_lento';
}

export function createTelemetry({ api, authHeaders, getCurrentUser, dialogs }) {
  let on = false;
  let known = false; // ¿se ha podido leer el consentimiento del servidor?
  let asked = true; // si el servidor no dice lo contrario, no preguntar
  let queue = [];
  let once = new Set(); // eventos ya registrados en esta sesión (trackOnce)
  const consentModal = document.getElementById('consentModal');
  const telemetryModal = document.getElementById('telemetryModal');

  function track(event, props) {
    if (!on) return;
    queue.push({ event, props: props || {} });
    if (queue.length > 500) queue.splice(0, queue.length - 500);
  }

  /** Como track, pero una sola vez por sesión: p. ej. «usó un filtro», que
   *  si no contaría cada pulsación de tecla. */
  function trackOnce(event) {
    if (!on || once.has(event)) return;
    once.add(event);
    track(event);
  }

  async function flush() {
    if (!on || !queue.length || !getCurrentUser()) return;
    const batch = queue.splice(0, 100);
    try {
      const res = await fetch(api('/api/telemetry'), {
        method: 'POST', headers: authHeaders(), body: JSON.stringify({ events: batch }),
      });
      // Solo se repite un fallo pasajero. Un 400 se repetiría siempre y
      // atascaría la cola (D-56); un 403 es un consentimiento revocado.
      if (res.status >= 500 || res.status === 429) queue.unshift(...batch);
    } catch { queue.unshift(...batch); }
  }

  async function loadConsent() {
    on = false;
    known = false;
    asked = true;
    if (!getCurrentUser()) return;
    try {
      const res = await fetch(api('/api/telemetry-consent'), { headers: authHeaders() });
      if (!res.ok) return;
      const data = await res.json();
      on = data.enabled === true;
      asked = !!data.asked;
      known = true;
    } catch {}
  }

  /** Cambia el consentimiento. El estado solo cambia si el servidor lo
   *  confirma: mostrar «desactivada» sin estarlo sería engañar (S-16). */
  async function setConsent(enabled) {
    try {
      const res = await fetch(api('/api/telemetry-consent'), {
        method: 'PUT', headers: authHeaders(),
        body: JSON.stringify({ enabled }),
      });
      const data = await res.json();
      if (!res.ok || data.enabled !== enabled) return false;
    } catch { return false; }
    on = enabled;
    known = true;
    asked = true;
    if (!on) queue = [];
    return true;
  }

  async function answer(enabled) {
    const saved = await setConsent(enabled);
    dialogs.closeModal(consentModal);
    if (!saved && getCurrentUser()) {
      await dialogs.showAlert(on
        ? t('No se ha podido guardar tu respuesta: el registro de uso sigue activado. Puedes cambiarlo en el menú de tu cuenta → Telemetría.')
        : t('No se ha podido guardar tu respuesta: el registro de uso sigue desactivado. Puedes cambiarlo en el menú de tu cuenta → Telemetría.'), t('Telemetría'));
    }
  }

  function updateState() {
    const el = document.getElementById('telemetryState');
    if (el) el.textContent = !known ? t('Estado: no se ha podido comprobar.') : (on ? t('Estado: activada.') : t('Estado: desactivada.'));
  }

  function reset() {
    queue = [];
    once = new Set();
    on = false;
    known = false;
    asked = true;
  }

  /** Cablea los botones de consentimiento y el panel de telemetría. */
  function bind() {
    document.getElementById('btnConsentYes').addEventListener('click', () => answer(true));
    document.getElementById('btnConsentNo').addEventListener('click', () => answer(false));

    document.getElementById('btnTelemetry').addEventListener('click', async () => {
      const toggle = document.getElementById('telemetryToggle');
      toggle.checked = on;
      dialogs.openModal(telemetryModal); updateState();
      document.getElementById('btnCloseTelemetry').focus();
      if (!known) { await loadConsent(); toggle.checked = on; updateState(); }
    });
    document.getElementById('btnCloseTelemetry').addEventListener('click', () => dialogs.closeModal(telemetryModal));
    document.getElementById('btnForwardNow').addEventListener('click', async () => {
      const fwdP = document.getElementById('forwardState');
      fwdP.hidden = false; fwdP.textContent = t('Enviando…');
      try {
        const res = await fetch(api('/api/telemetry-forward'), { method: 'POST', headers: authHeaders() });
        const f = await res.json().catch(() => ({}));
        fwdP.textContent = !res.ok ? (t(f.error) || t('No se pudo enviar; se reintentará solo.'))
          : !f.configured ? t('Sin receptor configurado.')
          : f.consent === false ? t('No se envía nada: el registro de uso está desactivado.')
          : f.discarded ? t('El receptor ha rechazado el lote y se ha descartado.')
          : f.sent ? t('Enviado ✓ (o nada pendiente).')
          : f.enroll === 'pending' ? t('Instalación pendiente de aprobación: todavía no se han enviado datos de uso.')
          : t('No se pudo enviar; se reintentará solo.');
      } catch { fwdP.textContent = t('Fallo de envío; se reintentará solo.'); }
    });
    document.getElementById('telemetryToggle').addEventListener('change', async ev => {
      const toggle = ev.target;
      const wanted = toggle.checked;
      toggle.disabled = true;
      const saved = await setConsent(wanted);
      toggle.disabled = false;
      toggle.checked = on;
      updateState();
      if (!saved) {
        document.getElementById('telemetryState').textContent +=
          ' ' + (wanted ? t('No se ha podido activar: inténtalo de nuevo.') : t('No se ha podido desactivar: inténtalo de nuevo.'));
      }
    });

    setInterval(flush, 30000);
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'hidden') flush();
    });
    dialogs.registerModal(consentModal, telemetryModal);
  }

  return {
    track, trackOnce, flush, loadConsent, answer, updateState, reset, bind,
    get on() { return on; },
    get asked() { return asked; },
    consentModal,
  };
}
