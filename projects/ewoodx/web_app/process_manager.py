"""
eWoodX Web Application — Python Process Manager.

Manages independent Python entrypoints without Qt dependencies.

Responsibilities:
    - Launch existing Python modules as subprocesses.
    - Use the current Python/Conda interpreter.
    - Pass runtime arguments.
    - Capture process output.
    - Monitor process state and readiness.
    - Send commands through stdin.
    - Request graceful shutdown.
    - Terminate unresponsive child processes.
    - Stop managed processes in reverse registration order.

This module does not implement sensing, projection, design,
workspace management, or streaming protocols.

Windows is the primary target platform.
"""

from __future__ import annotations

import subprocess
import sys
import threading
import time

from collections import deque
from pathlib import Path
from typing import Any, Callable


PROJECT_ROOT = Path(__file__).resolve().parents[3]

OutputCallback = Callable[[str, str], None]


class ManagedPythonProcess:
    """Manage one independent Python subprocess."""

    def __init__(
        self,
        process_id: str,
        module: str,
        shutdown_command: str = "q",
        shutdown_timeout: float = 10.0,
        ready_marker: str | None = None,
        output_callback: OutputCallback | None = None,
    ) -> None:

        self.process_id = process_id
        self.module = module

        self.shutdown_command = shutdown_command
        self.shutdown_timeout = float(shutdown_timeout)
        self.ready_marker = ready_marker
        self.output_callback = output_callback

        self._process: subprocess.Popen[str] | None = None

        self._lock = threading.RLock()
        self._input_lock = threading.Lock()

        self._reader_thread: threading.Thread | None = None

        self._stopping = False
        self._ready = False

        self._last_exit_code: int | None = None
        self._last_error: str | None = None

        self._started_at: float | None = None

        self._output = deque(maxlen=500)

    # ---------------------------------------------------------
    # Properties
    # ---------------------------------------------------------

    @property
    def is_running(self) -> bool:
        with self._lock:
            return (
                self._process is not None
                and self._process.poll() is None
            )

    @property
    def is_stopping(self) -> bool:
        with self._lock:
            return self._stopping

    @property
    def is_ready(self) -> bool:
        with self._lock:
            return self.is_running and self._ready

    @property
    def pid(self) -> int | None:
        with self._lock:
            if self._process is None:
                return None

            if self._process.poll() is not None:
                return None

            return self._process.pid

    # ---------------------------------------------------------
    # Starting
    # ---------------------------------------------------------

    def start(
        self,
        arguments: list[str] | None = None,
    ) -> bool:
        """Start the configured Python module."""

        with self._lock:

            if self._process is not None:
                if self._process.poll() is None:
                    return False

            command = [
                sys.executable,
                "-u",
                "-m",
                self.module,
            ]

            if arguments:
                command.extend(str(arg) for arg in arguments)

            self._stopping = False
            self._ready = False

            self._last_exit_code = None
            self._last_error = None

            self._started_at = None
            self._output.clear()

            try:

                process = subprocess.Popen(
                    command,
                    cwd=str(PROJECT_ROOT),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                )

            except (OSError, ValueError) as exc:

                self._last_error = str(exc)
                return False

            self._process = process
            self._started_at = time.time()

            self._reader_thread = threading.Thread(
                target=self._read_output,
                args=(process,),
                daemon=True,
                name=f"{self.process_id}_output",
            )

            self._reader_thread.start()

            return True

    # ---------------------------------------------------------
    # Output monitoring
    # ---------------------------------------------------------

    def _read_output(
        self,
        process: subprocess.Popen[str],
    ) -> None:
        """Collect stdout without blocking the web server."""

        if process.stdout is None:
            return

        try:

            for raw_line in process.stdout:

                line = raw_line.rstrip("\r\n")

                with self._lock:

                    self._output.append(line)

                    if (
                        self.ready_marker is not None
                        and self.ready_marker in line
                    ):
                        self._ready = True

                if self.output_callback is not None:

                    try:
                        self.output_callback(
                            self.process_id,
                            line,
                        )
                    except Exception:
                        # A UI notification failure must not
                        # stop subprocess output consumption.
                        pass

        except (OSError, ValueError) as exc:

            with self._lock:
                self._last_error = str(exc)

        finally:

            try:
                process.stdout.close()
            except (OSError, ValueError):
                pass

    # ---------------------------------------------------------
    # Sending commands
    # ---------------------------------------------------------

    def send_input(
        self,
        command: str,
    ) -> bool:
        """Send one command to the existing entrypoint."""

        with self._input_lock:

            with self._lock:

                process = self._process

                if process is None:
                    return False

                if process.poll() is not None:
                    return False

                stdin = process.stdin

                if stdin is None:
                    return False

            if not command.endswith("\n"):
                command += "\n"

            try:

                stdin.write(command)
                stdin.flush()

                return True

            except (BrokenPipeError, OSError, ValueError):

                return False

    # ---------------------------------------------------------
    # Shutdown
    # ---------------------------------------------------------

    def stop(self) -> bool:
        """
        Stop the managed process.

        First request graceful shutdown through stdin.
        If the child does not exit within the timeout,
        terminate it. Kill only as a final fallback.

        Never terminate processes not launched by this object.
        """

        with self._lock:

            process = self._process

            if process is None:
                return False

            if process.poll() is not None:
                self._last_exit_code = process.returncode
                self._ready = False
                self._stopping = False
                return False

            if self._stopping:
                return False

            self._stopping = True

        try:

            self.send_input(self.shutdown_command)

            try:

                process.wait(
                    timeout=self.shutdown_timeout
                )

            except subprocess.TimeoutExpired:

                # Graceful shutdown timed out.
                process.terminate()

                try:

                    process.wait(timeout=5.0)

                except subprocess.TimeoutExpired:

                    process.kill()
                    process.wait()

            with self._lock:

                self._last_exit_code = process.returncode
                self._ready = False

            return True

        except (OSError, ValueError) as exc:

            with self._lock:
                self._last_error = str(exc)

            return False

        finally:

            with self._lock:
                self._stopping = False

            if process.poll() is not None:

                if process.stdin is not None:
                    try:
                        process.stdin.close()
                    except (OSError, ValueError):
                        pass

    # ---------------------------------------------------------
    # Status
    # ---------------------------------------------------------

    def get_status(self) -> dict[str, Any]:
        """Return a JSON-serializable process snapshot."""

        with self._lock:

            process = self._process

            if process is None:

                return {
                    "process_id": self.process_id,
                    "module": self.module,
                    "state": "Stopped",
                    "pid": None,
                    "ready": False,
                    "exit_code": self._last_exit_code,
                    "error": self._last_error,
                    "started_at": self._started_at,
                }

            exit_code = process.poll()

            if exit_code is not None:

                self._last_exit_code = exit_code
                self._ready = False

                state = "Stopped"

            elif self._stopping:

                state = "Stopping"

            elif self._ready:

                state = "Ready"

            else:

                state = "Starting"

            return {
                "process_id": self.process_id,
                "module": self.module,
                "state": state,
                "pid": (
                    process.pid
                    if exit_code is None
                    else None
                ),
                "ready": (
                    exit_code is None
                    and self._ready
                ),
                "exit_code": self._last_exit_code,
                "error": self._last_error,
                "started_at": self._started_at,
            }

    def get_output(
        self,
        limit: int = 100,
    ) -> list[str]:
        """Return recent subprocess output."""

        with self._lock:

            if limit <= 0:
                return []

            return list(self._output)[-limit:]


class WebProcessManager:
    """
    Registry and lifecycle manager for web-managed processes.

    Does not start processes during initialization.
    """

    def __init__(self) -> None:

        self._lock = threading.RLock()

        self._processes: dict[
            str,
            ManagedPythonProcess,
        ] = {}

    # ---------------------------------------------------------
    # Registration
    # ---------------------------------------------------------

    def register(
        self,
        process_id: str,
        module: str,
        shutdown_command: str = "q",
        shutdown_timeout: float = 10.0,
        ready_marker: str | None = None,
        output_callback: OutputCallback | None = None,
    ) -> ManagedPythonProcess:

        with self._lock:

            if process_id in self._processes:

                raise ValueError(
                    f"Process already registered: {process_id}"
                )

            managed = ManagedPythonProcess(
                process_id=process_id,
                module=module,
                shutdown_command=shutdown_command,
                shutdown_timeout=shutdown_timeout,
                ready_marker=ready_marker,
                output_callback=output_callback,
            )

            self._processes[process_id] = managed

            return managed

    # ---------------------------------------------------------
    # Access
    # ---------------------------------------------------------

    def get(
        self,
        process_id: str,
    ) -> ManagedPythonProcess:

        with self._lock:

            if process_id not in self._processes:

                raise KeyError(
                    f"Unknown process: {process_id}"
                )

            return self._processes[process_id]

    # ---------------------------------------------------------
    # Lifecycle
    # ---------------------------------------------------------

    def start(
        self,
        process_id: str,
        arguments: list[str] | None = None,
    ) -> bool:

        return self.get(process_id).start(arguments)

    def stop(
        self,
        process_id: str,
    ) -> bool:

        return self.get(process_id).stop()

    def stop_all(self) -> None:
        """
        Stop all managed processes in reverse
        registration order.

        Register the Stream Host first so it stops last.
        """

        with self._lock:

            processes = list(
                self._processes.values()
            )

        for process in reversed(processes):

            process.stop()

    # ---------------------------------------------------------
    # Monitoring
    # ---------------------------------------------------------

    def get_status(self) -> dict[str, dict[str, Any]]:

        with self._lock:

            processes = list(
                self._processes.items()
            )

        return {
            process_id: process.get_status()
            for process_id, process in processes
        }

    def has_running_processes(self) -> bool:

        with self._lock:

            processes = list(
                self._processes.values()
            )

        return any(
            process.is_running
            for process in processes
        )