"""Record and flight-pause buttons, plus Menu during a flight."""

from __future__ import annotations

import pygame

from cessna_sim.app.recorder import GameRecorder
from cessna_sim.app.theme import GOLD, MUTED, PANEL, STALL, WHITE, font


class RecordControls:
    def __init__(self, recorder: GameRecorder, width: int) -> None:
        self.recorder = recorder
        self.flight_paused = False
        self.menu_requested = False
        self._record = pygame.Rect(width - 292, 12, 130, 36)
        self._pause = pygame.Rect(width - 154, 12, 138, 36)
        self._menu = pygame.Rect(self._record.x - 8 - 110, self._record.y, 110, self._record.h)

    def filter(
        self,
        events: list[pygame.event.Event],
        *,
        in_flight: bool = False,
    ) -> list[pygame.event.Event]:
        """Handle these buttons and keep the click off the scene underneath."""
        self.menu_requested = False
        remaining: list[pygame.event.Event] = []
        for event in events:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self._record.collidepoint(event.pos):
                    self.recorder.toggle()
                    continue
                if self._pause.collidepoint(event.pos):
                    self.flight_paused = not self.flight_paused
                    continue
                if in_flight and self._menu.collidepoint(event.pos):
                    self.menu_requested = True
                    continue
            elif in_flight and event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.menu_requested = True
                continue
            remaining.append(event)
        return remaining

    def draw(self, screen: pygame.Surface, *, in_flight: bool = False) -> None:
        self._button(
            screen,
            self._record,
            "Stop" if self.recorder.recording else "Record",
            STALL if self.recorder.recording else PANEL,
        )
        self._button(
            screen,
            self._pause,
            "Resume" if self.flight_paused else "Pause",
            GOLD if self.flight_paused else PANEL,
        )
        if in_flight:
            self._button(screen, self._menu, "Menu", PANEL)
        if self.recorder.message:
            note = font(14).render(self.recorder.message, True, MUTED)
            screen.blit(note, (self._record.x, self._record.bottom + 4))

    def _button(self, screen: pygame.Surface, rect: pygame.Rect, label: str, fill: tuple[int, int, int]) -> None:
        pygame.draw.rect(screen, fill, rect, border_radius=4)
        pygame.draw.rect(screen, GOLD, rect, 2, border_radius=4)
        text = font(16, bold=True).render(label, True, WHITE if fill is not GOLD else (24, 28, 32))
        screen.blit(text, text.get_rect(center=rect.center))
