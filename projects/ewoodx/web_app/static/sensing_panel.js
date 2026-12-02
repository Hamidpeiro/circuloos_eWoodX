(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const I18N = {
    en: {
      title: "Sensing",
      workspace_mode: "Workspace mode",
      workspace: "Workspace",
      new_workspace: "New workspace name",
      entry_mode: "Sensing entry",
      entry: "Entry",
      refresh_workspaces: "Refresh workspaces",
      equipment: "Equipment",
      segmentation: "Segmentation",
      sensing_mode: "Sensing mode",
      save_entity: "Save Entity",
      capture_snapshot: "Capture Snapshot",
      streaming: "Streaming",
      synchronization: "Capture synchronization",
      snapshot_blanking: "Snapshot blanking + inspection",
      snapshot_blanking_hint: "Snapshot mode and streaming required. Start the streaming projector before sensing.",
      handdraw: "Handdraw detection",
      preview: "OpenCV preview",
      intrinsic: "Intrinsic calibration file (optional)",
      start: "Start Sensing",
      stop: "Stop Sensing",
      save: "Save",
      pause: "Pause / Resume",
      set_thickness: "Set Thickness",
      thickness_mm: "Thickness (mm)",
      thickness_sending: "Sending…",
      thickness_sent: "Request sent",
      thickness_failed: "Request failed",
      thickness_invalid: "Invalid value",
      thickness_invalid_detail: "Enter a valid thickness in millimeters.",
      thickness_plate_config: "Thickness Plate Configuration",
      plate_red: "Red (mm)",
      plate_blue: "Blue (mm)",
      plate_green: "Green (mm)",
      plate_yellow: "Yellow (mm)",
      plate_config_hint: "Thickness values are applied when sensing starts.",
      plate_config_loading: "Loading thickness plate configuration.",
      plate_config_fallback: "Defaults unavailable. Leave all four fields empty to use Python defaults.",
      plate_config_invalid: "Enter four valid, nonnegative thickness values.",
      output: "Sensing Output",
      refresh: "Refresh",
      stopped: "Stopped",
      starting: "Starting",
      ready: "Ready",
      stopping: "Stopping",
      unavailable: "Unavailable",
    },
    es: {
      title: "Captura",
      workspace_mode: "Modo de espacio de trabajo",
      workspace: "Espacio de trabajo",
      new_workspace: "Nombre del nuevo espacio",
      entry_mode: "Sesión de captura",
      entry: "Sesión",
      refresh_workspaces: "Actualizar espacios",
      equipment: "Equipo",
      segmentation: "Segmentación",
      sensing_mode: "Modo de captura",
      save_entity: "Guardar entidad",
      capture_snapshot: "Capturar instantánea",
      streaming: "Transmisión",
      synchronization: "Sincronización de captura",
      snapshot_blanking: "Oscurecimiento e inspección de captura",
      snapshot_blanking_hint: "Requiere modo instantánea y transmisión. Inicia el proyector con transmisión antes de capturar.",
      handdraw: "Detección de dibujo manual",
      preview: "Vista previa OpenCV",
      intrinsic: "Archivo de calibración intrínseca (opcional)",
      start: "Iniciar captura",
      stop: "Detener captura",
      save: "Guardar",
      pause: "Pausar / Reanudar",
      set_thickness: "Establecer grosor",
      thickness_mm: "Grosor (mm)",
      thickness_sending: "Enviando…",
      thickness_sent: "Solicitud enviada",
      thickness_failed: "Error de envío",
      thickness_invalid: "Valor inválido",
      thickness_invalid_detail: "Introduce un grosor válido en milímetros.",
      thickness_plate_config: "Configuración de placas de grosor",
      plate_red: "Rojo (mm)",
      plate_blue: "Azul (mm)",
      plate_green: "Verde (mm)",
      plate_yellow: "Amarillo (mm)",
      plate_config_hint: "Los valores de grosor se aplican al iniciar la captura.",
      plate_config_loading: "Cargando configuración de placas.",
      plate_config_fallback: "Valores predeterminados no disponibles. Deja los cuatro campos vacíos para usar los valores de Python.",
      plate_config_invalid: "Introduce cuatro valores de grosor válidos y no negativos.",
      output: "Salida de captura",
      refresh: "Actualizar",
      stopped: "Detenido",
      starting: "Iniciando",
      ready: "Listo",
      stopping: "Deteniendo",
      unavailable: "No disponible",
    },
    nl: {
      title: "Scannen",
      workspace_mode: "Werkruimte-modus",
      workspace: "Werkruimte",
      new_workspace: "Nieuwe werkruimtenaam",
      entry_mode: "Scansessie",
      entry: "Sessie",
      refresh_workspaces: "Werkruimtes vernieuwen",
      equipment: "Apparatuur",
      segmentation: "Segmentatie",
      sensing_mode: "Scanmodus",
      save_entity: "Entiteit opslaan",
      capture_snapshot: "Momentopname vastleggen",
      streaming: "Streaming",
      synchronization: "Opnamesynchronisatie",
      snapshot_blanking: "Momentopname verduisteren en controleren",
      snapshot_blanking_hint: "Momentopnamemodus en streaming vereist. Start de streamingprojector vóór het scannen.",
      handdraw: "Handtekeningdetectie",
      preview: "OpenCV-voorbeeld",
      intrinsic: "Intrinsiek kalibratiebestand (optioneel)",
      start: "Scannen starten",
      stop: "Scannen stoppen",
      save: "Opslaan",
      pause: "Pauzeren / Hervatten",
      set_thickness: "Dikte instellen",
      thickness_mm: "Dikte (mm)",
      thickness_sending: "Verzenden…",
      thickness_sent: "Verzoek verzonden",
      thickness_failed: "Verzoek mislukt",
      thickness_invalid: "Ongeldige waarde",
      thickness_invalid_detail: "Voer een geldige dikte in millimeters in.",
      thickness_plate_config: "Dikteplaatconfiguratie",
      plate_red: "Rood (mm)",
      plate_blue: "Blauw (mm)",
      plate_green: "Groen (mm)",
      plate_yellow: "Geel (mm)",
      plate_config_hint: "De diktewaarden worden toegepast wanneer het scannen start.",
      plate_config_loading: "Dikteplaatconfiguratie laden.",
      plate_config_fallback: "Standaardwaarden niet beschikbaar. Laat alle vier velden leeg om de Python-standaardwaarden te gebruiken.",
      plate_config_invalid: "Voer vier geldige, niet-negatieve diktewaarden in.",
      output: "Procesuitvoer",
      refresh: "Vernieuwen",
      stopped: "Gestopt",
      starting: "Starten",
      ready: "Gereed",
      stopping: "Stoppen",
      unavailable: "Niet beschikbaar",
    },
  };

  let workspaceData = { workspaces: [], last_workspace: null };
  let entryData = { entries: [], latest_entry: null };
  let sensingState = "Unavailable";
  let hostReady = false;
  let actionBusy = false;
  let loadingEntries = false;
  let outputBusy = false;
  let operationalBusy = false;
  let operationalStatus = null;
  let pendingSave = null;
  let operationalEpoch = 0;
  let operationalPid = null;
  let thicknessFeedback = null;
  const snapshotWorkflow = window.eWoodXSnapshotWorkflow.create({
    getProcessState: () => sensingState,
    getConfiguredEnabled: () => $("sensingSnapshotBlanking").checked,
    getActionBusy: () => actionBusy,
    sendCommand: command => runAction("/api/system/sensing/command/" + command),
    onChange: () => renderStatus(),
    message,
  });

  // Thickness plate startup configuration.
  // Color identifiers remain fixed.

  const THICKNESS_PLATE_FIELDS = {
    red: "sensingPlateRed",
    blue: "sensingPlateBlue",
    green: "sensingPlateGreen",
    yellow: "sensingPlateYellow",
  };

  let thicknessPlateLoading = true;
  let thicknessPlateDefaultsAvailable = false;


  const configIds = [
    "sensingWorkspaceMode",
    "sensingWorkspaceSelect",
    "sensingNewWorkspaceName",
    "sensingEntryMode",
    "sensingEntrySelect",
    "sensingEquipment",
    "sensingSegmentation",
    "sensingMode",
    "sensingStreaming",
    "sensingSynchronization",
    "sensingSnapshotBlanking",
    "sensingHanddraw",
    "sensingPreview",
    "sensingIntrinsicFile",
    ...Object.values(THICKNESS_PLATE_FIELDS),
  ];

  // Browser-local startup preferences. Python remains responsible for
  // validating and launching sensing with these options.
  const CONFIG_STORAGE_KEY = "ewoodx.sensing.startup_config.v1";
  let configLocked = false;

  function readStoredConfiguration() {
    try {
      const stored = JSON.parse(localStorage.getItem(CONFIG_STORAGE_KEY) || "null");
      return stored && stored.version === 1 && stored.config ? stored : null;
    } catch (_) {
      return null;
    }
  }

  function storeConfiguration(locked, config) {
    localStorage.setItem(CONFIG_STORAGE_KEY, JSON.stringify({
      version: 1, locked, config,
    }));
  }

  function renderConfigurationLock() {
    $("btnLockSensingConfig").textContent = configLocked
      ? "Unlock Configuration" : "Lock Configuration";
    $("btnLockSensingConfig").setAttribute("aria-pressed", String(configLocked));
    $("sensingConfigLockStatus").textContent = configLocked
      ? "Saved configuration · locked" : "Editable configuration";
    $("btnLockSensingConfig").disabled =
      sensingIsActive() ||
      actionBusy ||
      loadingEntries ||
      thicknessPlateLoading;
  }

  function readThicknessPlateValues() {
    const entries = Object.entries(THICKNESS_PLATE_FIELDS);

    // If the defaults endpoint is unavailable, an entirely
    // empty configuration preserves the original Python defaults.
    const allEmpty = entries.every(
      ([color, id]) => $(id).value.trim() === ""
    );

    if (allEmpty && !thicknessPlateDefaultsAvailable) {
      return null;
    }

    const values = {};

    for (const [color, id] of entries) {
      const input = $(id);
      const value = input.valueAsNumber;

      if (
        input.value.trim() === "" ||
        !Number.isFinite(value) ||
        value < 0
      ) {
        throw new Error(
          translate("plate_config_invalid")
        );
      }

      values[color] = value;
    }

    return values;
  }

  async function initializeThicknessPlateValues(savedValues) {
    try {
      let values = savedValues;

      // Existing saved configurations may not have
      // thickness plate values yet.
      if (values == null) {
        const response = await requestJSON(
          "/api/system/sensing/thickness-plate-defaults",
          {
            signal: AbortSignal.timeout(5000),
          }
        );

        values = response.thickness_plate_values;

        if (
          !values ||
          !Object.keys(THICKNESS_PLATE_FIELDS).every(
            color =>
              typeof values[color] === "number" &&
              Number.isFinite(values[color]) &&
              values[color] >= 0
          )
        ) {
          throw new Error("Invalid thickness plate defaults.");
        }
      }

      for (const [color, id] of Object.entries(
        THICKNESS_PLATE_FIELDS
      )) {
        $(id).value = values[color] ?? "";
      }

      thicknessPlateDefaultsAvailable = true;

      // Allow correction if an old or corrupted saved
      // configuration contains invalid thickness values.
      try {
        readThicknessPlateValues();
      } catch (error) {
        configLocked = false;
        message(error.message, true);
      }

    } catch (error) {
      // A failed defaults request must not prevent
      // the original sensing workflow from working.
      thicknessPlateDefaultsAvailable = false;

      for (const id of Object.values(
        THICKNESS_PLATE_FIELDS
      )) {
        $(id).value = "";
      }

      console.warn(
        "[eWoodX] Thickness plate defaults unavailable:",
        error
      );

    } finally {
      thicknessPlateLoading = false;
      renderStatus();
    }
  }

  function applyConfigurationFields(config) {
    $("sensingWorkspaceMode").value = config.workspace_mode || "last";
    $("sensingNewWorkspaceName").value = config.workspace_name || "";
    $("sensingEntryMode").value = config.entry_mode || "latest";
    $("sensingEquipment").value = config.equipment || "webcam";
    $("sensingSegmentation").value = config.segmentation_mode || "multi";
    $("sensingMode").value = config.sensing_mode || "continuous";
    $("sensingStreaming").checked = !!config.enable_streaming;
    $("sensingSynchronization").checked = !!config.enable_synchronization;
    $("sensingSnapshotBlanking").checked = !!config.enable_snapshot_blanking;
    $("sensingHanddraw").checked = !!config.enable_handdraw;
    $("sensingPreview").checked = !!config.enable_preview;
    $("sensingIntrinsicFile").value = config.intrinsic_file || "";
  }

  async function initializeConfiguration() {
    const stored = readStoredConfiguration();
    if (stored) {
      configLocked = !!stored.locked;
      applyConfigurationFields(stored.config);
    }

    await initializeThicknessPlateValues(
      stored?.config?.thickness_plate_values ?? null
    );

    await refreshWorkspaces();
    if (stored) {
      const config = stored.config;
      if (config.workspace_mode === "existing" && config.workspace_name) {
        const select = $("sensingWorkspaceSelect");
        if ([...select.options].some(option => option.value === config.workspace_name)) {
          select.value = config.workspace_name;
          await refreshEntries();
        } else {
          // Do not silently start sensing in the wrong workspace.
          configLocked = false;
          message("Saved workspace is unavailable. Select a workspace and lock again.", true);
        }
      }
      $("sensingEntryMode").value = config.entry_mode || "latest";
      if (config.entry_mode === "existing" && config.entry_name) {
        const select = $("sensingEntrySelect");
        if ([...select.options].some(option => option.value === config.entry_name)) {
          select.value = config.entry_name;
        } else {
          configLocked = false;
          message("Saved sensing entry is unavailable. Select an entry and lock again.", true);
        }
      }
    }
    updateConfigurationVisibility();
    renderConfigurationLock();
  }

  function language() {
    const lang = document.documentElement.lang;
    return I18N[lang] ? lang : "en";
  }

  function translate(key) {
    return I18N[language()][key] || I18N.en[key] || key;
  }

  function updateLanguage() {
    document.querySelectorAll("[data-sensing-i18n]").forEach((el) => {
      el.textContent = translate(el.dataset.sensingI18n);
    });
    renderSensingAction();
    renderThicknessFeedback();
    renderStatus();
  }

  function message(text, error = false) {
    const el = $("sensingMessage");
    el.textContent = text;
    el.classList.toggle("sensing-error", error);
  }

  async function requestJSON(url, options = {}) {
    const response = await fetch(url, {
      cache: "no-store",
      ...options,
    });

    if (!response.ok) {
      let detail = `HTTP ${response.status}`;
      try {
        const body = await response.json();
        if (typeof body.detail === "string") {
          detail = body.detail;
        } else if (body.detail) {
          detail = JSON.stringify(body.detail);
        }
      } catch (_) {}
      throw new Error(detail);
    }

    return response.json();
  }

  function postJSON(url, body) {
    return requestJSON(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
  }

  function fillSelect(select, names, preferred) {
    select.replaceChildren();

    for (const name of names) {
      const option = document.createElement("option");
      option.value = name;
      option.textContent = name;
      select.appendChild(option);
    }

    if (preferred && names.includes(preferred)) {
      select.value = preferred;
    }
  }

  function selectedWorkspaceName() {
    const mode = $("sensingWorkspaceMode").value;
    if (mode === "last") return workspaceData.last_workspace;
    if (mode === "existing") return $("sensingWorkspaceSelect").value;
    return null;
  }

  function updateConfigurationVisibility() {
    const workspaceMode = $("sensingWorkspaceMode").value;

    $("sensingExistingWorkspaceRow").classList.toggle(
      "hidden", workspaceMode !== "existing"
    );
    $("sensingNewWorkspaceRow").classList.toggle(
      "hidden", workspaceMode !== "new"
    );

    if (workspaceMode === "new") {
      $("sensingEntryMode").value = "new";
    }

    $("sensingEntryMode").disabled =
      actionBusy || sensingIsActive() || configLocked || workspaceMode === "new";

    $("sensingExistingEntryRow").classList.toggle(
      "hidden", $("sensingEntryMode").value !== "existing"
    );

    const streaming = $("sensingStreaming").checked;
    if (!streaming) {
      $("sensingSynchronization").checked = false;
    }
    if (!streaming || $("sensingMode").value !== "snapshot" ||
        $("sensingSynchronization").checked) {
      $("sensingSnapshotBlanking").checked = false;
    }
    $("sensingSynchronization").disabled =
      !streaming || actionBusy || sensingIsActive() || configLocked;

    renderStatus();
  }

  async function refreshEntries() {
    const workspace = selectedWorkspaceName();

    entryData = { entries: [], latest_entry: null };
    fillSelect($("sensingEntrySelect"), []);

    if (!workspace) {
      $("sensingWorkspaceInfo").textContent =
        $("sensingWorkspaceMode").value === "new"
          ? "New workspace and entry will be created on Start."
          : "No workspace selected.";
      updateConfigurationVisibility();
      return;
    }

    loadingEntries = true;

    try {
      const result = await requestJSON(
        `/api/system/workspaces/${encodeURIComponent(workspace)}/sensing-entries`
      );

      entryData = result;
      fillSelect($("sensingEntrySelect"), result.entries, result.latest_entry);

      if (result.entries.length === 0 &&
          $("sensingEntryMode").value !== "new") {
        $("sensingEntryMode").value = "new";
      }

      $("sensingWorkspaceInfo").textContent =
        result.latest_entry
          ? `Latest: ${result.latest_entry}`
          : "No existing sensing entry.";

    } catch (error) {
      message(error.message, true);

    } finally {
      loadingEntries = false;
      updateConfigurationVisibility();
    }
  }

  async function refreshWorkspaces() {
    try {
      const previous = $("sensingWorkspaceSelect").value;
      const result = await requestJSON("/api/system/workspaces");

      workspaceData = result;

      fillSelect(
        $("sensingWorkspaceSelect"),
        result.workspaces,
        previous || result.last_workspace
      );

      await refreshEntries();

    } catch (error) {
      message(error.message, true);
    }
  }

  function renderSensingAction() {
    const snapshot = $("sensingMode").value === "snapshot";
    const button = $("btnSaveSensing");
    button.dataset.sensingI18n = snapshot ? "capture_snapshot" : "save_entity";
    button.textContent = translate(button.dataset.sensingI18n);
  }

  function sensingIsActive() {
    return ["Starting", "Ready", "Stopping"].includes(sensingState);
  }

  function renderStatus(process = null) {
    if (process) sensingState = process.state || "Unavailable";

    const dot = $("sensingStatusDot");
    const label = $("sensingStatusText");

    label.textContent = translate(sensingState.toLowerCase());

    dot.className = "host-status-dot";
    const cssState = sensingState.toLowerCase();
    dot.classList.add(
      ["ready", "starting", "stopping", "stopped"].includes(cssState)
        ? cssState
        : "unavailable"
    );

    if (process) {
      $("sensingPid").textContent =
        process.pid ? `PID: ${process.pid}` : "PID: —";
    }

    renderSensingAction();
    const active = sensingIsActive();

    for (const id of configIds) {
      $(id).disabled = active || actionBusy || configLocked;
    }

    // Thickness plate settings follow the existing
    // startup configuration lock and sensing state.

    for (const id of Object.values(
      THICKNESS_PLATE_FIELDS
    )) {
      $(id).disabled =
        active ||
        actionBusy ||
        configLocked ||
        thicknessPlateLoading;
    }

    $("sensingPlateConfigHint").textContent = translate(
      thicknessPlateLoading
        ? "plate_config_loading"
        : thicknessPlateDefaultsAvailable
          ? "plate_config_hint"
          : "plate_config_fallback"
    );

    $("sensingEntryMode").disabled =
      active || actionBusy || configLocked || $("sensingWorkspaceMode").value === "new";

    $("sensingSynchronization").disabled =
      active || actionBusy || configLocked || !$("sensingStreaming").checked;
    $("sensingSnapshotBlanking").disabled =
      active || actionBusy || configLocked || !$("sensingStreaming").checked ||
      $("sensingMode").value !== "snapshot";

    $("btnRefreshSensingWorkspaces").disabled = active || actionBusy || configLocked;
    renderConfigurationLock();

    const validWorkspace =
      $("sensingWorkspaceMode").value === "new"
        ? $("sensingNewWorkspaceName").value.trim().length > 0
        : !!selectedWorkspaceName();

    const validEntry =
      $("sensingEntryMode").value !== "existing" ||
      !!$("sensingEntrySelect").value;

    $("btnStartSensing").disabled =
      active || actionBusy || loadingEntries ||
      thicknessPlateLoading ||
      !validWorkspace || !validEntry ||
      ($("sensingStreaming").checked && !hostReady);

    $("btnStopSensing").disabled =
      actionBusy || !["Starting", "Ready"].includes(sensingState);

    for (const id of [
      "btnSaveSensing",
      "btnPauseSensing",
      "btnSetSensingThickness",
      "btnOperatorSetThickness",
    ]) {
      $(id).disabled = actionBusy || sensingState !== "Ready";
    }

    $("sensingThickness").disabled =
      actionBusy || sensingState !== "Ready";
    $("operatorSensingThickness").disabled = $("sensingThickness").disabled;

    const ui = snapshotWorkflow.getState();
    const capture = $("btnSaveSensing");
    capture.classList.toggle("snapshot-cancel", ui.enabled && ui.cancelMode);
    if (ui.enabled) {
      capture.removeAttribute("data-sensing-i18n");
      capture.textContent = ui.buttonLabel;
      capture.disabled = !ui.canAct;
    }
    snapshotWorkflow.render();
    window.dispatchEvent(new Event("ewoodx:sensing-ui"));
  }

  function startupConfiguration() {
    const workspaceMode = $("sensingWorkspaceMode").value;
    const entryMode = workspaceMode === "new"
      ? "new"
      : $("sensingEntryMode").value;

    return {
      workspace_mode: workspaceMode,
      workspace_name:
        workspaceMode === "existing"
          ? $("sensingWorkspaceSelect").value
          : workspaceMode === "new"
            ? $("sensingNewWorkspaceName").value.trim()
            : null,
      entry_mode: entryMode,
      entry_name:
        entryMode === "existing"
          ? $("sensingEntrySelect").value
          : null,
      equipment: $("sensingEquipment").value,
      segmentation_mode: $("sensingSegmentation").value,
      sensing_mode: $("sensingMode").value,
      enable_streaming: $("sensingStreaming").checked,
      enable_synchronization: $("sensingSynchronization").checked,
      enable_snapshot_blanking: $("sensingSnapshotBlanking").checked,
      enable_handdraw: $("sensingHanddraw").checked,
      enable_preview: $("sensingPreview").checked,
      intrinsic_file: $("sensingIntrinsicFile").value.trim() || null,

      thickness_plate_values: readThicknessPlateValues(),
    };
  }

  async function runAction(url, body = {}) {
    if (actionBusy) return false;

    actionBusy = true;
    renderStatus();
    message("");

    try {
      const result = await postJSON(url, body);

      if (result.process) {
        renderStatus(result.process);
      }

      message("Request delivered to Python; completion is not yet confirmed.");
      return true;
    } catch (error) {
      message(error.message, true);
      return false;
    } finally {
      actionBusy = false;
      renderStatus();
    }
  }

  async function refreshOutput() {
    if (outputBusy) return;

    outputBusy = true;

    try {
      const data = await requestJSON("/api/system/sensing/output?limit=100");
      const log = $("sensingLog");
      const nearBottom =
        log.scrollTop + log.clientHeight >= log.scrollHeight - 20;

      const lines = Array.isArray(data.output) ? data.output : [];
      log.textContent = lines.length
        ? lines.join("\n")
        : "No process output yet.";

      if (nearBottom) log.scrollTop = log.scrollHeight;

    } catch (error) {
      $("sensingLog").textContent = `Output unavailable: ${error.message}`;
    } finally {
      outputBusy = false;
    }
  }

  function renderOperationalStatus() {
    const status = operationalStatus;
    $("sensingOperationalState").textContent = status
      ? `${status.sensing_mode || "Sensing"} · ${status.paused ? "Paused" : "Processing"}`
      : "Operational status unavailable";
    $("sensingValidFrame").textContent = status
      ? (status.has_valid_measurement ? "Valid frame available" : "Waiting for valid frame")
      : "Frame availability unknown";
    $("sensingLastSaved").textContent = status?.last_finalized_entity_id
      ? `Last saved entity: ${status.last_finalized_entity_id}`
      : "No saved entity reported";
    $("sensingRetryStatus").textContent = status?.snapshot_pending_retry
      ? "Previous snapshot retained for retry" : "";
    const ui = snapshotWorkflow.getState();
    if (ui.enabled) {
      $("sensingOperationalState").textContent = "Snapshot · " + ui.statusLabel;
      $("sensingValidFrame").textContent = ui.detail;
    }
  }

  async function refreshOperationalStatus() {
    if (operationalBusy) return;
    operationalBusy = true;
    const epoch = operationalEpoch;
    try {
      const response = await requestJSON("/api/system/sensing/operational-status");
      if (epoch !== operationalEpoch || sensingState !== "Ready") return;
      operationalStatus = response.available ? response.status : null;
      snapshotWorkflow.updateStatus(operationalStatus, response.status_age_ms);
      if (pendingSave && operationalStatus) {
        const savedId = operationalStatus.last_finalized_entity_id;
        if (savedId && savedId !== pendingSave.beforeId) {
          pendingSave = null;
          message(`Entity saved successfully: ${savedId}`);
        } else if (operationalStatus.last_error &&
                   operationalStatus.last_error !== pendingSave.beforeError) {
          pendingSave = null;
          message(`Sensing command error: ${operationalStatus.last_error}`, true);
        }
      }
      renderOperationalStatus();
      renderStatus();
    } catch (error) {
      if (epoch !== operationalEpoch || sensingState !== "Ready") return;
      operationalStatus = null;
      snapshotWorkflow.updateStatus(null, 0);
      renderOperationalStatus();
      renderStatus();
    } finally {
      operationalBusy = false;
    }
  }

  function updateSystemStatus(data) {
    const processes = data?.processes || {};
    hostReady = processes.stream_host?.state === "Ready";
    const nextPid = processes.sensing?.state === "Ready" ? processes.sensing.pid : null;
    if (nextPid !== operationalPid) {
      operationalPid = nextPid;
      operationalEpoch += 1;
      setThicknessFeedback(null);
      operationalStatus = null;
      pendingSave = null;
      snapshotWorkflow.reset();
    }

    renderStatus(processes.sensing || { state: "Unavailable", pid: null });
    if (processes.sensing?.state === "Ready") {
      refreshOperationalStatus();
    } else {
      operationalStatus = null;
      pendingSave = null;
      snapshotWorkflow.reset();
      renderOperationalStatus();
      renderStatus();
    }

    if (!$("settingsDrawer").classList.contains("hidden")) {
      refreshOutput();
    }
  }

  $("btnLockSensingConfig").addEventListener("click", () => {
    if (
      sensingIsActive() ||
      actionBusy ||
      loadingEntries ||
      thicknessPlateLoading
    ) return;
    if (!configLocked) {
      const validWorkspace = $("sensingWorkspaceMode").value === "new"
        ? !!$("sensingNewWorkspaceName").value.trim()
        : !!selectedWorkspaceName();
      const validEntry = $("sensingEntryMode").value !== "existing"
        || !!$("sensingEntrySelect").value;
      if (!validWorkspace || !validEntry) {
        message("Choose a valid workspace and entry before locking.", true);
        return;
      }
      try {
        readThicknessPlateValues();
      } catch (error) {
        message(error.message, true);
        return;
      }
    }
    try {
      storeConfiguration(!configLocked, startupConfiguration());
      configLocked = !configLocked;
      message(configLocked ? "Sensing setup saved and locked." : "Sensing setup unlocked.");
      updateConfigurationVisibility();
    } catch (error) {
      message("Could not save sensing settings in this browser: " + error.message, true);
    }
  });

  $("sensingWorkspaceMode").addEventListener("change", refreshEntries);
  $("sensingWorkspaceSelect").addEventListener("change", refreshEntries);
  $("sensingEntryMode").addEventListener("change", updateConfigurationVisibility);
  $("sensingStreaming").addEventListener("change", updateConfigurationVisibility);
  $("sensingMode").addEventListener("change", updateConfigurationVisibility);
  $("sensingSynchronization").addEventListener("change", updateConfigurationVisibility);
  $("sensingSnapshotBlanking").addEventListener("change", () => {
    if ($("sensingSnapshotBlanking").checked) $("sensingSynchronization").checked = false;
    updateConfigurationVisibility();
  });
  $("sensingNewWorkspaceName").addEventListener("input", renderStatus);

  $("btnRefreshSensingWorkspaces").addEventListener("click", refreshWorkspaces);
  $("btnRefreshSensingLog").addEventListener("click", refreshOutput);

  async function startSensing() {
    if (sensingIsActive() || actionBusy) return false;

    if (thicknessPlateLoading) {
      message(
        translate("plate_config_loading"),
        true
      );
      return false;
    }

    let config;

    try {
      config = startupConfiguration();
    } catch (error) {
      message(error.message, true);
      return false;
    }

    return runAction(
      "/api/system/sensing/start",
      config
    );
  }

  async function stopSensing() {
    if (!sensingIsActive() || actionBusy) return false;
    const accepted = await runAction("/api/system/sensing/stop");
    if (accepted) await refreshWorkspaces();
    return accepted;
  }

  function pauseSensing() {
    if (sensingState !== "Ready" || actionBusy) return Promise.resolve(false);
    return runAction("/api/system/sensing/command/pause-toggle");
  }

  async function captureOrSave() {
    if (sensingState !== "Ready" || actionBusy) return false;
    if (snapshotWorkflow.getState().enabled) return snapshotWorkflow.captureOrCancel();
    const snapshot = $("sensingMode").value === "snapshot";
    const prompt = snapshot
      ? "Capture and save the latest valid processed frame?"
      : "Finalize and save the current sensing capture?";
    if (!confirm(prompt)) return false;
    pendingSave = {
      beforeId: operationalStatus?.last_finalized_entity_id || null,
      beforeError: operationalStatus?.last_error || null,
    };
    const accepted = await runAction(snapshot
      ? "/api/system/sensing/command/capture-snapshot"
      : "/api/system/sensing/command/save");
    if (!accepted) pendingSave = null;
    return accepted;
  }

  function getSensingState() {
    return {
      process_state: sensingState,
      sensing_mode: $("sensingMode").value,
      operational_status: operationalStatus,
      configuration_locked: configLocked,
      snapshot_ui: snapshotWorkflow.getState(),
    };
  }

  $("btnStartSensing").addEventListener("click", startSensing);
  $("btnStopSensing").addEventListener("click", stopSensing);
  $("btnPauseSensing").addEventListener("click", pauseSensing);
  $("btnSaveSensing").addEventListener("click", captureOrSave);

  // -------------------------------------------------------------------
  // Shared runtime thickness control — Settings and main operator console
  // -------------------------------------------------------------------

  function renderThicknessFeedback() {
    const el = $("operatorThicknessFeedback");
    const text = thicknessFeedback ? translate(thicknessFeedback.key) : "";
    if (el.textContent !== text) el.textContent = text;
    el.title = thicknessFeedback?.detail || text;
    el.classList.toggle("thickness-error", !!thicknessFeedback?.error);
  }

  function setThicknessFeedback(key, detail = "", error = false) {
    thicknessFeedback = key ? { key, detail, error } : null;
    renderThicknessFeedback();
  }

  function syncThicknessInput(source) {
    const target = source.id === "sensingThickness"
      ? $("operatorSensingThickness")
      : $("sensingThickness");
    target.value = source.value;
  }

  async function setSensingThickness(source) {
    if (sensingState !== "Ready" || actionBusy) return false;

    syncThicknessInput(source);
    const value = source.valueAsNumber;
    if (!Number.isFinite(value) || value < 0 || value > 10000) {
      const detail = translate("thickness_invalid_detail");
      message(detail, true);
      setThicknessFeedback("thickness_invalid", detail, true);
      return false;
    }

    const epoch = operationalEpoch;
    setThicknessFeedback("thickness_sending");
    const accepted = await runAction("/api/system/sensing/command/thickness", {
      thickness_mm: value,
    });

    // The existing endpoint acknowledges command delivery only.
    // Never present the draft number as a verified measurement or readback.
    if (epoch === operationalEpoch && sensingState === "Ready") {
      setThicknessFeedback(
        accepted ? "thickness_sent" : "thickness_failed",
        $("sensingMessage").textContent,
        !accepted,
      );
    }
    return accepted;
  }

  syncThicknessInput($("sensingThickness"));
  for (const id of ["sensingThickness", "operatorSensingThickness"]) {
    $(id).addEventListener("input", event => {
      syncThicknessInput(event.currentTarget);
      setThicknessFeedback(null);
    });
  }

  $("btnSetSensingThickness").addEventListener("click", () => {
    void setSensingThickness($("sensingThickness"));
  });
  $("btnOperatorSetThickness").addEventListener("click", () => {
    void setSensingThickness($("operatorSensingThickness"));
  });

  const observer = new MutationObserver(updateLanguage);
  observer.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["lang"],
  });

  window.eWoodXSensingPanel = {
    updateSystemStatus,
    startSensing,
    stopSensing,
    pauseSensing,
    captureOrSave,
    getSensingState,
  };

  // Faster status polling only for the optional snapshot workflow.
  // The existing system-status polling remains unchanged.
  setInterval(() => {
    if (sensingState === "Ready" && snapshotWorkflow.getState().enabled) {
      void refreshOperationalStatus();
    }
  }, 250);

  updateLanguage();
  initializeConfiguration();
})();