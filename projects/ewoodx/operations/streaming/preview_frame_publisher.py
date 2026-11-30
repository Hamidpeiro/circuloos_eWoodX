"""
eWoodX optional preview frame publisher.

Publishes an already-processed OpenCV preview frame
as an atomic JPEG file.

Intended for browser preview integration.

This module does not:
    - Acquire camera frames
    - Perform segmentation
    - Modify measurements
    - Publish sensing measurements
    - Manage the sensing lifecycle

Windows-compatible.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import cv2
import numpy as np


class PreviewFramePublisher:
    """
    Publish the latest annotated sensing preview.

    Frames are encoded at a limited frequency.

    The output file is replaced atomically, allowing
    an independent web server process to read it.

    Publishing failures are non-fatal.
    """

    def __init__(
        self,
        output_path: str | Path,
        max_fps: float = 5.0,
        jpeg_quality: int = 75,
    ) -> None:

        self.output_path = Path(
            output_path
        ).resolve()

        self.max_fps = float(max_fps)

        if not (
            0.0 < self.max_fps <= 30.0
        ):
            raise ValueError(
                "max_fps must be between 0 and 30."
            )

        self.jpeg_quality = int(
            jpeg_quality
        )

        if not (
            1 <= self.jpeg_quality <= 100
        ):
            raise ValueError(
                "jpeg_quality must be between 1 and 100."
            )

        self.frame_interval = (
            1.0 / self.max_fps
        )

        self.last_publish_time = (
            -float("inf")
        )

        self.frames_published = 0

        self.last_error: str | None = None

        self.output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

    def publish(
        self,
        frame: np.ndarray,
    ) -> bool:
        """
        Publish one processed preview frame.

        Returns True when a new JPEG is published.

        Frame-rate limiting and encoding failures
        never modify the supplied frame.
        """

        now = time.monotonic()

        if (
            now - self.last_publish_time
            < self.frame_interval
        ):
            return False

        if (
            frame is None
            or not isinstance(
                frame,
                np.ndarray,
            )
            or frame.size == 0
        ):
            return False

        temporary_path = (
            self.output_path.with_name(
                self.output_path.name + ".tmp"
            )
        )

        try:

            success, encoded = cv2.imencode(
                ".jpg",
                frame,
                [
                    cv2.IMWRITE_JPEG_QUALITY,
                    self.jpeg_quality,
                ],
            )

            if not success:
                raise RuntimeError(
                    "OpenCV JPEG encoding failed."
                )

            temporary_path.write_bytes(
                encoded.tobytes()
            )

            os.replace(
                temporary_path,
                self.output_path,
            )

            self.last_publish_time = now

            self.frames_published += 1

            self.last_error = None

            return True

        except Exception as exc:

            self.last_error = str(exc)

            try:
                temporary_path.unlink(
                    missing_ok=True
                )
            except OSError:
                pass

            return False

    def close(self) -> None:
        """
        Remove the temporary preview output.

        Only the explicitly configured preview
        file and its temporary sibling are removed.
        """

        temporary_path = (
            self.output_path.with_name(
                self.output_path.name + ".tmp"
            )
        )

        for path in (
            temporary_path,
            self.output_path,
        ):

            try:
                path.unlink(
                    missing_ok=True
                )

            except OSError:
                pass