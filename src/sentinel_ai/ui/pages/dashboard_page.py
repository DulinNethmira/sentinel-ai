"""Dashboard page: overview, quick actions, KPIs, recent matches, and progress."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.ui.icons import make_icon
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.widgets import (
    CardFrame,
    EmptyStateWidget,
    SparklineChartWidget,
    StatCard,
    StatusBadge,
)


class DashboardPage(QWidget):
    """Primary overview page summarizing real player metrics and recent recordings."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        root_layout.addWidget(scroll)

        container = QWidget()
        scroll.setWidget(container)
        self._main = QVBoxLayout(container)
        self._main.setContentsMargins(26, 22, 26, 28)
        self._main.setSpacing(18)

        # Welcome Hero Card
        hero = CardFrame(padding=22)
        hero_row = QHBoxLayout()
        hero_row.setSpacing(16)

        hero_text = QVBoxLayout()
        hero_text.setSpacing(6)
        self.welcome_label = QLabel("Welcome back, Player")
        self.welcome_label.setProperty("role", "pageTitle")
        self.welcome_sub = QLabel(
            "Record completed VALORANT matches locally and turn them into evidence-backed "
            "post-match coaching."
        )
        self.welcome_sub.setProperty("role", "subtitle")
        self.welcome_sub.setWordWrap(True)
        hero_text.addWidget(self.welcome_label)
        hero_text.addWidget(self.welcome_sub)
        hero_row.addLayout(hero_text, 1)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(10)

        self.start_rec_btn = QPushButton("  Start Recording")
        self.start_rec_btn.setProperty("variant", "primary")
        self.start_rec_btn.setIcon(make_icon("record", "#FFFFFF", 16))
        self.start_rec_btn.clicked.connect(
            lambda: self._controller.navigation_requested.emit("recording_studio", "")
        )

        self.import_rec_btn = QPushButton("  Import Recording")
        self.import_rec_btn.setIcon(make_icon("import", "#E2E8F0", 16))
        self.import_rec_btn.clicked.connect(self._on_import_clicked)

        actions_row.addWidget(self.import_rec_btn)
        actions_row.addWidget(self.start_rec_btn)
        hero_row.addLayout(actions_row)
        hero.body_layout().addLayout(hero_row)
        self._main.addWidget(hero)

        # KPI Row
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(14)

        self.kpi_matches = StatCard(
            "Total Matches Analyzed",
            "0",
            "Completed post-match AI reviews in local database",
        )
        self.kpi_score = StatCard(
            "Average Coaching Score",
            "No data yet",
            "App-generated coaching metric · Not an official VALORANT rank",
            badge_text="APP METRIC",
            badge_tone="purple",
        )
        self.kpi_profile = StatCard(
            "Current Player Profile",
            "Player",
            "No primary roles or agents set yet",
        )
        self.kpi_weakness = StatCard(
            "Most Frequent Weakness",
            "No data yet",
            "Identified only from analyzed match reports",
        )

        kpi_grid.addWidget(self.kpi_matches, 0, 0)
        kpi_grid.addWidget(self.kpi_score, 0, 1)
        kpi_grid.addWidget(self.kpi_profile, 0, 2)
        kpi_grid.addWidget(self.kpi_weakness, 0, 3)
        for col in range(4):
            kpi_grid.setColumnStretch(col, 1)
        self._main.addLayout(kpi_grid)

        # Middle Grid: Improvement Progress + Most Frequent Weaknesses
        mid_grid = QGridLayout()
        mid_grid.setSpacing(16)

        progress_card = CardFrame(padding=18)
        p_head = QHBoxLayout()
        p_title = QLabel("Improvement Progress")
        p_title.setProperty("role", "sectionTitle")
        p_head.addWidget(p_title, 1)
        p_badge = StatusBadge("Skill Snapshots", "blue")
        p_head.addWidget(p_badge)
        progress_card.body_layout().addLayout(p_head)
        p_sub = QLabel(
            "Mean of your 6 tracked performance dimensions across analyzed matches."
        )
        p_sub.setProperty("role", "muted")
        progress_card.body_layout().addWidget(p_sub)
        self.progress_chart = SparklineChartWidget()
        progress_card.body_layout().addWidget(self.progress_chart)

        weaknesses_card = CardFrame(padding=18)
        w_head = QHBoxLayout()
        w_title = QLabel("Most Frequent Weaknesses")
        w_title.setProperty("role", "sectionTitle")
        w_head.addWidget(w_title, 1)
        self.profile_link_btn = QPushButton("Open Profile")
        self.profile_link_btn.setProperty("variant", "ghost")
        self.profile_link_btn.clicked.connect(
            lambda: self._controller.navigation_requested.emit("player_profile", "")
        )
        w_head.addWidget(self.profile_link_btn)
        weaknesses_card.body_layout().addLayout(w_head)

        self.weaknesses_container = QVBoxLayout()
        self.weaknesses_container.setSpacing(8)
        weaknesses_card.body_layout().addLayout(self.weaknesses_container)
        weaknesses_card.body_layout().addStretch(1)

        mid_grid.addWidget(progress_card, 0, 0)
        mid_grid.addWidget(weaknesses_card, 0, 1)
        mid_grid.setColumnStretch(0, 3)
        mid_grid.setColumnStretch(1, 2)
        self._main.addLayout(mid_grid)

        # Recent Matches Section
        recent_card = CardFrame(padding=18)
        r_head = QHBoxLayout()
        r_title = QLabel("Recent Matches & Recordings")
        r_title.setProperty("role", "sectionTitle")
        r_head.addWidget(r_title, 1)
        view_all_btn = QPushButton("View Match History")
        view_all_btn.setProperty("variant", "ghost")
        view_all_btn.clicked.connect(
            lambda: self._controller.navigation_requested.emit("match_history", "")
        )
        r_head.addWidget(view_all_btn)
        recent_card.body_layout().addLayout(r_head)

        self.recent_container = QVBoxLayout()
        self.recent_container.setSpacing(8)
        recent_card.body_layout().addLayout(self.recent_container)
        self._main.addWidget(recent_card)

        self._main.addStretch(1)

        self._controller.data_changed.connect(self.refresh)
        self.refresh()

    def _on_import_clicked(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import VALORANT Gameplay Recording",
            str(self._controller.get_recordings_dir()),
            "Video Files (*.mp4 *.mkv *.mov *.avi);;All Files (*.*)",
        )
        if file_path:
            self._controller.import_recording_async(Path(file_path))

    def refresh(self) -> None:
        profile = self._controller.get_profile()
        agg = self._controller.compute_profile_aggregates()
        snapshots = self._controller.list_skill_snapshots()
        recordings = self._controller.list_recordings()
        reports_by_rec = {
            r.recording_id: r for r in self._controller.list_reports()
        }

        self.welcome_label.setText(f"Welcome back, {profile.player_tag}")
        self.kpi_matches.set_data(str(agg.total_matches))

        if agg.average_coaching_score is not None:
            self.kpi_score.set_data(
                f"{agg.average_coaching_score:.1f} / 100",
                "App-generated coaching metric · Not an official VALORANT rank",
                "APP METRIC",
                "purple",
            )
        else:
            self.kpi_score.set_data(
                "No data yet",
                "App-generated coaching metric · Not an official VALORANT rank",
                "APP METRIC",
                "purple",
            )

        roles_str = ", ".join(profile.primary_roles) if profile.primary_roles else "Roles not set"
        agents_str = (
            ", ".join(profile.favorite_agents[:3])
            if profile.favorite_agents
            else "No agents set"
        )
        self.kpi_profile.set_data(
            profile.player_tag,
            f"{roles_str} · {agents_str}",
        )

        # Weaknesses
        self._clear_layout(self.weaknesses_container)
        if profile.recurring_weaknesses:
            top = profile.recurring_weaknesses[0]
            self.kpi_weakness.set_data(
                top.title,
                f"Observed {top.occurrences} time(s) · {top.category.title()}",
            )
            for w in profile.recurring_weaknesses[:4]:
                row = QFrame()
                row.setProperty("cardSubtle", "true")
                rl = QVBoxLayout(row)
                rl.setContentsMargins(12, 10, 12, 10)
                rl.setSpacing(3)
                top_r = QHBoxLayout()
                lbl = QLabel(w.title)
                lbl.setStyleSheet("font-weight: 600; font-size: 13px;")
                top_r.addWidget(lbl, 1)
                top_r.addWidget(StatusBadge(f"{w.occurrences}x", "warning"))
                rl.addLayout(top_r)
                presc = QLabel(w.latest_prescription)
                presc.setProperty("role", "muted")
                presc.setWordWrap(True)
                rl.addWidget(presc)
                self.weaknesses_container.addWidget(row)
        else:
            self.kpi_weakness.set_data(
                "No data yet",
                "Analyze completed matches to detect recurring habits",
            )
            self.weaknesses_container.addWidget(
                EmptyStateWidget(
                    "No Recurring Weaknesses Recorded",
                    "Once matches are analyzed, recurring mechanical, utility, and economy "
                    "patterns will appear here.",
                )
            )

        # Progress chart from real snapshots
        chart_points: list[tuple[str, float]] = []
        for idx, snap in enumerate(snapshots, start=1):
            s = snap.scores
            mean_val = (
                s.crosshair_placement
                + s.duel_mechanics
                + s.positioning
                + s.utility_usage
                + s.economy_management
                + s.map_awareness
            ) / 6.0
            chart_points.append((f"M{idx} · {snap.recorded_at.strftime('%b %d')}", mean_val))
        self.progress_chart.set_series(chart_points)

        # Recent matches list
        self._clear_layout(self.recent_container)
        if not recordings:
            empty = EmptyStateWidget(
                "No Recordings or Matches Yet",
                "Start a local capture in Recording Studio or import an existing VALORANT MP4 "
                "recording to begin building your match library.",
                "Go to Recording Studio",
            )
            empty.action_clicked.connect(
                lambda: self._controller.navigation_requested.emit("recording_studio", "")
            )
            self.recent_container.addWidget(empty)
            return

        for rec in recordings[:5]:
            report = reports_by_rec.get(rec.id)
            row = QFrame()
            row.setProperty("cardSubtle", "true")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(14, 10, 14, 10)
            rl.setSpacing(12)

            info_col = QVBoxLayout()
            info_col.setSpacing(2)
            title_lbl = QLabel(rec.title)
            title_lbl.setStyleSheet("font-weight: 600; font-size: 13.5px;")
            meta_parts = [
                rec.created_at.strftime("%Y-%m-%d %H:%M"),
                AppController.format_duration(rec.duration_seconds),
                f"{rec.width}x{rec.height} @ {rec.fps} FPS" if rec.width else f"{rec.fps} FPS",
            ]
            if report:
                meta_parts.append(f"{report.map_name} · {report.agent_name} ({report.scoreline})")
            meta_lbl = QLabel(" · ".join(meta_parts))
            meta_lbl.setProperty("role", "muted")
            info_col.addWidget(title_lbl)
            info_col.addWidget(meta_lbl)
            rl.addLayout(info_col, 1)

            if report:
                rl.addWidget(
                    StatusBadge(f"App Score {report.overall_rating:.1f}", "purple")
                )
            tone = {
                "analyzed": "success",
                "recording": "danger",
                "failed": "danger",
                "analyzing": "blue",
                "preprocessing": "blue",
            }.get(rec.status, "neutral")
            rl.addWidget(StatusBadge(rec.status.upper(), tone))

            open_btn = QPushButton("Open")
            open_btn.clicked.connect(
                lambda _c=False, rid=rec.id: self._controller.navigation_requested.emit(
                    "match_analysis", rid
                )
            )
            rl.addWidget(open_btn)
            self.recent_container.addWidget(row)

    @staticmethod
    def _clear_layout(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
