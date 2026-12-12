from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QSplashScreen

from core.themes import BUILTIN_THEMES, Theme, get_app_root, resolve_theme_asset


class TypewriterSplash(QSplashScreen):
    """Start-Poster (Splash Screen) mit Titel 'Die Kochmaschine', Version, Credits & Status."""

    WIDTH = 620
    HEIGHT = 360
    TITLE_TEXT = "Die Kochmaschine"
    SUBTITLE_TEXT = "Cooklang-Küchenwerkstatt · Wochenplan · Typst-Druck"
    CREDIT_TEXT = "Developed by Gemini and a Human"

    def __init__(self, theme: Theme | None = None, version: str = "0.1.0.0", theme_key: str = ""):
        self.theme: Theme = theme or BUILTIN_THEMES["papier"]
        self._theme_key: str = (theme_key or "").strip()
        self.version: str = version
        self._has_custom_image: bool = False
        self._status_text: str = "Starte KochmaschinePY…"
        self._progress: float = 0.0
        self._started_at: float = time.perf_counter()

        pixmap = self._load_or_build_pixmap()
        super().__init__(pixmap, Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.FramelessWindowHint)

    def _find_splash_image(self) -> Path | None:
        # 1. Plugin-Theme vor Plugin-Load: expliziter gespeicherter theme_key hat Vorrang vor Fallback-Theme
        if self._theme_key and self._theme_key != self.theme.key:
            for key in (self._theme_key, self._theme_key.split("_", 1)[0]):
                if not key:
                    continue
                for ext in (".png", ".jpg", ".jpeg", ".webp"):
                    p = resolve_theme_asset(f"splash_{key}{ext}", subdirs=("splash", "images", ""))
                    if p is not None:
                        return p

        # 2. Explizit im Theme konfiguriertes Startbild
        if self.theme.splash_image:
            p = resolve_theme_asset(self.theme.splash_image, subdirs=("", "images", "splash"))
            if p is not None:
                return p

        # 3. Konventions-Fallback nach Theme-Schlüssel (assets/splash/splash_<key>.<ext>)
        for key in (self.theme.key, self.theme.key.split("_", 1)[0]):
            if not key:
                continue
            for ext in (".png", ".jpg", ".jpeg", ".webp"):
                p = resolve_theme_asset(f"splash_{key}{ext}", subdirs=("splash", "images", ""))
                if p is not None:
                    return p

        assets_dir = get_app_root() / "assets"
        for name in ("splash.png", "splash.jpg", "splash.jpeg", "splash.webp"):
            cand = assets_dir / name
            if cand.exists() and cand.is_file():
                return cand
        return None

    def _load_or_build_pixmap(self) -> QPixmap:
        img_path = self._find_splash_image()
        if img_path is not None:
            loaded = QPixmap(str(img_path))
            if not loaded.isNull():
                self._has_custom_image = True
                scaled = loaded.scaled(
                    self.WIDTH,
                    self.HEIGHT,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                crop_x = max(0, (scaled.width() - self.WIDTH) // 2)
                crop_y = max(0, (scaled.height() - self.HEIGHT) // 2)
                return scaled.copy(crop_x, crop_y, self.WIDTH, self.HEIGHT)

        self._has_custom_image = False
        return self._build_fallback_poster()

    def _build_fallback_poster(self) -> QPixmap:
        """Zeichnet ein typografisches Poster im Stil des aktiven Themes."""
        pm = QPixmap(self.WIDTH, self.HEIGHT)
        pm.fill(QColor(self.theme.paper_bg))

        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        grad = QLinearGradient(0, 0, 0, self.HEIGHT)
        grad.setColorAt(0.0, QColor(self.theme.paper_bg))
        grad.setColorAt(1.0, QColor(self.theme.toolbar_bg))
        p.fillRect(0, 0, self.WIDTH, self.HEIGHT, grad)

        p.setPen(QPen(QColor(self.theme.paper_border), 2.0))
        p.drawRect(QRectF(1, 1, self.WIDTH - 2, self.HEIGHT - 2))
        p.setPen(QPen(QColor(self.theme.toolbar_border), 1.0))
        p.drawRect(QRectF(14, 14, self.WIDTH - 28, self.HEIGHT - 28))

        accent = QColor(self.theme.ribbon_accent)
        p.fillRect(QRectF(15, 15, self.WIDTH - 30, 4), accent)

        title_font = QFont("Courier Prime", 26, QFont.Weight.Bold)
        title_font.setStyleHint(QFont.StyleHint.Monospace)
        p.setFont(title_font)
        p.setPen(QColor(self.theme.text_fg))
        p.drawText(
            QRect(36, 82, self.WIDTH - 72, 50),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            self.TITLE_TEXT,
        )

        sub_font = QFont("Georgia", 11)
        sub_font.setItalic(True)
        p.setFont(sub_font)
        p.setPen(QColor(self.theme.comment_fg))
        p.drawText(
            QRect(36, 140, self.WIDTH - 72, 30),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            self.SUBTITLE_TEXT,
        )

        ver_font = QFont("Courier New", 9, QFont.Weight.Bold)
        p.setFont(ver_font)
        p.setPen(QColor(self.theme.comment_fg))
        p.drawText(
            QRect(36, 182, self.WIDTH - 72, 22),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            f"Version {self.version}",
        )

        credit_font = QFont("Segoe UI", 9)
        credit_font.setItalic(True)
        p.setFont(credit_font)
        p.setPen(QColor(self.theme.dim_fg))
        p.drawText(
            QRect(36, 208, self.WIDTH - 72, 22),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            self.CREDIT_TEXT,
        )

        p.end()
        return pm

    def set_status(self, message: str, progress: float | None = None):
        """Aktualisiert Statusmeldung & optionalen Fortschritt (0.0 bis 1.0) sofort sichtbar."""
        self._status_text = message
        if progress is not None:
            self._progress = max(0.0, min(1.0, float(progress)))
        self.repaint()
        QApplication.processEvents()

    def drawContents(self, painter: QPainter):
        """Blendet bei eigenem Bild oben Titel + Version ein und unten Status, Credits + Fortschritt."""
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        if self._has_custom_image:
            top_h = 58
            top_grad = QLinearGradient(0, 0, 0, top_h)
            top_grad.setColorAt(0.0, QColor(18, 16, 14, 215))
            top_grad.setColorAt(1.0, QColor(18, 16, 14, 0))
            painter.fillRect(0, 0, self.WIDTH, top_h, top_grad)

            title_font = QFont("Georgia", 18, QFont.Weight.Bold)
            title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
            painter.setFont(title_font)

            # Leichter Schatten für sicheren Kontrast auf dem Foto
            painter.setPen(QColor(0, 0, 0, 190))
            painter.drawText(
                QRect(21, 9, self.WIDTH - 40, 36),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                self.TITLE_TEXT,
            )
            painter.setPen(QColor("#F5EBD6"))
            painter.drawText(
                QRect(20, 8, self.WIDTH - 40, 36),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                self.TITLE_TEXT,
            )

            # Dezente Versionsnummer oben rechts
            ver_font = QFont("Courier New", 9, QFont.Weight.Bold)
            painter.setFont(ver_font)
            painter.setPen(QColor(0, 0, 0, 175))
            painter.drawText(
                QRect(21, 15, self.WIDTH - 40, 24),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"v{self.version}",
            )
            painter.setPen(QColor("#D8CEBC"))
            painter.drawText(
                QRect(20, 14, self.WIDTH - 40, 24),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"v{self.version}",
            )

        bar_h = 56
        bar_y = self.HEIGHT - bar_h

        painter.fillRect(0, bar_y, self.WIDTH, bar_h, QColor(24, 23, 21, 200))

        # Statusmeldung unten links
        status_font = QFont("Segoe UI", 9)
        painter.setFont(status_font)
        painter.setPen(QColor("#F2EFE9"))
        painter.drawText(
            QRect(20, bar_y + 10, self.WIDTH - 240, 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._status_text,
        )

        # Credits unten rechts (auf eigenem Bild direkt in der Banderole)
        if self._has_custom_image:
            credit_font = QFont("Segoe UI", 8)
            credit_font.setItalic(True)
            painter.setFont(credit_font)
            painter.setPen(QColor("#C8C2B8"))
            painter.drawText(
                QRect(20, bar_y + 10, self.WIDTH - 40, 22),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                self.CREDIT_TEXT,
            )

        # Fortschrittsbalken
        track_x, track_y, track_w, track_h = 20, bar_y + 39, self.WIDTH - 40, 5
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 45))
        painter.drawRoundedRect(QRectF(track_x, track_y, track_w, track_h), 2.5, 2.5)

        fill_w = max(0.0, track_w * self._progress)
        if fill_w > 0:
            painter.setBrush(QColor(self.theme.ribbon_accent))
            painter.drawRoundedRect(QRectF(track_x, track_y, fill_w, track_h), 2.5, 2.5)

    def finish_gracefully(self, window, min_ms: int = 750):
        """Zeigt das Fenster an und schließt das Poster nach einer kurzen Mindestzeit."""
        elapsed_ms = int((time.perf_counter() - self._started_at) * 1000)
        remaining = max(0, min_ms - elapsed_ms)
        if remaining > 0 and self.isVisible():
            QTimer.singleShot(remaining, lambda: self.finish(window))
        else:
            self.finish(window)