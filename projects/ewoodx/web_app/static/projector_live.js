/*
 * eWoodX — Physical Projector Live Viewer
 *
 * Displays actual rendered frames from the existing
 * Python ProjectorRenderer.
 *
 * Does not:
 *   - Create projector geometry
 *   - Apply calibration
 *   - Control the stream host
 *   - Start or stop projector processes
 *   - Duplicate the OpenCV renderer
 */

(() => {
  "use strict";

  const $ = (id) =>
    document.getElementById(id);

  const STATUS_ENDPOINT =
    "/api/system/projector/preview/status";

  const FRAME_ENDPOINT =
    "/api/system/projector/preview";

  const FRAME_INTERVAL_MS = 200;

  const STATUS_INTERVAL_MS = 1000;

  const RETRY_INTERVAL_MS = 1000;

  const image = $("projectorLiveImage");

  const message = $("projectorLiveMessage");

  const statusText = $("projectorLiveStatus");

  const statusDot = $("projectorLiveDot");

  let projectorRunning = false;

  let frameTimer = null;

  let statusTimer = null;

  let requestPending = false;

  let generation = 0;

  let statusBusy = false;

  function setStatus(
    text,
    state = "offline"
  ) {
    statusText.textContent = text;

    statusDot.className =
      "status-dot";

    statusDot.classList.add(state);
  }

  function showMessage(text) {
    message.textContent = text;

    message.classList.remove("hidden");

    image.classList.remove("visible");
  }

  function showImage() {
    message.classList.add("hidden");

    image.classList.add("visible");
  }

  function clearFrameTimer() {
    if (frameTimer !== null) {
      clearTimeout(frameTimer);
      frameTimer = null;
    }
  }

  function canRefresh() {
    return (
      projectorRunning &&
      !document.hidden
    );
  }

  function resetImage() {
    generation += 1;

    clearFrameTimer();

    requestPending = false;

    image.onload = null;
    image.onerror = null;

    image.removeAttribute("src");
  }

  function scheduleFrame(delay) {
    clearFrameTimer();

    if (!canRefresh()) {
      return;
    }

    frameTimer = setTimeout(
      refreshFrame,
      delay
    );
  }

  function refreshFrame() {
    frameTimer = null;

    if (
      !canRefresh() ||
      requestPending
    ) {
      return;
    }

    requestPending = true;

    const requestGeneration = generation;

    image.onload = () => {
      if (
        requestGeneration !== generation ||
        !canRefresh()
      ) {
        return;
      }

      requestPending = false;

      showImage();

      setStatus(
        "Live projection",
        "live"
      );

      scheduleFrame(
        FRAME_INTERVAL_MS
      );
    };

    image.onerror = () => {
      if (
        requestGeneration !== generation ||
        !canRefresh()
      ) {
        return;
      }

      requestPending = false;

      showMessage(
        "Waiting for rendered projector frame..."
      );

      setStatus(
        "Preview unavailable",
        "offline"
      );

      scheduleFrame(
        RETRY_INTERVAL_MS
      );
    };

    image.src =
      `${FRAME_ENDPOINT}?t=${Date.now()}`;
  }

  async function refreshStatus() {
    if (statusBusy) {
      return;
    }

    statusBusy = true;

    try {
      const response = await fetch(
        STATUS_ENDPOINT,
        {
          cache: "no-store",
        }
      );

      if (!response.ok) {
        throw new Error(
          `HTTP ${response.status}`
        );
      }

      const data = await response.json();

      const wasRunning = projectorRunning;

      projectorRunning =
        Boolean(data.process_running);

      if (!projectorRunning) {
        resetImage();

        showMessage(
          "Physical projector is stopped."
        );

        setStatus(
          "Stopped",
          "offline"
        );

        return;
      }

      if (document.hidden) {
        return;
      }

      if (!wasRunning) {
        resetImage();

        showMessage(
          "Waiting for projector output..."
        );

        setStatus(
          "Starting preview",
          "waiting"
        );

        refreshFrame();
      }

    } catch (error) {
      projectorRunning = false;

      resetImage();

      showMessage(
        "Cannot connect to projector preview."
      );

      setStatus(
        "Disconnected",
        "offline"
      );

    } finally {
      statusBusy = false;
    }
  }

  document.addEventListener(
    "visibilitychange",
    () => {
      if (document.hidden) {
        resetImage();
      } else {
        refreshStatus().then(() => {
          if (
            canRefresh() &&
            !requestPending &&
            frameTimer === null
          ) {
            refreshFrame();
          }
        });
      }
    }
  );

  window.addEventListener(
    "beforeunload",
    () => {
      resetImage();

      if (statusTimer !== null) {
        clearInterval(statusTimer);
      }
    }
  );

  // The page does not own the physical projector.
  // Closing this window must not stop projection.

  refreshStatus();

  statusTimer = setInterval(
    refreshStatus,
    STATUS_INTERVAL_MS
  );

})();