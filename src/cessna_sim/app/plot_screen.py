"""Figures 1–5 drawn inside the game window."""

from __future__ import annotations

import pygame

from cessna_sim.app.theme import GOLD, MUTED, PANEL, TEXT, WHITE, font
from cessna_sim.config import Config
from cessna_sim.plots import figure_rgba, run_figures
from cessna_sim.simulation import RunLog


class PlotScreen:
    def __init__(self, log: RunLog, config: Config) -> None:
        self.config = config
        self.index = 0
        self.pages = _pages(log, config)
        self.note = "" if self.pages else "The figures could not be drawn."

    def update(self, events: list[pygame.event.Event]) -> str | None:
        for event in events:
            if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
                continue
            buttons = self._buttons()
            if buttons["back"].collidepoint(event.pos):
                return "back"
            if buttons["prev"].collidepoint(event.pos):
                self.index = (self.index - 1) % len(self.pages) if self.pages else 0
            elif buttons["next"].collidepoint(event.pos):
                self.index = (self.index + 1) % len(self.pages) if self.pages else 0
        return None

    def draw(self, screen: pygame.Surface) -> None:
        screen.fill((24, 36, 52))
        if self.pages:
            page = self.pages[self.index]
            screen.blit(page, page.get_rect(midtop=(screen.get_width() // 2, 56)))
        elif self.note:
            screen.blit(font(18).render(self.note, True, TEXT), (80, 200))
        labels = (
            ("prev", "Previous"),
            ("next", "Next"),
            ("back", "Back"),
        )
        for name, label in labels:
            rect = self._buttons()[name]
            pygame.draw.rect(screen, GOLD if name == "back" else PANEL, rect, border_radius=4)
            pygame.draw.rect(screen, GOLD, rect, 2, border_radius=4)
            text = font(18, bold=True).render(label, True, WHITE if name != "back" else (24, 28, 32))
            screen.blit(text, text.get_rect(center=rect.center))
        caption = font(16).render(f"Figure {self.index + 1} of {max(1, len(self.pages))}", True, MUTED)
        screen.blit(caption, (980, 678))

    def _buttons(self) -> dict[str, pygame.Rect]:
        return {
            "prev": pygame.Rect(80, 660, 180, 42),
            "next": pygame.Rect(280, 660, 180, 42),
            "back": pygame.Rect(480, 660, 180, 42),
        }


def _pages(log: RunLog, config: Config) -> list[pygame.Surface]:
    import matplotlib.pyplot as plt

    pages: list[pygame.Surface] = []
    width = config.window_width_px - 40
    height = config.window_height_px - 130
    for figure in run_figures(log, config):
        raw, figure_width, figure_height = figure_rgba(figure, width, height)
        plt.close(figure)
        pages.append(pygame.image.frombytes(raw, (figure_width, figure_height), "RGBA").convert())
    return pages
