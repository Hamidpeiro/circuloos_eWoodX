/* eWoodX — optional Snapshot blanking UI.
 * Python owns acquisition, the countdown, persistence and projector restoration.
 * This module only presents the existing operational status and sends requests.
 */
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const ACTIVE = new Set(["REQUESTED", "ACQUIRING", "INSPECTING", "FINALIZING"]);
  const IDLE = new Set(["SCANNING", "PROJECTING"]);
  const PREVIEW_WAIT_MS = 4000;
  const PREVIEW_MAX_AGE_MS = 2400;
  const PREVIEW_GRACE_MS = 1000;
  const I18N = {
    en: {
      capture: "Capture", cancel: "Cancel", retry: "Retry Save", saving: "Saving…",
      cancelling: "Cancelling…", preparing: "Preparing preview", waiting: "Waiting for status",
      blanking: "Blanking projector", scanning: "Scanning", projecting: "Projecting",
      acquiring: "Acquiring snapshot", inspecting: "Inspect snapshot", paused: "Paused",
      requested: "Capture requested", retryReady: "Retry available", completing: "Awaiting Python",
      scanDetail: "Projector blank · live sensing preview",
      projectDetail: "Camera running · press Capture for a fresh scan",
      acquireDetail: "Wait for a fresh valid measurement",
      inspectDetail: "Inspect the frozen result; cancel if incorrect",
      saveDetail: "Finalizing the selected measurement in Python",
      cancelDetail: "Cancellation requested; awaiting Python status",
      retryDetail: "Previously inspected measurement retained for retry",
      preparingDetail: "Opening the Sensing view and checking live preview",
      waitDetail: "Waiting for confirmation from the sensing process",
      blankDetail: "Waiting for blanking acknowledgment and settling",
      pauseDetail: "Resume sensing before acquiring a snapshot",
      autoSave: "Auto-save in", retryPrompt: "Retry saving the previously selected snapshot? No new measurement will be acquired.",
      previewUnavailable: "Live preview unavailable. No capture request was sent.",
      previewLost: "Inspection view unavailable; requesting cancellation.",
      deliveryUnknown: "Capture delivery not confirmed. Check status or request cancellation.",
      cancelUnknown: "Cancellation delivery not confirmed. Retry Cancel if necessary.",
      cancelled: "Capture ended without a new saved entity.",
      unknown: "Capture outcome unconfirmed. Verify the last saved entity before retrying.",
      interrupted: "Sensing stopped or became unavailable. Capture outcome unconfirmed.",
      saved: "Entity saved", failed: "Snapshot error",
    },
    es: {
      capture: "Capturar", cancel: "Cancelar", retry: "Reintentar", saving: "Guardando…",
      cancelling: "Cancelando…", preparing: "Preparando vista", waiting: "Esperando estado",
      blanking: "Oscureciendo proyector", scanning: "Escaneando", projecting: "Proyectando",
      acquiring: "Adquiriendo captura", inspecting: "Revisar captura", paused: "En pausa",
      requested: "Captura solicitada", retryReady: "Reintento disponible", completing: "Esperando Python",
      scanDetail: "Proyector en negro · vista en directo",
      projectDetail: "Cámara activa · pulsa Capturar para un nuevo escaneo",
      acquireDetail: "Esperando una nueva medición válida",
      inspectDetail: "Revisa el resultado congelado; cancela si no es correcto",
      saveDetail: "Python está finalizando la medición seleccionada",
      cancelDetail: "Cancelación solicitada; esperando el estado de Python",
      retryDetail: "Medición anterior conservada para reintentar el guardado",
      preparingDetail: "Abriendo la vista de captura y comprobando la imagen",
      waitDetail: "Esperando confirmación del proceso de captura",
      blankDetail: "Esperando confirmación y estabilización del proyector",
      pauseDetail: "Reanuda la captura antes de adquirir otra medición",
      autoSave: "Guardado en", retryPrompt: "¿Reintentar guardar la captura anterior? No se adquirirá una medición nueva.",
      previewUnavailable: "Vista en directo no disponible. No se ha solicitado la captura.",
      previewLost: "Vista de inspección no disponible; solicitando cancelación.",
      deliveryUnknown: "Envío de captura no confirmado. Comprueba el estado o cancela.",
      cancelUnknown: "Envío de cancelación no confirmado. Reintenta si es necesario.",
      cancelled: "La captura terminó sin una nueva entidad guardada.",
      unknown: "Resultado no confirmado. Comprueba la última entidad antes de reintentar.",
      interrupted: "Captura detenida o no disponible. Resultado sin confirmar.",
      saved: "Entidad guardada", failed: "Error de captura",
    },
    nl: {
      capture: "Vastleggen", cancel: "Annuleren", retry: "Opnieuw opslaan", saving: "Opslaan…",
      cancelling: "Annuleren…", preparing: "Voorbeeld voorbereiden", waiting: "Wachten op status",
      blanking: "Projector verduisteren", scanning: "Scannen", projecting: "Projecteren",
      acquiring: "Momentopname maken", inspecting: "Momentopname controleren", paused: "Gepauzeerd",
      requested: "Opname aangevraagd", retryReady: "Opnieuw proberen", completing: "Wachten op Python",
      scanDetail: "Projector zwart · live weergave",
      projectDetail: "Camera actief · klik op Vastleggen voor een nieuwe scan",
      acquireDetail: "Wachten op een nieuwe geldige meting",
      inspectDetail: "Controleer het bevroren resultaat; annuleer indien onjuist",
      saveDetail: "Python voltooit de geselecteerde meting",
      cancelDetail: "Annulering aangevraagd; wachten op Python",
      retryDetail: "Vorige meting bewaard om opnieuw op te slaan",
      preparingDetail: "Scanweergave openen en livebeeld controleren",
      waitDetail: "Wachten op bevestiging van het scanproces",
      blankDetail: "Wachten op bevestiging en stabilisatie van de projector",
      pauseDetail: "Hervat het scannen voordat je een momentopname maakt",
      autoSave: "Automatisch opslaan over", retryPrompt: "De vorige momentopname opnieuw opslaan? Er wordt geen nieuwe meting gemaakt.",
      previewUnavailable: "Livebeeld niet beschikbaar. Geen opname aangevraagd.",
      previewLost: "Inspectieweergave niet beschikbaar; annulering aanvragen.",
      deliveryUnknown: "Opnameaanvraag niet bevestigd. Controleer de status of annuleer.",
      cancelUnknown: "Annulering niet bevestigd. Probeer indien nodig opnieuw.",
      cancelled: "Opname beëindigd zonder nieuwe opgeslagen entiteit.",
      unknown: "Resultaat niet bevestigd. Controleer de laatste entiteit voor een nieuwe poging.",
      interrupted: "Scannen gestopt of niet beschikbaar. Resultaat niet bevestigd.",
      saved: "Entiteit opgeslagen", failed: "Opnamefout",
    },
  };
  const t = key => I18N[document.documentElement.lang]?.[key] || I18N.en[key] || key;
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

  function create({ getProcessState, getConfiguredEnabled, getActionBusy, sendCommand, onChange, message }) {
    let status = null;
    let knownEnabled = null;
    let receivedAt = 0;
    let statusAgeMs = 0;
    let tracked = null;
    let notice = null;

    const ready = () => getProcessState() === "Ready";
    const inProgress = s => !!s?.snapshot_blanking_enabled &&
      (ACTIVE.has(s.snapshot_state) || (s.snapshot_state === "BLANKING" && s.snapshot_capture_requested));
    const reportTime = () => Number(status?.reported_at) || 0;

    function getState() {
      const enabled = !!tracked || (status
        ? status.snapshot_blanking_enabled === true
        : ready() && (knownEnabled ?? getConfiguredEnabled()));
      const phase = status?.snapshot_state || "WAITING";
      const active = !!tracked || inProgress(status);
      const preparing = tracked?.stage === "preparing";
      const finalizing = phase === "FINALIZING" || !!tracked?.retry;
      const cancelling = !!tracked?.cancelRequested;
      const retry = !!status?.snapshot_pending_retry && !active;
      const paused = !!status?.paused;
      const cancelMode = enabled && active && !finalizing && !preparing;
      const canCancel = cancelMode && ready() && !getActionBusy() && !paused && !cancelling;
      const canCapture = enabled && ready() && !getActionBusy() && !paused && !active &&
        status?.snapshot_blanking_enabled === true &&
        (status.snapshot_capture_available === true || (retry && IDLE.has(phase)));
      let label = retry ? "retry" : "capture";
      if (preparing) label = "preparing";
      else if (finalizing) label = "saving";
      else if (cancelMode) label = cancelling ? "cancelling" : "cancel";
      let stateLabel = "waiting", detail = "waitDetail";
      if (preparing) { stateLabel = "preparing"; detail = "preparingDetail"; }
      else if (cancelling) { stateLabel = "cancelling"; detail = "cancelDetail"; }
      else if (finalizing) { stateLabel = "saving"; detail = "saveDetail"; }
      else if (paused) { stateLabel = "paused"; detail = "pauseDetail"; }
      else if (phase === "INITIAL" || phase === "BLANKING") { stateLabel = "blanking"; detail = "blankDetail"; }
      else if (phase === "INSPECTING") { stateLabel = "inspecting"; detail = "inspectDetail"; }
      else if (phase === "ACQUIRING" || phase === "REQUESTED") { stateLabel = "acquiring"; detail = "acquireDetail"; }
      else if (active) { stateLabel = "requested"; detail = "waitDetail"; }
      else if (retry) { stateLabel = "retryReady"; detail = "retryDetail"; }
      else if (phase === "SCANNING") { stateLabel = "scanning"; detail = "scanDetail"; }
      else if (phase === "PROJECTING") { stateLabel = "projecting"; detail = "projectDetail"; }
      let remainingMs = null;
      const raw = status?.snapshot_inspection_remaining_ms;
      if (phase === "INSPECTING" && typeof raw === "number" && Number.isFinite(raw)) {
        remainingMs = Math.max(0, raw - statusAgeMs - Math.max(0, performance.now() - receivedAt));
        if (remainingMs === 0 && !cancelling) stateLabel = "completing";
      }
      const inspectionTimeMs = Number(status?.snapshot_inspection_time_ms) || 0;
      const noticeText = notice?.text || (!active ? status?.last_error : "") || "";
      const noticeError = notice ? notice.error : !!(!active && status?.last_error);
      return { enabled, active, phase, retry, cancelMode, canCancel, canCapture,
        canAct: canCancel || canCapture, buttonLabel: t(label), statusLabel: t(stateLabel),
        detail: t(detail), remainingMs, inspectionTimeMs, noticeText, noticeError };
    }

    function viewVisible() {
      return document.visibilityState === "visible" &&
        !$('sensingPane').classList.contains("hidden") &&
        $('settingsDrawer').classList.contains("hidden");
    }

    function previewReady() {
      const preview = window.eWoodXSensingViewer?.getPreviewState?.();
      return viewVisible() && preview?.active && preview.live &&
        typeof preview.frame_age_ms === "number" && preview.frame_age_ms <= PREVIEW_MAX_AGE_MS;
    }

    async function waitForPreview(req) {
      const until = performance.now() + PREVIEW_WAIT_MS;
      while (tracked === req && ready() && performance.now() < until) {
        if (previewReady()) return true;
        await sleep(100);
      }
      return false;
    }

    function newRequest(local, retry) {
      return { local, retry, stage: "preparing", beforeId: status?.last_finalized_entity_id || null,
        beforeSequence: Number(status?.last_saved_snapshot_sequence ?? -1), beforeError: status?.last_error || null,
        beforeReport: reportTime(), startedAt: performance.now(), seenActive: false,
        cancelRequested: false, cancelSent: false, cancelReport: 0, cancelAt: 0,
        guardAttempted: false, previewMissingSince: null };
    }

    function finish(outcome, text, error = false) {
      const req = tracked;
      tracked = null;
      notice = { text, error };
      message(text, error);
      window.dispatchEvent(new CustomEvent("ewoodx:snapshot-finish", {
        detail: { outcome, message: text, error, restoreView: outcome === "saved" && !!req?.local && !req.retry },
      }));
    }

    function reconcile() {
      const req = tracked;
      if (!req || !status || req.stage === "preparing" || reportTime() <= req.beforeReport) return;
      if (inProgress(status)) { req.seenActive = true; return; }
      if (!IDLE.has(status.snapshot_state) && !status.paused) return;
      const id = status.last_finalized_entity_id;
      const sequence = Number(status.last_saved_snapshot_sequence ?? -1);
      if (id && (id !== req.beforeId || sequence > req.beforeSequence)) {
        const warning = status.last_error;
        finish(warning ? "saved_warning" : "saved", `${t("saved")}: ${id}${warning ? " · " + warning : ""}`, !!warning);
        return;
      }
      if (status.last_error && (status.last_error !== req.beforeError || req.seenActive)) {
        finish("failed", `${t("failed")}: ${status.last_error}`, true);
        return;
      }
      if (req.seenActive) {
        finish(req.cancelRequested ? "cancelled" : "ended", t("cancelled"), !req.cancelRequested);
        return;
      }
      // A quick request/cancel can complete between stdout status reports.
      // Never claim a successful cancellation or save without composer evidence.
      if (req.cancelSent && reportTime() > req.cancelReport && performance.now() - req.cancelAt >= 1500) {
        finish("ended", t("cancelled"));
      } else if (req.stage === "delivered" && performance.now() - req.startedAt >= 20000) {
        finish("unknown", t("unknown"), true);
      }
    }

    function updateStatus(nextStatus, ageMs) {
      status = nextStatus || null;
      if (status) knownEnabled = status.snapshot_blanking_enabled === true;
      receivedAt = performance.now();
      statusAgeMs = Number.isFinite(ageMs) ? Math.max(0, ageMs) : 0;
      reconcile();
    }

    function reset() {
      if (tracked) finish("interrupted", t("interrupted"), true);
      status = null;
      knownEnabled = null;
      notice = null;
    }

    async function cancelCapture(reason = null) {
      if (!getState().canCancel) return false;
      const req = tracked || newRequest(false, false);
      if (!tracked) {
        req.stage = "delivered";
        req.seenActive = true;
        tracked = req;
      }
      req.cancelRequested = true;
      req.cancelReport = reportTime();
      req.cancelAt = performance.now();
      notice = reason ? { text: reason, error: true } : null;
      onChange();
      const accepted = await sendCommand("cancel-snapshot");
      if (tracked === req) {
        req.cancelSent = accepted;
        if (!accepted) {
          req.cancelRequested = false;
          notice = { text: t("cancelUnknown"), error: true };
          message(notice.text, true);
        }
        onChange();
      }
      return accepted;
    }

    async function captureOrCancel() {
      const ui = getState();
      if (ui.canCancel) return cancelCapture();
      if (!ui.canCapture) return false;
      if (ui.retry && !window.confirm(t("retryPrompt"))) return false;
      const req = newRequest(true, ui.retry);
      tracked = req;
      notice = null;
      onChange();
      if (!req.retry) {
        // Synchronous event: app.js changes view BEFORE sending the command.
        window.dispatchEvent(new CustomEvent("ewoodx:snapshot-start"));
        const available = await waitForPreview(req);
        if (tracked !== req) return false;
        if (!available) {
          finish("failed", t("previewUnavailable"), true);
          onChange();
          return false;
        }
      }
      if (tracked !== req || !ready()) return false;
      req.beforeReport = reportTime();
      req.beforeId = status?.last_finalized_entity_id || null;
      req.beforeSequence = Number(status?.last_saved_snapshot_sequence ?? -1);
      req.beforeError = status?.last_error || null;
      req.startedAt = performance.now();
      req.stage = "sending";
      onChange();
      const accepted = await sendCommand("capture-snapshot");
      if (tracked === req) {
        req.stage = "delivered";
        if (!accepted) {
          notice = { text: t("deliveryUnknown"), error: true };
          message(notice.text, true);
        }
        onChange();
      }
      return accepted;
    }

    function guardPreview() {
      const req = tracked;
      // Best-effort UI safeguard only. Cannot stop a Python deadline if the browser dies.
      if (!req?.local || req.retry || req.stage !== "delivered" || req.guardAttempted ||
          !getState().canCancel) return;
      let shouldCancel = !viewVisible();
      if (!shouldCancel && (!status || status.snapshot_state === "INSPECTING") && !previewReady()) {
        if (req.previewMissingSince === null) req.previewMissingSince = performance.now();
        shouldCancel = performance.now() - req.previewMissingSince >= PREVIEW_GRACE_MS;
      } else if (!shouldCancel) {
        req.previewMissingSince = null;
      }
      if (shouldCancel) {
        req.guardAttempted = true;
        void cancelCapture(t("previewLost"));
      }
    }

    function render() {
      const ui = getState();
      $("snapshotInspectionBanner").classList.toggle("hidden", !ui.enabled);
      $("sensingPane").classList.toggle("snapshot-ui-visible", ui.enabled);
      if (!ui.enabled) return;
      const label = $("snapshotInspectionState");
      if (label.textContent !== ui.statusLabel) label.textContent = ui.statusLabel;
      $("snapshotInspectionDetail").textContent = ui.detail;
      $("snapshotInspectionNotice").textContent = ui.noticeText;
      $("snapshotInspectionNotice").classList.toggle("snapshot-error", ui.noticeError);
      $("snapshotInspectionNotice").classList.toggle("hidden", !ui.noticeText);
      const counting = ui.remainingMs !== null && ui.phase === "INSPECTING";
      $("snapshotInspectionCountdown").textContent = counting ? `${t("autoSave")} ${Math.ceil(ui.remainingMs / 100) / 10}s` : "";
      $("snapshotInspectionProgress").classList.toggle("hidden", !counting);
      $("snapshotInspectionFill").style.width = counting && ui.inspectionTimeMs > 0
        ? `${Math.max(0, Math.min(100, ui.remainingMs / ui.inspectionTimeMs * 100))}%` : "0%";
    }

    // Countdown interpolation only; it never commits a snapshot in JavaScript.
    setInterval(() => {
      if (tracked || status?.snapshot_state === "INSPECTING") {
        onChange();
        guardPreview();
      }
    }, 200);
    document.addEventListener("visibilitychange", guardPreview);
    return { getState, updateStatus, reset, captureOrCancel, render };
  }
  window.eWoodXSnapshotWorkflow = { create };
})();
