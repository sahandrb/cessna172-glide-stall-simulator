"""Record the pygame window, the game audio, and the microphone.

Frames are copied on the main thread. Pause of the flight is not a pause of
this recorder: a held picture is still written until Record is pressed again.
"""

from __future__ import annotations

import queue
import subprocess
import sys
import threading
import wave
from datetime import datetime
from pathlib import Path

import numpy as np
import pygame

from cessna_sim.config import project_root

_FPS = 30
_RATE = 48000


def accepts_frame(recording: bool, flight_paused: bool) -> bool:
    """Flight pause keeps the picture still. The recorder still stores it."""
    del flight_paused
    return recording


def _ffmpeg() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _no_window_flags() -> int:
    if sys.platform == "win32":
        return subprocess.CREATE_NO_WINDOW
    return 0


class GameRecorder:
    """One mp4 of the window. Game loopback and the microphone share a track."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.recording = False
        self.message = ""
        self._queue: queue.Queue[bytes | None] = queue.Queue(maxsize=90)
        self._stop_audio = threading.Event()
        self._video_thread: threading.Thread | None = None
        self._audio_threads: list[threading.Thread] = []
        self._chunks: dict[str, list[np.ndarray]] = {"loop": [], "mic": []}
        self._lock = threading.Lock()
        self._frame_acc = 0.0
        self._frame_count = 0
        self._video_path: Path | None = None
        self._audio_path: Path | None = None
        self._output_path: Path | None = None

    def toggle(self) -> None:
        if self.recording:
            self.stop()
        else:
            self.start()

    def start(self) -> None:
        if self.recording:
            return
        folder = project_root() / "outputs" / "recordings"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._output_path = folder / f"recording_{stamp}.mp4"
        self._video_path = folder / f"recording_{stamp}.video.mp4"
        self._audio_path = folder / f"recording_{stamp}.wav"
        self._frame_acc = 0.0
        self._frame_count = 0
        self._chunks = {"loop": [], "mic": []}
        self._stop_audio.clear()
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        self._video_thread = threading.Thread(target=self._write_video, name="record-video", daemon=True)
        self._video_thread.start()
        self._start_audio()
        self.recording = True
        self.message = "Recording"

    def push_frame(self, surface: pygame.Surface, dt_s: float, flight_paused: bool) -> None:
        """Copy one window frame. Called on the pygame thread after drawing."""
        if not accepts_frame(self.recording, flight_paused):
            return
        self._frame_acc += dt_s
        if self._frame_acc < 1.0 / _FPS:
            return
        self._frame_acc -= 1.0 / _FPS
        if surface.get_size() != (self.width, self.height):
            surface = pygame.transform.scale(surface, (self.width, self.height))
        raw = pygame.image.tobytes(surface, "RGB")
        try:
            self._queue.put(raw, timeout=0.05)
        except queue.Full:
            return

    def stop(self) -> Path | None:
        if not self.recording and self._video_thread is None:
            return None
        self.recording = False
        self._enqueue_sentinel()
        if self._video_thread is not None:
            self._video_thread.join(timeout=30)
            self._video_thread = None
        self._stop_audio.set()
        for thread in self._audio_threads:
            thread.join(timeout=3)
        self._audio_threads = []
        path = self._mux()
        self.message = f"Saved {path.name}" if path is not None else "Recording was not written."
        return path

    def _enqueue_sentinel(self) -> None:
        while True:
            try:
                self._queue.put(None, timeout=0.2)
                return
            except queue.Full:
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    return

    def _write_video(self) -> None:
        assert self._video_path is not None
        command = [
            _ffmpeg(),
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{self.width}x{self.height}",
            "-r",
            str(_FPS),
            "-i",
            "pipe:0",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "veryfast",
            str(self._video_path),
        ]
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=_no_window_flags(),
        )
        assert process.stdin is not None
        count = 0
        while True:
            frame = self._queue.get()
            if frame is None:
                break
            try:
                process.stdin.write(frame)
                count += 1
            except (BrokenPipeError, OSError):
                break
        try:
            process.stdin.close()
        except OSError:
            pass
        process.wait(timeout=30)
        self._frame_count = count

    def _start_audio(self) -> None:
        loopback, microphone = _audio_devices()
        for name, device in (("loop", loopback), ("mic", microphone)):
            if device is None:
                continue
            thread = threading.Thread(
                target=self._capture,
                args=(name, device),
                name=f"record-{name}",
                daemon=True,
            )
            thread.start()
            self._audio_threads.append(thread)

    def _capture(self, name: str, device) -> None:
        try:
            with device.recorder(samplerate=_RATE, channels=2) as recorder:
                while not self._stop_audio.is_set():
                    block = np.asarray(recorder.record(numframes=_RATE // 10), dtype=np.float32)
                    if block.ndim == 1:
                        block = np.column_stack((block, block))
                    with self._lock:
                        self._chunks[name].append(block[:, :2])
        except Exception:
            return

    def _mux(self) -> Path | None:
        if self._video_path is None or self._output_path is None or self._frame_count <= 0:
            self._cleanup_temps()
            return None
        if not self._video_path.exists() or self._video_path.stat().st_size == 0:
            self._cleanup_temps()
            return None
        mixed = _mix(self._chunks["loop"], self._chunks["mic"], self._frame_count / _FPS)
        command = [_ffmpeg(), "-y", "-i", str(self._video_path)]
        if mixed.size and self._audio_path is not None:
            _write_wav(self._audio_path, mixed)
            command.extend(["-i", str(self._audio_path), "-c:v", "copy", "-c:a", "aac", "-shortest"])
        else:
            command.extend(["-c:v", "copy", "-an"])
        command.append(str(self._output_path))
        result = subprocess.run(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=_no_window_flags(),
            check=False,
        )
        self._cleanup_temps()
        if result.returncode != 0 or not self._output_path.exists():
            return None
        return self._output_path

    def _cleanup_temps(self) -> None:
        for path in (self._video_path, self._audio_path):
            if path is not None and path.exists():
                path.unlink()


def _mix(loop_blocks: list[np.ndarray], mic_blocks: list[np.ndarray], seconds: float) -> np.ndarray:
    tracks = [_concat(loop_blocks), _concat(mic_blocks)]
    usable = [track for track in tracks if track.size]
    if not usable or seconds <= 0.0:
        return np.zeros((0, 2), dtype=np.float32)
    length = max(track.shape[0] for track in usable)
    target = max(1, int(round(seconds * _RATE)))
    mixed = np.zeros((max(length, target), 2), dtype=np.float32)
    for track in usable:
        mixed[: track.shape[0]] += track
    np.clip(mixed[:target], -1.0, 1.0, out=mixed[:target])
    return mixed[:target]


def _concat(blocks: list[np.ndarray]) -> np.ndarray:
    if not blocks:
        return np.zeros((0, 2), dtype=np.float32)
    return np.concatenate(blocks, axis=0)


def _write_wav(path: Path, samples: np.ndarray) -> None:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(_RATE)
        handle.writeframes(pcm.tobytes())


def _audio_devices() -> tuple[object | None, object | None]:
    try:
        import soundcard as sc
    except Exception:
        return None, None
    loopback = None
    microphone = None
    try:
        speaker = sc.default_speaker()
        loopback = sc.get_microphone(id=str(speaker.name), include_loopback=True)
    except Exception:
        loopback = None
    try:
        microphone = sc.default_microphone()
    except Exception:
        microphone = None
    return loopback, microphone
