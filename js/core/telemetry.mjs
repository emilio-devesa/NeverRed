/* NeverRed — telemetría: opt-in y cola local de eventos (A-04.1).
 * Apagada por defecto: `track()` no hace nada. La cola vive en memoria y se
 * envía por lotes al endpoint con allowlist del servidor. */
export function createTelemetry({ api, authHeaders, getCurrentUser, dialogs }) {
  let on = false;
  let asked = true; // si el servidor no dice lo contrario, no preguntar
  let queue = [];
  const consentModal = document.getElementById('consentModal');
  const telemetryModal = document.getElementById('telemetryModal');

  function track(event, props) {
    if (!on) return;
    queue.push({ event, props: props || {} });
    if (queue.length > 500) queue.splice(0, queue.length - 500);
  }

  async function flush() {
    if (!on || !queue.length || !getCurrentUser()) return;
    const batch = queue.splice(0, 100);
    try {
      const res = await fetch(api('/api/telemetry'), {
        method: 'POST', headers: authHeaders(), body: JSON.stringify({ events: batch }),
      });
      // 403 = consentimiento revocado en otro dispositivo: no reintentar.
      if (!res.ok && res.status !== 403) queue.unshift(...batch);
    } catch { queue.unshift(...batch); }
  }

  async function loadConsent() {
    on = false;
    asked = true;
    if (!getCurrentUser()) return;
    try {
      const res = await fetch(api('/api/telemetry-consent'), { headers: authHeaders() });
      const data = await res.json().catch(() => ({}));
      on = !!data.enabled;
      asked = !!data.asked;
    } catch {}
  }

  async function answer(enabled) {
    try {
      await fetch(api('/api/telemetry-consent'), {
        method: 'PUT', headers: authHeaders(),
        body: JSON.stringify({ enabled }),
      });
    } catch {}
    on = enabled;
    asked = true;
    if (!enabled) queue = [];
    dialogs.closeModal(consentModal);
  }

  function updateState() {
    const el = document.getElementById('telemetryState');
    if (el) el.textContent = 'Estado: ' + (on ? 'activada.' : 'desactivada.');
  }

  function reset() {
    queue = [];
    on = false;
    asked = true;
  }

  /** Cablea los botones de consentimiento y el panel de telemetría. */
  function bind() {
    document.getElementById('btnConsentYes').addEventListener('click', () => answer(true));
    document.getElementById('btnConsentNo').addEventListener('click', () => answer(false));

    document.getElementById('btnTelemetry').addEventListener('click', () => {
      document.getElementById('telemetryToggle').checked = on;
      dialogs.openModal(telemetryModal); updateState();
      document.getElementById('btnCloseTelemetry').focus();
    });
    document.getElementById('btnCloseTelemetry').addEventListener('click', () => dialogs.closeModal(telemetryModal));
    document.getElementById('btnForwardNow').addEventListener('click', async () => {
      const fwdP = document.getElementById('forwardState');
      fwdP.hidden = false; fwdP.textContent = 'Enviando…';
      try {
        const res = await fetch(api('/api/telemetry-forward'), { method: 'POST', headers: authHeaders() });
        const f = await res.json().catch(() => ({}));
        fwdP.textContent = !f.configured ? 'Sin receptor configurado.'
          : f.sent ? 'Enviado ✓ (o nada pendiente).'
          : 'No se pudo enviar; se reintentará solo.';
      } catch { fwdP.textContent = 'Fallo de envío; se reintentará solo.'; }
    });
    document.getElementById('telemetryToggle').addEventListener('change', async ev => {
      try {
        const res = await fetch(api('/api/telemetry-consent'), {
          method: 'PUT', headers: authHeaders(),
          body: JSON.stringify({ enabled: ev.target.checked }),
        });
        const data = await res.json().catch(() => ({}));
        on = !!data.enabled;
        if (!on) queue = [];
      } catch { ev.target.checked = on; }
      updateState();
    });

    setInterval(flush, 30000);
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'hidden') flush();
    });
    dialogs.registerModal(consentModal, telemetryModal);
  }

  return {
    track, flush, loadConsent, answer, updateState, reset, bind,
    get on() { return on; },
    get asked() { return asked; },
    consentModal,
  };
}
