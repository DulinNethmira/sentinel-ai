"""Redesigned OBSIDIAN GLASS Dashboard overview with honest metrics and insights."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.ui.icons import make_banner_pixmap, make_icon
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.widgets import (
    ChartContainer,
    CustomScrollArea,
    EmptyStateWidget,
    GlassCard,
    GlassPanel,
    MetricCard,
    SparklineChartWidget,
    StatusBadge,
)


class DashboardPage(QWidget):
    """Primary OBSIDIAN GLASS overview summarizing evidence-backed player metrics."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        scroll = CustomScrollArea()
        self._scroll = scroll
        root_layout.addWidget(scroll)

        container = QWidget()
        self._container = container
        scroll.setWidget(container)
        self._main = QVBoxLayout(container)
        self._main.setContentsMargins(20, 16, 20, 22)
        self._main.setSpacing(14)

        # 1. Compact Ambient Welcome Hero
        hero = QFrame()
        hero.setObjectName("HeroCard")
        hero_l = QHBoxLayout(hero)
        hero_l.setContentsMargins(22, 18, 22, 18)
        hero_l.setSpacing(16)

        hero_text = QVBoxLayout()
        hero_text.setSpacing(5)
        hero_kicker = QLabel("POST-MATCH COMPETITIVE INTELLIGENCE")
        hero_kicker.setStyleSheet(
            "font-size: 10.5px; font-weight: 700; color: #B49AFF; letter-spacing: 1px;"
        )
        self.welcome_label = QLabel("Welcome back, Player")
        self.welcome_label.setProperty("role", "pageTitle")
        self.welcome_sub = QLabel(
            "Capture clean VALORANT footage in Performance Mode and review observable "
            "decisions, timestamps, and drills after the match ends."
        )
        self.welcome_sub.setProperty("role", "subtitle")
        self.welcome_sub.setWordWrap(True)
        hero_text.addWidget(hero_kicker)
        hero_text.addWidget(self.welcome_label)
        hero_text.addWidget(self.welcome_sub)
        hero_l.addLayout(hero_text, 1)

        actions_col = QVBoxLayout()
        actions_col.setSpacing(10)
        banner_pix = make_banner_pixmap(286, 152)
        if banner_pix is not None:
            self.hero_banner_lbl = QLabel()
            self.hero_banner_lbl.setPixmap(banner_pix)
            self.hero_banner_lbl.setFixedSize(286, 152)
            self.hero_banner_lbl.setStyleSheet("border: none; background: transparent;")
            actions_col.addWidget(self.hero_banner_lbl, alignment=Qt.AlignmentFlag.AlignRight)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(10)
        self.import_rec_btn = QPushButton("  Import Recording")
        self.import_rec_btn.setIcon(make_icon("import", "#E2E8F0", 15))
        self.import_rec_btn.clicked.connect(self._on_import_clicked)

        self.start_rec_btn = QPushButton("  Start Recording")
        self.start_rec_btn.setProperty("variant", "primary")
        self.start_rec_btn.setIcon(make_icon("record", "#FFFFFF", 15))
        self.start_rec_btn.clicked.connect(
            lambda: self._controller.navigation_requested.emit("recording_studio", "")
        )

        actions_row.addWidget(self.import_rec_btn)
        actions_row.addWidget(self.start_rec_btn)
        actions_col.addLayout(actions_row)
        hero_l.addLayout(actions_col)
        self._main.addWidget(hero)

        # 2. Performance KPI Row (reflows cleanly between 2x2 and 1x4)
        self._kpi_grid = QGridLayout()
        self._kpi_grid.setSpacing(12)

        self.kpi_matches = MetricCard(
            "Total Matches Analyzed",
            "0",
            "Completed post-match AI reviews in local database",
            icon_name="analysis",
            accent_hex="#65D9FF",
        )
        self.kpi_score = MetricCard(
            "Average Coaching Score",
            "No data yet",
            "App-generated coaching metric · Not an official VALORANT rank",
            badge_text="APP METRIC",
            badge_tone="purple",
            icon_name="activity",
            accent_hex="#B49AFF",
        )
        self.kpi_profile = MetricCard(
            "Current Player Profile",
            "Player",
            "No primary roles or agents set yet",
            icon_name="profile",
            accent_hex="#55D7D0",
        )
        self.kpi_weakness = MetricCard(
            "Most Frequent Weakness",
            "No data yet",
            "Identified only from analyzed match reports",
            icon_name="history",
            accent_hex="#F59E0B",
        )

        self._kpi_cards = (
            self.kpi_matches,
            self.kpi_score,
            self.kpi_profile,
            self.kpi_weakness,
        )
        self._kpi_cols = 0
        self._relayout_kpis(4)
        self._main.addLayout(self._kpi_grid)

        # 3. Middle Grid: Improvement Progress Chart + Frequent Weaknesses Insights
        mid_grid = QGridLayout()
        mid_grid.setSpacing(16)

        progress_card = ChartContainer(
            "Improvement Progress",
            "Mean of your 6 tracked performance dimensions across analyzed matches.",
        )
        self.range_combo = QComboBox()
        self.range_combo.addItem("All Matches", 0)
        self.range_combo.addItem("Last 10", 10)
        self.range_combo.addItem("Last 5", 5)
        self.range_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.range_combo.setMinimumContentsLength(8)
        self.range_combo.setFixedWidth(116)
        self.range_combo.currentIndexChanged.connect(self.refresh)
        progress_card.header.actions_layout.addWidget(self.range_combo)

        self.progress_chart = SparklineChartWidget()
        progress_card.body_layout().addWidget(self.progress_chart)

        # 6-Dimension tracked metrics strip
        self._dim_row = QGridLayout()
        self._dim_row.setSpacing(8)
        self._dim_pills: dict[str, QLabel] = {}
        for idx, (dim_key, dim_lbl) in enumerate(
            (
                ("crosshair", "Crosshair"),
                ("duel", "Duels"),
                ("positioning", "Positioning"),
                ("utility", "Utility"),
                ("economy", "Economy"),
                ("awareness", "Awareness"),
            )
        ):
            pill = GlassPanel(padding=8)
            pill.body_layout().setSpacing(2)
            name_l = QLabel(dim_lbl)
            name_l.setProperty("role", "muted")
            val_l = QLabel("—")
            val_l.setStyleSheet("font-size: 13px; font-weight: 600; color: #E2E8F0;")
            pill.body_layout().addWidget(name_l)
            pill.body_layout().addWidget(val_l)
            self._dim_pills[dim_key] = val_l
            self._dim_row.addWidget(pill, idx // 3, idx % 3)
        progress_card.body_layout().addLayout(self._dim_row)

        weaknesses_card = GlassCard(padding=16)
        weaknesses_card.setMinimumWidth(0)
        w_head = QHBoxLayout()
        w_title_col = QVBoxLayout()
        w_title_col.setSpacing(2)
        w_title = QLabel("Recurring Weaknesses")
        w_title.setProperty("role", "sectionTitle")
        w_sub = QLabel("Repeated habits flagged across match reviews")
        w_sub.setProperty("role", "muted")
        w_sub.setWordWrap(True)
        w_title_col.addWidget(w_title)
        w_title_col.addWidget(w_sub)
        w_head.addLayout(w_title_col, 1)

        self.profile_link_btn = QPushButton("Profile")
        self.profile_link_btn.clicked.connect(
            lambda: self._controller.navigation_requested.emit("player_profile", "")
        )
        w_head.addWidget(self.profile_link_btn)
        weaknesses_card.body_layout().addLayout(w_head)

        self.weaknesses_container = QVBoxLayout()
        self.weaknesses_container.setSpacing(8)
        weaknesses_card.body_layout().addLayout(self.weaknesses_container)
        weaknesses_card.body_layout().addStretch(1)

        progress_card.setMinimumWidth(0)
        mid_grid.addWidget(progress_card, 0, 0)
        mid_grid.addWidget(weaknesses_card, 0, 1)
        mid_grid.setColumnStretch(0, 3)
        mid_grid.setColumnStretch(1, 2)
        self._main.addLayout(mid_grid)

        # 4. Recent Matches & Recordings Preview Cards
        recent_card = GlassCard(padding=18)
        r_head = QHBoxLayout()
        r_title = QLabel("Recent Matches & Recordings")
        r_title.setProperty("role", "sectionTitle")
        r_head.addWidget(r_title, 1)
        view_all_btn = QPushButton("View Match History")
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

    def _relayout_kpis(self, cols: int) -> None:
        if cols == self._kpi_cols:
            return
        self._kpi_cols = cols
        while self._kpi_grid.count():
            self._kpi_grid.takeAt(0)
        for c in range(4):
            self._kpi_grid.setColumnStretch(c, 0)
        for idx, card in enumerate(self._kpi_cards):
            self._kpi_grid.addWidget(card, idx // cols, idx % cols)
        for c in range(cols):
            self._kpi_grid.setColumnStretch(c, 1)

    def resizeEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)  # type: ignore[arg-type]
        avail_w = self._scroll.viewport().width()
        if avail_w > 0:
            self._relayout_kpis(4 if avail_w >= 1180 else 2)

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

        # Compute honest historical delta only if >= 2 real skill snapshots exist
        trend_badge = "APP METRIC"
        trend_tone = "purple"
        if len(snapshots) >= 2:
            s_prev = snapshots[-2].scores
            s_curr = snapshots[-1].scores
            prev_m = (
                s_prev.crosshair_placement
                + s_prev.duel_mechanics
                + s_prev.positioning
                + s_prev.utility_usage
                + s_prev.economy_management
                + s_prev.map_awareness
            ) / 6.0
            curr_m = (
                s_curr.crosshair_placement
                + s_curr.duel_mechanics
                + s_curr.positioning
                + s_curr.utility_usage
                + s_curr.economy_management
                + s_curr.map_awareness
            ) / 6.0
            delta = curr_m - prev_m
            sign = "+" if delta >= 0 else ""
            trend_badge = f"APP METRIC · {sign}{delta:.1f}"
            trend_tone = "success" if delta >= 0 else "warning"

        if agg.average_coaching_score is not None:
            self.kpi_score.set_data(
                f"{agg.average_coaching_score:.1f} / 100",
                "App-generated coaching metric · Not an official VALORANT rank",
                trend_badge,
                trend_tone,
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

        # 6-Dimension breakdown
        if agg.average_skill_scores is not None:
            sc = agg.average_skill_scores
            self._dim_pills["crosshair"].setText(f"{sc.crosshair_placement:.1f}")
            self._dim_pills["duel"].setText(f"{sc.duel_mechanics:.1f}")
            self._dim_pills["positioning"].setText(f"{sc.positioning:.1f}")
            self._dim_pills["utility"].setText(f"{sc.utility_usage:.1f}")
            self._dim_pills["economy"].setText(f"{sc.economy_management:.1f}")
            self._dim_pills["awareness"].setText(f"{sc.map_awareness:.1f}")
        else:
            for lbl in self._dim_pills.values():
                lbl.setText("—")

        # Weaknesses
        self._clear_layout(self.weaknesses_container)
        if profile.recurring_weaknesses:
            top = profile.recurring_weaknesses[0]
            self.kpi_weakness.set_data(
                top.title,
                f"Observed {top.occurrences} time(s) · {top.category.title()}",
            )
            for w in profile.recurring_weaknesses[:4]:
                row = GlassPanel(padding=11)
                top_r = QHBoxLayout()
                lbl = QLabel(w.title)
                lbl.setStyleSheet("font-weight: 600; font-size: 12.5px;")
                top_r.addWidget(lbl, 1)
                top_r.addWidget(StatusBadge(f"{w.occurrences}x · {w.category}", "warning"))
                row.body_layout().addLayout(top_r)

                meta_txt = f"Last seen {w.last_seen_at.strftime('%b %d')} — {w.latest_prescription}"
                presc = QLabel(meta_txt)
                presc.setProperty("role", "muted")
                presc.setWordWrap(True)
                row.body_layout().addWidget(presc)
                self.weaknesses_container.addWidget(row)
        else:
            self.kpi_weakness.set_data(
                "No data yet",
                "Analyze completed matches to detect recurring habits",
            )
            self.weaknesses_container.addWidget(
                EmptyStateWidget(
                    "No Recurring Weaknesses Recorded",
                    "Once matches are analyzed, repeated mechanical, utility, and economy "
                    "patterns will appear here.",
                    icon_name="activity",
                )
            )

        # Progress chart from real snapshots with optional filter window
        limit = int(self.range_combo.currentData() or 0)
        visible_snaps = snapshots[-limit:] if limit > 0 else snapshots
        chart_points: list[tuple[str, float]] = []
        offset = max(0, len(snapshots) - len(visible_snaps))
        for idx, snap in enumerate(visible_snaps, start=offset + 1):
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
                icon_name="record",
            )
            empty.action_clicked.connect(
                lambda: self._controller.navigation_requested.emit("recording_studio", "")
            )
            self.recent_container.addWidget(empty)
            return

        for rec in recordings[:5]:
            report = reports_by_rec.get(rec.id)
            row = GlassPanel(padding=12)
            rl = QHBoxLayout()
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(12)

            info_col = QVBoxLayout()
            info_col.setSpacing(3)
            title_lbl = QLabel(rec.title)
            title_lbl.setStyleSheet("font-weight: 600; font-size: 13px;")
            meta_parts = [
                rec.created_at.strftime("%Y-%m-%d %H:%M"),
                AppController.format_duration(rec.duration_seconds),
                f"{rec.width}×{rec.height} @ {rec.fps} FPS" if rec.width else f"{rec.fps} FPS",
            ]
            if report:
                meta_parts.append(f"{report.map_name} · {report.agent_name} ({report.scoreline})")
            meta_lbl = QLabel(" · ".join(meta_parts))
            meta_lbl.setProperty("role", "muted")
            info_col.addWidget(title_lbl)
            info_col.addWidget(meta_lbl)
            rl.addLayout(info_col, 1)

            if report:
                rl.addWidget(StatusBadge(f"App Score {report.overall_rating:.1f}", "purple"))
            tone = {
                "analyzed": "success",
                "recording": "danger",
                "failed": "danger",
                "analyzing": "blue",
                "preprocessing": "blue",
            }.get(rec.status, "neutral")
            rl.addWidget(StatusBadge(rec.status.upper(), tone))

            open_btn = QPushButton("Open Report" if report else "Inspect")
            open_btn.setProperty("variant", "primary" if report else "default")
            open_btn.clicked.connect(
                lambda _c=False, rid=rec.id: self._controller.navigation_requested.emit(
                    "match_analysis", rid
                )
            )
            rl.addWidget(open_btn)
            row.body_layout().addLayout(rl)
            self.recent_container.addWidget(row)

    @staticmethod
    def _clear_layout(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
