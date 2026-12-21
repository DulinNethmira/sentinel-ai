"""Redesigned OBSIDIAN GLASS Match History library with search, filtering, and sort."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.persistence import MatchAnalysisReport, RecordingSession
from sentinel_ai.ui.icons import make_icon
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.widgets import (
    CustomScrollArea,
    EmptyStateWidget,
    GlassCard,
    GlassPanel,
    IconButton,
    SearchField,
    StatusBadge,
)


class MatchHistoryPage(QWidget):
    """Searchable glass card library of local recordings and analyzed match reports."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._row_cards: list[GlassPanel] = []

        main = QVBoxLayout(self)
        main.setContentsMargins(24, 18, 24, 24)
        main.setSpacing(14)

        # Search, status filter, sort & actions toolbar
        bar = GlassCard(padding=14)
        row = QHBoxLayout()
        row.setSpacing(10)

        self.search_input = SearchField("Search by title, map, or agent...")
        self.search_input.textChanged.connect(self.refresh)
        row.addWidget(self.search_input, 1)

        self.status_filter = QComboBox()
        self.status_filter.addItems(["All Statuses", "analyzed", "recorded", "analyzing", "failed"])
        self.status_filter.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.status_filter)

        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Newest First", "newest")
        self.sort_combo.addItem("Highest Score", "score")
        self.sort_combo.addItem("Longest Duration", "duration")
        self.sort_combo.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.sort_combo)

        self.import_btn = QPushButton("  Import Recording")
        self.import_btn.setProperty("variant", "primary")
        self.import_btn.setIcon(make_icon("import", "#FFFFFF", 15))
        self.import_btn.clicked.connect(self._on_import_clicked)
        row.addWidget(self.import_btn)

        self.refresh_btn = IconButton("refresh", tooltip="Refresh match history")
        self.refresh_btn.clicked.connect(self.refresh)
        row.addWidget(self.refresh_btn)

        bar.body_layout().addLayout(row)
        main.addWidget(bar)

        self.empty_state = EmptyStateWidget(
            "No Matches Found",
            "No recordings match your current filter, or your library is empty. Record a match "
            "or import an existing MP4 recording.",
            "Import Video Recording",
            icon_name="history",
        )
        self.empty_state.action_clicked.connect(self._on_import_clicked)
        main.addWidget(self.empty_state)

        self.scroll = CustomScrollArea()
        list_host = QWidget()
        self.scroll.setWidget(list_host)
        self.rows_layout = QVBoxLayout(list_host)
        self.rows_layout.setContentsMargins(0, 0, 4, 0)
        self.rows_layout.setSpacing(10)
        main.addWidget(self.scroll, 1)

        self._controller.data_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        query = self.search_input.text().strip().lower()
        status_sel = self.status_filter.currentText()
        sort_key = self.sort_combo.currentData() or "newest"

        recordings = self._controller.list_recordings()
        reports_by_rec = {r.recording_id: r for r in self._controller.list_reports()}

        filtered: list[tuple[RecordingSession, MatchAnalysisReport | None]] = []
        for rec in recordings:
            if status_sel != "All Statuses" and rec.status != status_sel:
                continue
            rep = reports_by_rec.get(rec.id)
            haystack = rec.title.lower()
            if rep:
                haystack += f" {rep.map_name.lower()} {rep.agent_name.lower()}"
            if query and query not in haystack:
                continue
            filtered.append((rec, rep))

        if sort_key == "score":
            filtered.sort(
                key=lambda item: item[1].overall_rating if item[1] is not None else -1.0,
                reverse=True,
            )
        elif sort_key == "duration":
            filtered.sort(key=lambda item: item[0].duration_seconds, reverse=True)

        has_rows = bool(filtered)
        self.empty_state.setVisible(not has_rows)
        self.scroll.setVisible(has_rows)

        while self.rows_layout.count():
            item = self.rows_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._row_cards.clear()

        for rec, rep in filtered:
            card = GlassPanel(padding=14)
            hl = QHBoxLayout()
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(14)

            # Optional keyframe preview thumbnail if analyzed & present on disk
            thumb_lbl = QLabel()
            thumb_lbl.setFixedSize(104, 58)
            thumb_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb_lbl.setStyleSheet(
                "background-color: rgba(9, 12, 20, 0.85); "
                "border: 1px solid rgba(255, 255, 255, 0.09); border-radius: 8px;"
            )
            thumb_path = next(
                (m.thumbnail_path for m in (rep.mistakes if rep else []) if m.thumbnail_path),
                None,
            )
            if thumb_path and Path(thumb_path).is_file():
                pix = QPixmap(thumb_path).scaled(
                    104,
                    58,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                thumb_lbl.setPixmap(pix)
            else:
                icon_kind = "record" if not rep else "analysis"
                thumb_lbl.setPixmap(make_icon(icon_kind, "#6B7B94", 20).pixmap(20, 20))
            hl.addWidget(thumb_lbl)

            # Match metadata column
            col = QVBoxLayout()
            col.setSpacing(4)
            top_meta = QHBoxLayout()
            top_meta.setSpacing(8)
            title_lbl = QLabel(rec.title)
            title_lbl.setStyleSheet("font-weight: 600; font-size: 13.5px; color: #F1F5F9;")
            top_meta.addWidget(title_lbl)

            tone = {
                "analyzed": "success",
                "recording": "danger",
                "failed": "danger",
                "analyzing": "blue",
                "preprocessing": "blue",
            }.get(rec.status, "neutral")
            top_meta.addWidget(StatusBadge(rec.status.upper(), tone))
            top_meta.addStretch(1)
            col.addLayout(top_meta)

            video_str = (
                f"{rec.width}×{rec.height} @ {rec.fps} FPS" if rec.width else f"{rec.fps} FPS"
            )
            details_parts = [
                rec.created_at.strftime("%Y-%m-%d %H:%M"),
                AppController.format_duration(rec.duration_seconds),
                video_str,
            ]
            if rep:
                details_parts.append(f"{rep.map_name} · {rep.agent_name} ({rep.scoreline})")
            details_lbl = QLabel(" · ".join(details_parts))
            details_lbl.setProperty("role", "muted")
            col.addWidget(details_lbl)

            if rep and rep.executive_summary:
                summary_lbl = QLabel(rep.executive_summary)
                summary_lbl.setProperty("role", "subtitle")
                summary_lbl.setWordWrap(True)
                col.addWidget(summary_lbl)

            hl.addLayout(col, 1)

            # Right score + action controls
            if rep:
                hl.addWidget(StatusBadge(f"App Score {rep.overall_rating:.1f}", "purple"))

            inspect_btn = QPushButton("Inspect Report" if rep else "Analyze")
            inspect_btn.setToolTip(f"Open Match Analysis for {rec.title}")
            inspect_btn.clicked.connect(
                lambda _c=False, rid=rec.id: self._controller.navigation_requested.emit(
                    "match_analysis", rid
                )
            )
            hl.addWidget(inspect_btn)

            if rep:
                coach_btn = QPushButton("Coach")
                coach_btn.setProperty("variant", "primary")
                coach_btn.setToolTip(f"Open Coaching Centre for {rec.title}")
                coach_btn.clicked.connect(
                    lambda _c=False, rep_id=rep.id: self._controller.navigation_requested.emit(
                        "coaching_centre", rep_id
                    )
                )
                hl.addWidget(coach_btn)

            del_btn = IconButton(
                "trash",
                tooltip="Remove recording from local database (keeps video file)",
                color="#FCA5A5",
                variant="danger",
            )
            del_btn.setAccessibleName(f"Delete {rec.title}")
            del_btn.clicked.connect(
                lambda _c=False, rid=rec.id, title=rec.title: self._confirm_delete(rid, title)
            )
            hl.addWidget(del_btn)

            card.body_layout().addLayout(hl)
            self._row_cards.append(card)
            self.rows_layout.addWidget(card)

        self.rows_layout.addStretch(1)

    @property
    def match_count(self) -> int:
        return len(self._row_cards)

    def _on_import_clicked(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import VALORANT Gameplay Recording",
            str(self._controller.get_recordings_dir()),
            "Video Files (*.mp4 *.mkv *.mov *.avi);;All Files (*.*)",
        )
        if file_path:
            self._controller.import_recording_async(Path(file_path))

    def _confirm_delete(self, recording_id: str, title: str) -> None:
        ans = QMessageBox.question(
            self,
            "Delete Recording",
            f"Remove '{title}' and any linked reports from your local database?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._controller.delete_recording(recording_id, delete_file=False)
