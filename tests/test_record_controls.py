"""Menu and Escape leave a flight. They do not stop a recording."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from cessna_sim.app.main import _return_to_setup
from cessna_sim.app.record_controls import RecordControls
from cessna_sim.app.theme import PANEL


class _Recorder:
    def __init__(self) -> None:
        self.recording = True
        self.message = "Recording"
        self.toggles = 0
        self.stops = 0

    def toggle(self) -> None:
        self.toggles += 1
        self.recording = not self.recording

    def stop(self) -> None:
        self.stops += 1
        self.recording = False


@pytest.fixture(scope="module")
def pygame_ready():
    pygame.init()
    yield
    pygame.quit()


def _key(key: int) -> pygame.event.Event:
    return pygame.event.Event(pygame.KEYDOWN, key=key)


def _click(pos: tuple[int, int]) -> pygame.event.Event:
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)


def test_escape_and_menu_leave_flight_without_stopping_recording(pygame_ready) -> None:
    del pygame_ready
    recorder = _Recorder()
    controls = RecordControls(recorder, 1280)
    assert not controls._menu.colliderect(controls._record)
    assert not controls._menu.colliderect(controls._pause)
    passed = controls.filter(
        [_click(controls._menu.center), _key(pygame.K_ESCAPE), _key(pygame.K_d)],
        in_flight=True,
    )
    assert controls.menu_requested
    assert [event.key for event in passed] == [pygame.K_d]
    assert recorder.recording
    assert recorder.toggles == 0
    assert recorder.stops == 0
    controls.filter([], in_flight=True)
    assert not controls.menu_requested


def test_menu_is_ignored_off_the_flight(pygame_ready) -> None:
    del pygame_ready
    controls = RecordControls(_Recorder(), 1280)
    events = [_key(pygame.K_ESCAPE), _click(controls._menu.center)]
    passed = controls.filter(events, in_flight=False)
    assert not controls.menu_requested
    assert passed == events


def test_record_and_pause_still_work_during_flight(pygame_ready) -> None:
    del pygame_ready
    recorder = _Recorder()
    recorder.recording = False
    controls = RecordControls(recorder, 1280)
    controls.filter(
        [_click(controls._record.center), _click(controls._pause.center)],
        in_flight=True,
    )
    assert recorder.toggles == 1
    assert recorder.stops == 0
    assert controls.flight_paused
    assert not controls.menu_requested


def test_menu_button_draws_only_in_flight(pygame_ready) -> None:
    del pygame_ready
    screen = pygame.Surface((1280, 720))
    controls = RecordControls(_Recorder(), 1280)
    sample = (controls._menu.x + 6, controls._menu.y + 6)
    controls.draw(screen, in_flight=False)
    assert screen.get_at(sample) == pygame.Color(0, 0, 0, 255)
    controls.draw(screen, in_flight=True)
    assert screen.get_at(sample)[:3] == PANEL


def test_return_to_setup_silences_audio_and_clears_pause(pygame_ready) -> None:
    del pygame_ready

    class _Audio:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def stop(self) -> None:
            self.calls.append("stop")

        def release(self) -> None:
            self.calls.append("release")

    class _Flight:
        def __init__(self) -> None:
            self.audio = _Audio()

    flight = _Flight()
    recorder = _Recorder()
    controls = RecordControls(recorder, 1280)
    controls.flight_paused = True
    _return_to_setup(flight, controls)
    assert flight.audio.calls == ["stop", "release"]
    assert controls.flight_paused is False
    assert recorder.recording
    assert recorder.stops == 0
