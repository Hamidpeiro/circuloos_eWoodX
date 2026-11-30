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
        actionBusy || !stopped;
    });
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
      return;
    }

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
  }

  $("btnStartProjector").addEventListener(
    "click",
    () => {
      try {
        const config = getConfiguration();

        runAction(
          "start",
          config
        );
      } catch (error) {
        message(error.message, true);
      }
    }
  );

  $("btnStopProjector").addEventListener(
    "click",
    () => {
      runAction("stop");
    }
  );

  $("btnRefreshProjectorLog").addEventListener(
    "click",
    refreshOutput
  );

  window.eWoodXProjectorPanel = {
    updateSystemStatus,
  };

  renderStatus({
    state: "Unavailable",
  });

})();