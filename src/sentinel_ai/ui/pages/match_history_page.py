"""Match History page: searchable, filterable library of recordings and reports."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.ui.icons import make_icon
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.widgets import CardFrame, EmptyStateWidget, StatusBadge


class MatchHistoryPage(QWidget):
    """Searchable table of all local recordings and completed post-match reviews."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller

        main = QVBoxLayout(self)
        main.setContentsMargins(26, 22, 26, 24)
        main.setSpacing(16)

        # Search & filter bar
        bar = CardFrame(padding=14)
        row = QHBoxLayout()
        row.setSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by title, map, or agent...")
        self.search_input.textChanged.connect(self.refresh)
        row.addWidget(self.search_input, 1)

        self.status_filter = QComboBox()
        self.status_filter.addItems(["All Statuses", "recorded", "analyzed", "analyzing", "failed"])
        self.status_filter.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.status_filter)

        self.import_btn = QPushButton("  Import Recording")
        self.import_btn.setProperty("variant", "primary")
        self.import_btn.setIcon(make_icon("import", "#FFFFFF", 15))
        self.import_btn.clicked.connect(self._on_import_clicked)
        row.addWidget(self.import_btn)

        self.refresh_btn = QPushButton()
        self.refresh_btn.setToolTip("Refresh match history")
        self.refresh_btn.setIcon(make_icon("refresh", "#CBD5E1", 15))
        self.refresh_btn.clicked.connect(self.refresh)
        row.addWidget(self.refresh_btn)

        bar.body_layout().addLayout(row)
        main.addWidget(bar)

        self.empty_state = EmptyStateWidget(
            "No Matches Found",
            "No recordings match your current filter, or your library is empty. Record a match "
            "or import an existing MP4 recording.",
            "Import Video Recording",
        )
        self.empty_state.action_clicked.connect(self._on_import_clicked)
        main.addWidget(self.empty_state)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            [
                "Title",
                "Recorded",
                "Duration",
                "Video",
                "Status",
                "Map & Agent",
                "App Coaching Score",
                "Actions",
            ]
        )
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(46)
        main.addWidget(self.table, 1)

        self._controller.data_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        query = self.search_input.text().strip().lower()
        status_sel = self.status_filter.currentText()

        recordings = self._controller.list_recordings()
        reports_by_rec = {r.recording_id: r for r in self._controller.list_reports()}

        filtered = []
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

        has_rows = bool(filtered)
        self.empty_state.setVisible(not has_rows)
        self.table.setVisible(has_rows)
        self.table.setRowCount(0)

        for idx, (rec, rep) in enumerate(filtered):
            self.table.insertRow(idx)
            self.table.setItem(idx, 0, QTableWidgetItem(rec.title))
            self.table.setItem(idx, 1, QTableWidgetItem(rec.created_at.strftime("%Y-%m-%d %H:%M")))
            self.table.setItem(
                idx, 2, QTableWidgetItem(AppController.format_duration(rec.duration_seconds))
            )
            video_str = (
                f"{rec.width}×{rec.height} · {rec.fps}fps"
                if rec.width
                else f"{rec.fps}fps"
            )
            self.table.setItem(idx, 3, QTableWidgetItem(video_str))

            tone = {
                "analyzed": "success",
                "recording": "danger",
                "failed": "danger",
                "analyzing": "blue",
                "preprocessing": "blue",
            }.get(rec.status, "neutral")
            badge_wrap = QWidget()
            bw_l = QHBoxLayout(badge_wrap)
            bw_l.setContentsMargins(6, 4, 6, 4)
            bw_l.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            bw_l.addWidget(StatusBadge(rec.status.upper(), tone))
            self.table.setCellWidget(idx, 4, badge_wrap)

            map_agent = f"{rep.map_name} · {rep.agent_name}" if rep else "Not analyzed"
            score_str = f"{rep.overall_rating:.1f} / 100" if rep else "—"
            self.table.setItem(idx, 5, QTableWidgetItem(map_agent))
            self.table.setItem(idx, 6, QTableWidgetItem(score_str))

            act_widget = QWidget()
            act_l = QHBoxLayout(act_widget)
            act_l.setContentsMargins(4, 4, 4, 4)
            act_l.setSpacing(6)

            inspect_btn = QPushButton("Inspect")
            inspect_btn.setToolTip(f"Open match analysis for {rec.title}")
            inspect_btn.clicked.connect(
                lambda _c=False, rid=rec.id: self._controller.navigation_requested.emit(
                    "match_analysis", rid
                )
            )
            act_l.addWidget(inspect_btn)

            if rep:
                coach_btn = QPushButton("Coach")
                coach_btn.setProperty("variant", "primary")
                coach_btn.setToolTip(f"Open coaching review for {rec.title}")
                coach_btn.clicked.connect(
                    lambda _c=False, rep_id=rep.id: self._controller.navigation_requested.emit(
                        "coaching_centre", rep_id
                    )
                )
                act_l.addWidget(coach_btn)

            del_btn = QPushButton()
            del_btn.setAccessibleName(f"Delete {rec.title}")
            del_btn.setToolTip("Remove recording from local database (keeps video file)")
            del_btn.setProperty("variant", "danger")
            del_btn.setIcon(make_icon("trash", "#FCA5A5", 13))
            del_btn.clicked.connect(
                lambda _c=False, rid=rec.id, title=rec.title: self._confirm_delete(rid, title)
            )
            act_l.addWidget(del_btn)
            self.table.setCellWidget(idx, 7, act_widget)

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
