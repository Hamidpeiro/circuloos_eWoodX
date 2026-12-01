/*
 * eWoodX — Physical Projector Control Panel
 *
 * Controls the existing Python projector process.
 *
 * No geometry processing or projection rendering
 * is implemented here.
 */

(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const API = "/api/system/projector";

  const configIds = [
    "projectorStreaming",
    "projectorFullscreen",
    "projectorHomography",
    "projectorFrameDelay",
    "projectorFilePoll",
    "projectorGhTimeout",
  ];

  let projectorState = "Unavailable";
  let actionBusy = false;
  let outputBusy = false;

  const CONFIG_STORAGE_KEY = "ewoodx.projector.startup_config.v1";
  let configLocked = false;

  function restoreConfiguration() {
    try {
      const saved = JSON.parse(localStorage.getItem(CONFIG_STORAGE_KEY) || "null");
      if (!saved || saved.version !== 1 || !saved.config) return;
      const c = saved.config;
      $("projectorStreaming").checked = !!c.enable_streaming;
      $("projectorFullscreen").checked = !!c.fullscreen;
      $("projectorHomography").value = c.homography_file || "";
      $("projectorFrameDelay").value = String(c.frame_delay_ms ?? 16);
      $("projectorFilePoll").value = String(c.file_poll_interval ?? 0.5);
      $("projectorGhTimeout").value = String(c.gh_timeout ?? 0);
      configLocked = !!saved.locked;
    } catch (_) {
      // Storage unavailable or older data: use defaults.
    }
  }

  function renderConfigurationLock() {
    $("btnLockProjectorConfig").textContent = configLocked
      ? "Unlock Configuration" : "Lock Configuration";
    $("btnLockProjectorConfig").setAttribute("aria-pressed", String(configLocked));
    $("projectorConfigLockStatus").textContent = configLocked
      ? "Saved configuration · locked" : "Editable configuration";
    $("btnLockProjectorConfig").disabled = actionBusy || projectorState !== "Stopped";
  }

  function storeConfiguration(locked, config) {
    localStorage.setItem(CONFIG_STORAGE_KEY, JSON.stringify({
      version: 1, locked, config,
    }));
  }

  function message(text, error = false) {
    const el = $("projectorMessage");
    el.textContent = text;
    el.classList.toggle(
      "sensing-error",
      error
    );
  }

  async function requestJSON(
    endpoint,
    options = {}
  ) {
    const response = await fetch(endpoint, {
      cache: "no-store",
      ...options,
    });

    if (!response.ok) {
      let detail = `HTTP ${response.status}`;

      try {
        const result = await response.json();

        if (typeof result.detail === "string") {
          detail = result.detail;
        } else if (
          result.detail &&
          typeof result.detail.message === "string"
        ) {
          detail = result.detail.message;
        }
      } catch (_) {}

      throw new Error(detail);
    }

    return response.json();
  }

  function getConfiguration() {
    const frameDelay = Number(
      $("projectorFrameDelay").value
    );

    const filePoll = Number(
      $("projectorFilePoll").value
    );

    const ghTimeout = Number(
      $("projectorGhTimeout").value
    );

    if (
      !Number.isInteger(frameDelay) ||
      frameDelay < 1 ||
      frameDelay > 1000
    ) {
      throw new Error(
        "Frame delay must be between 1 and 1000 ms."
      );
    }

    if (
      !Number.isFinite(filePoll) ||
      filePoll <= 0 ||
      filePoll > 60
    ) {
      throw new Error(
        "File polling interval must be between 0 and 60 seconds."
      );
    }

    if (
      !Number.isFinite(ghTimeout) ||
      ghTimeout < 0 ||
      ghTimeout > 3600
    ) {
      throw new Error(
        "Geometry timeout must be between 0 and 3600 seconds."
      );
    }

    const homography =
      $("projectorHomography").value.trim();

    return {
      fullscreen:
        $("projectorFullscreen").checked,

      enable_streaming:
        $("projectorStreaming").checked,

      homography_file:
        homography || null,

      frame_delay_ms: frameDelay,

      file_poll_interval: filePoll,

      gh_timeout: ghTimeout,
    };
  }

  function renderStatus(process) {
    const state =
      process?.state || "Unavailable";

    projectorState = state;

    $("projectorStatusText").textContent =
      state;

    $("projectorPid").textContent =
      process?.pid
        ? `PID: ${process.pid}`
        : "PID: —";

    const dot = $("projectorStatusDot");

    dot.className = "host-status-dot";

    if (
      ["Stopped", "Starting", "Ready", "Stopping"]
        .includes(state)
    ) {
      dot.classList.add(
        state.toLowerCase()
      );
    } else {
      dot.classList.add("unavailable");
    }

    const stopped = state === "Stopped";

    const running = [
      "Starting",
      "Ready",
    ].includes(state);

    $("btnStartProjector").disabled =
      actionBusy || !stopped;

    $("btnStopProjector").disabled =
      actionBusy || !running;

    // Startup configuration is immutable
    // while the projector is running.

    configIds.forEach((id) => {
      $(id).disabled =
        actionBusy || !stopped || configLocked;
    });
    renderConfigurationLock();
  }

  function updateSystemStatus(data) {
    renderStatus(
      data?.processes?.projector
    );

    if (
      !$("settingsDrawer")
        .classList.contains("hidden")
    ) {
      refreshOutput();
    }
  }

  async function refreshOutput() {
    if (outputBusy) {
      return;
    }

    outputBusy = true;

    try {
      const data = await requestJSON(
        `${API}/output?limit=100`
      );

      const log = $("projectorLog");

      const nearBottom =
        log.scrollTop + log.clientHeight >=
        log.scrollHeight - 20;

      const lines =
        Array.isArray(data.output)
          ? data.output
          : [];

      log.textContent =
        lines.length
          ? lines.join("\n")
          : "No process output yet.";

      if (nearBottom) {
        log.scrollTop = log.scrollHeight;
      }

    } catch (error) {
      $("projectorLog").textContent =
        `Output unavailable: ${error.message}`;

    } finally {
      outputBusy = false;
    }
  }

  async function runAction(
    action,
    payload = null
  ) {
    if (actionBusy) {
      return false;
    }

    let succeeded = false;
    actionBusy = true;

    renderStatus({
      state: projectorState,
    });

    message("");

    try {
      const options = {
        method: "POST",
      };

      if (payload !== null) {
        options.headers = {
          "Content-Type": "application/json",
        };

        options.body =
          JSON.stringify(payload);
      }

      const result = await requestJSON(
        `${API}/${action}`,
        options
      );

      if (result.process) {
        renderStatus(result.process);
      }

      message(
        action === "start"
          ? "Projector start requested."
          : "Projector stopped."
      );
      succeeded = true;

    } catch (error) {
      message(error.message, true);

    } finally {
      actionBusy = false;

      try {
        const data = await requestJSON(
          "/api/system/status"
        );

        updateSystemStatus(data);
      } catch (_) {
        renderStatus(null);
      }

      await refreshOutput();
    }
    return succeeded;
  }

  $("btnLockProjectorConfig").addEventListener("click", () => {
    if (actionBusy || projectorState !== "Stopped") return;
    try {
      const config = getConfiguration();
      storeConfiguration(!configLocked, config);
      configLocked = !configLocked;
      message(configLocked ? "Projector setup saved and locked." : "Projector setup unlocked.");
      renderStatus({ state: projectorState });
    } catch (error) {
      message(error.message, true);
    }
  });

  async function startProjector() {
    if (actionBusy || projectorState !== "Stopped") return false;
    try {
      return await runAction("start", getConfiguration());
    } catch (error) {
      message(error.message, true);
      return false;
    }
  }

  function stopProjector() {
    if (actionBusy || !["Starting", "Ready"].includes(projectorState)) {
      return Promise.resolve(false);
    }
    return runAction("stop");
  }

  function getProjectorState() {
    return {
      process_state: projectorState,
      busy: actionBusy,
      configuration_locked: configLocked,
    };
  }

  $("btnStartProjector").addEventListener("click", startProjector);
  $("btnStopProjector").addEventListener("click", stopProjector);

  $("btnRefreshProjectorLog").addEventListener(
    "click",
    refreshOutput
  );

  window.eWoodXProjectorPanel = {
    updateSystemStatus,
    startProjector,
    stopProjector,
    getProjectorState,
  };

  restoreConfiguration();
  renderStatus({
    state: "Unavailable",
  });

})();