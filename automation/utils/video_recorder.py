"""Pure-Python MJPEG AVI video recorder for Selenium Chrome execution."""

from __future__ import annotations

import base64
import re
import struct
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from selenium.webdriver.remote.webdriver import WebDriver


def _extract_jpeg_dimensions(jpeg_bytes: bytes) -> tuple[int, int]:
    """Read width and height from JPEG SOF marker; fallback to 1440x900."""
    i = 2
    length = len(jpeg_bytes)
    while i + 9 < length:
        if jpeg_bytes[i] != 0xFF:
            break
        marker = jpeg_bytes[i + 1]
        if marker in {0xC0, 0xC1, 0xC2}:
            height, width = struct.unpack(">HH", jpeg_bytes[i + 5 : i + 9])
            return width, height
        if marker in {0xD8, 0xD9}:
            i += 2
            continue
        seg_len = struct.unpack(">H", jpeg_bytes[i + 2 : i + 4])[0]
        i += 2 + seg_len
    return 1440, 900


def _write_mjpeg_avi(output_path: Path, frames: list[bytes], fps: int = 4) -> Path:
    """Assemble a valid RIFF/AVI MJPEG video file with idx1 index using stdlib only."""
    width, height = _extract_jpeg_dimensions(frames[0])
    frame_count = len(frames)
    usec_per_frame = int(1_000_000 / max(1, fps))

    movi_chunks = bytearray()
    index_entries = bytearray()
    offset = 4  # relative to 'movi' list data start

    for frame in frames:
        pad = b"\x00" if (len(frame) % 2 == 1) else b""
        chunk_header = b"00dc" + struct.pack("<I", len(frame))
        movi_chunks.extend(chunk_header)
        movi_chunks.extend(frame)
        movi_chunks.extend(pad)
        # dwChunkId, dwFlags (AVIIF_KEYFRAME=0x10), dwOffset, dwSize
        index_entries.extend(struct.pack("<4sIII", b"00dc", 0x10, offset, len(frame)))
        offset += 8 + len(frame) + len(pad)

    max_frame_size = max(len(f) for f in frames)
    avih = struct.pack(
        "<IIIIIIIIIIIIII",
        usec_per_frame,         # dwMicroSecPerFrame
        max_frame_size * fps,   # dwMaxBytesPerSec
        0,                      # dwPaddingGranularity
        0x10,                   # dwFlags (AVIF_HASINDEX)
        frame_count,            # dwTotalFrames
        0,                      # dwInitialFrames
        1,                      # dwStreams
        max_frame_size,         # dwSuggestedBufferSize
        width,                  # dwWidth
        height,                 # dwHeight
        0, 0, 0, 0,             # dwReserved[4]
    )
    avih_chunk = b"avih" + struct.pack("<I", len(avih)) + avih

    strh = struct.pack(
        "<4s4sIHHIIIIIIIIhhhh",
        b"vids",        # fccType
        b"MJPG",        # fccHandler
        0,              # dwFlags
        0,              # wPriority
        0,              # wLanguage
        0,              # dwInitialFrames
        1,              # dwScale
        fps,            # dwRate
        0,              # dwStart
        frame_count,    # dwLength
        max_frame_size, # dwSuggestedBufferSize
        0,              # dwQuality
        0,              # dwSampleSize
        0, 0, width, height,
    )
    strh_chunk = b"strh" + struct.pack("<I", len(strh)) + strh

    strf = struct.pack(
        "<IiiHH4sIIIII",
        40,                 # biSize
        width,              # biWidth
        height,             # biHeight
        1,                  # biPlanes
        24,                 # biBitCount
        b"MJPG",            # biCompression
        width * height * 3, # biSizeImage
        0, 0, 0, 0,
    )
    strf_chunk = b"strf" + struct.pack("<I", len(strf)) + strf

    strl_body = b"strl" + strh_chunk + strf_chunk
    strl_list = b"LIST" + struct.pack("<I", len(strl_body)) + strl_body

    hdrl_body = b"hdrl" + avih_chunk + strl_list
    hdrl_list = b"LIST" + struct.pack("<I", len(hdrl_body)) + hdrl_body

    movi_body = b"movi" + bytes(movi_chunks)
    movi_list = b"LIST" + struct.pack("<I", len(movi_body)) + movi_body

    idx1_chunk = b"idx1" + struct.pack("<I", len(index_entries)) + bytes(index_entries)

    riff_body = b"AVI " + hdrl_list + movi_list + idx1_chunk
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("wb") as fh:
        fh.write(b"RIFF")
        fh.write(struct.pack("<I", len(riff_body)))
        fh.write(riff_body)
    return output_path


class BrowserVideoRecorder:
    """Captures Chrome frames via CDP Page.captureScreenshot into an MJPEG .avi video."""

    def __init__(self, driver: WebDriver, recordings_dir: Path, test_name: str, fps: int = 4):
        self.driver = driver
        self.recordings_dir = recordings_dir
        self.safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", test_name).strip("_")
        self.fps = fps
        self._frames: list[bytes] = []
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()

    def _capture_loop(self) -> None:
        interval = 1.0 / max(1, self.fps)
        while not self._stop_event.is_set():
            started = time.monotonic()
            try:
                res = self.driver.execute_cdp_cmd(
                    "Page.captureScreenshot",
                    {"format": "jpeg", "quality": 70, "fromSurface": True},
                )
                b64 = res.get("data")
                if b64:
                    frame = base64.b64decode(b64)
                    with self._lock:
                        self._frames.append(frame)
            except Exception:
                # Ignore transient frame capture errors while navigating or shutting down
                pass
            elapsed = time.monotonic() - started
            remaining = interval - elapsed
            if remaining > 0:
                self._stop_event.wait(remaining)

    def stop_and_save(self) -> Path | None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
        with self._lock:
            frames = list(self._frames)
        if not frames:
            return None
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out = self.recordings_dir / f"{self.safe_name}_{ts}.avi"
        return _write_mjpeg_avi(out, frames, fps=self.fps)
