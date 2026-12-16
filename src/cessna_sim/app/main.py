"""Window loop: setup, the glide, then the results."""

from __future__ import annotations

import os

import pygame

from cessna_sim.app.flight import FlightSession
from cessna_sim.app.plot_screen import PlotScreen
from cessna_sim.app.record_controls import RecordControls
from cessna_sim.app.recorder import GameRecorder
from cessna_sim.app.results_screen import ResultsScreen
from cessna_sim.app.setup_screen import SetupScreen
from cessna_sim.config import DEFAULT_CONFIG, Config, format_startup_log
from cessna_sim.plots import homework_part_d
from cessna_sim.simulation import run_log_from_trajectory


def run_app(config: Config = DEFAULT_CONFIG) -> int:
    os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
    pygame.init()
    pygame.display.set_caption("Cessna 172 glide and stall test")
    screen = pygame.display.set_mode((config.window_width_px, config.window_height_px))
    clock = pygame.time.Clock()
    print(format_startup_log(config))
    setup = SetupScreen(config)
    flight: FlightSession | None = None
    results: ResultsScreen | None = None
    plots: PlotScreen | None = None
    recorder = GameRecorder(config.window_width_px, config.window_height_px)
    controls = RecordControls(recorder, config.window_width_px)
    scene = "setup"
    trails: list[tuple[list[float], list[float]]] = []
    running = True
    while running:
        dt = clock.tick(60) / 1000.0
        in_flight = scene == "flight" and flight is not None
        events = controls.filter(pygame.event.get(), in_flight=in_flight)
        for event in events:
            if event.type == pygame.QUIT:
                running = False
        keys = pygame.key.get_pressed()
        if in_flight and controls.menu_requested and flight is not None:
            _return_to_setup(flight, controls)
            flight = None
            scene = "setup"
        if scene == "flight" and flight is not None:
            flight.paused = controls.flight_paused
        if scene == "setup":
            setup.update(events)
            setup.draw(screen)
            request = setup.consume_run()
            if request is not None:
                if request["mode"] == "homework":
                    homework_config = _config_with_alpha(config, request["alpha"])
                    trajectory = homework_part_d(homework_config)
                    results = ResultsScreen(
                        run_log_from_trajectory(trajectory, homework_config),
                        trajectory.message or "Homework part (d) finished.",
                        homework_config,
                    )
                    scene = "results"
                else:
                    flight = FlightSession(
                        request["altitude"],
                        request["alpha"],
                        request["t_max"],
                        config,
                        trails,
                    )
                    controls.flight_paused = False
                    flight.paused = False
                    scene = "flight"
        elif scene == "flight" and flight is not None:
            flight.update(dt, events, keys)
            flight.draw(screen)
            if flight.done and flight.finished_log is not None:
                flight.audio.stop()
                trails.append((list(flight.path_r), list(flight.path_h)))
                message = flight.finished_log.message or "Run finished."
                results = ResultsScreen(flight.finished_log, message, config)
                scene = "results"
        elif scene == "results" and results is not None:
            action = results.update(events)
            if action == "again":
                scene = "setup"
            elif action == "plots":
                plots = PlotScreen(results.log, config)
                scene = "plots"
            else:
                results.draw(screen)
        elif scene == "plots" and plots is not None:
            if plots.update(events) == "back":
                scene = "results"
            else:
                plots.draw(screen)
        controls.draw(screen, in_flight=scene == "flight" and flight is not None)
        recorder.push_frame(screen, dt, controls.flight_paused)
        pygame.display.flip()
    if recorder.recording:
        recorder.stop()
    if flight is not None:
        flight.audio.stop()
    if pygame.mixer.get_init() is not None:
        pygame.mixer.quit()
    pygame.quit()
    return 0


def _return_to_setup(flight: FlightSession, controls: RecordControls) -> None:
    """Drop the glide and its sounds. Leave any recording running."""
    flight.audio.stop()
    flight.audio.release()
    controls.flight_paused = False


def _config_with_alpha(config: Config, alpha_deg: float) -> Config:
    from dataclasses import replace

    return replace(config, default_alpha_deg=alpha_deg)
