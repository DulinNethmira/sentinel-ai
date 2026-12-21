"""Player Profile page: longitudinal skill metrics, map/agent splits, and habits."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.persistence import AgentRole
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.widgets import (
    CardFrame,
    DualTrendChartWidget,
    EmptyStateWidget,
    HorizontalBarChartWidget,
    SkillProgressBar,
    SparklineChartWidget,
    StatCard,
    StatusBadge,
)

_ROLES: tuple[AgentRole, ...] = ("Duelist", "Initiator", "Controller", "Sentinel")


class PlayerProfilePage(QWidget):
    """Displays strictly data-backed development metrics, map/agent splits, and habits."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        root_layout.addWidget(scroll)

        container = QWidget()
        scroll.setWidget(container)
        main = QVBoxLayout(container)
        main.setContentsMargins(24, 18, 24, 24)
        main.setSpacing(16)

        # Player Identity Card (Editable & Persistent)
        id_card = CardFrame(padding=18)
        id_head = QHBoxLayout()
        id_title = QLabel("Player Identity & Preferences")
        id_title.setProperty("role", "sectionTitle")
        id_head.addWidget(id_title, 1)
        self.save_id_btn = QPushButton("Save Profile")
        self.save_id_btn.setProperty("variant", "primary")
        self.save_id_btn.clicked.connect(self._on_save_identity)
        id_head.addWidget(self.save_id_btn)
        self.clear_history_btn = QPushButton("Delete History && Audio")
        self.clear_history_btn.setProperty("variant", "danger")
        self.clear_history_btn.clicked.connect(self._on_delete_all_history)
        id_head.addWidget(self.clear_history_btn)
        id_card.body_layout().addLayout(id_head)

        id_grid = QGridLayout()
        id_grid.setSpacing(12)

        tag_lbl = QLabel("Player Tag")
        tag_lbl.setProperty("role", "subtitle")
        self.tag_input = QLineEdit()
        self.tag_input.setPlaceholderText("e.g., AceSentinel#NA1")
        id_grid.addWidget(tag_lbl, 0, 0)
        id_grid.addWidget(self.tag_input, 1, 0)

        fav_lbl = QLabel("Favorite Agents (comma-separated)")
        fav_lbl.setProperty("role", "subtitle")
        self.agents_input = QLineEdit()
        self.agents_input.setPlaceholderText("e.g., Omen, Jett, Sova")
        id_grid.addWidget(fav_lbl, 0, 1)
        id_grid.addWidget(self.agents_input, 1, 1)

        roles_lbl = QLabel("Primary Roles")
        roles_lbl.setProperty("role", "subtitle")
        roles_row = QHBoxLayout()
        roles_row.setSpacing(14)
        self._role_checks: dict[AgentRole, QCheckBox] = {}
        for role in _ROLES:
            chk = QCheckBox(role)
            self._role_checks[role] = chk
            roles_row.addWidget(chk)
        roles_row.addStretch(1)
        id_grid.addWidget(roles_lbl, 2, 0, 1, 2)
        id_grid.addLayout(roles_row, 3, 0, 1, 2)

        id_card.body_layout().addLayout(id_grid)
        main.addWidget(id_card)

        # Overall Development KPIs
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(14)
        self.kpi_overall = StatCard(
            "Overall Development Score",
            "No supporting data",
            "App-generated coaching metric · Not an official VALORANT rank",
            badge_text="APP METRIC",
            badge_tone="purple",
        )
        self.kpi_matches = StatCard(
            "Analyzed Matches",
            "0",
            "Total reports persisted in SQLite",
        )
        self.kpi_tokens = StatCard(
            "Tracked Gemini Tokens",
            "0",
            "Cumulative tokens across saved match reports",
        )
        kpi_grid.addWidget(self.kpi_overall, 0, 0)
        kpi_grid.addWidget(self.kpi_matches, 0, 1)
        kpi_grid.addWidget(self.kpi_tokens, 0, 2)
        main.addLayout(kpi_grid)

        # Core Skill Dimensions + Overall Development Trend
        skills_grid = QGridLayout()
        skills_grid.setSpacing(16)

        dims_card = CardFrame(padding=18)
        d_title = QLabel("Core Skill Dimensions")
        d_title.setProperty("role", "sectionTitle")
        dims_card.body_layout().addWidget(d_title)
        d_sub = QLabel(
            "Aggregated strictly from analyzed match reports. Dimensions show no score until "
            "at least one match has been reviewed."
        )
        d_sub.setProperty("role", "muted")
        d_sub.setWordWrap(True)
        dims_card.body_layout().addWidget(d_sub)

        self.dim_bars: dict[str, SkillProgressBar] = {
            "mechanical": SkillProgressBar("Mechanical Performance (Duel Mechanics)"),
            "crosshair": SkillProgressBar("Crosshair Placement"),
            "positioning": SkillProgressBar("Positioning"),
            "decision_awareness": SkillProgressBar("Decision-Making · Map Awareness"),
            "decision_economy": SkillProgressBar("Decision-Making · Economy Management"),
            "utility": SkillProgressBar("Utility Usage"),
        }
        for bar in self.dim_bars.values():
            dims_card.body_layout().addWidget(bar)
        dims_card.body_layout().addStretch(1)

        trend_card = CardFrame(padding=18)
        t_title = QLabel("Overall Development Trend")
        t_title.setProperty("role", "sectionTitle")
        trend_card.body_layout().addWidget(t_title)
        self.trend_chart = SparklineChartWidget()
        trend_card.body_layout().addWidget(self.trend_chart)
        trend_card.body_layout().addStretch(1)

        skills_grid.addWidget(dims_card, 0, 0)
        skills_grid.addWidget(trend_card, 0, 1)
        skills_grid.setColumnStretch(0, 1)
        skills_grid.setColumnStretch(1, 1)
        main.addLayout(skills_grid)

        # Map-Specific & Agent-Specific Performance Tables
        perf_grid = QGridLayout()
        perf_grid.setSpacing(16)

        map_card = CardFrame(padding=18)
        m_title = QLabel("Map-Specific Performance")
        m_title.setProperty("role", "sectionTitle")
        map_card.body_layout().addWidget(m_title)
        self.map_empty = EmptyStateWidget(
            "No Map Data Available",
            "Map-specific win rates and coaching scores appear only after matches are analyzed.",
        )
        self.map_table = QTableWidget(0, 4)
        self.map_table.setHorizontalHeaderLabels(["Map", "Matches", "W / L", "Avg Score"])
        self.map_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.map_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.map_table.verticalHeader().setVisible(False)
        self.map_table.setMinimumHeight(180)
        map_card.body_layout().addWidget(self.map_empty)
        map_card.body_layout().addWidget(self.map_table)

        agent_card = CardFrame(padding=18)
        a_title = QLabel("Agent-Specific Performance")
        a_title.setProperty("role", "sectionTitle")
        agent_card.body_layout().addWidget(a_title)
        self.agent_empty = EmptyStateWidget(
            "No Agent Data Available",
            "Agent-specific statistics appear only after matches are analyzed.",
        )
        self.agent_table = QTableWidget(0, 5)
        self.agent_table.setHorizontalHeaderLabels(
            ["Agent", "Role", "Matches", "W / L", "Avg Score"]
        )
        self.agent_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.agent_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.agent_table.verticalHeader().setVisible(False)
        self.agent_table.setMinimumHeight(180)
        agent_card.body_layout().addWidget(self.agent_empty)
        agent_card.body_layout().addWidget(self.agent_table)

        perf_grid.addWidget(map_card, 0, 0)
        perf_grid.addWidget(agent_card, 0, 1)
        perf_grid.setColumnStretch(0, 1)
        perf_grid.setColumnStretch(1, 1)
        main.addLayout(perf_grid)

        # Historical Strengths & Weaknesses
        hw_grid = QGridLayout()
        hw_grid.setSpacing(16)

        strengths_card = CardFrame(padding=18)
        s_title = QLabel("Historical Strengths")
        s_title.setProperty("role", "sectionTitle")
        strengths_card.body_layout().addWidget(s_title)
        self.strengths_layout = QVBoxLayout()
        self.strengths_layout.setSpacing(8)
        strengths_card.body_layout().addLayout(self.strengths_layout)
        strengths_card.body_layout().addStretch(1)

        weak_card = CardFrame(padding=18)
        w_title = QLabel("Historical Weaknesses")
        w_title.setProperty("role", "sectionTitle")
        weak_card.body_layout().addWidget(w_title)
        self.weaknesses_layout = QVBoxLayout()
        self.weaknesses_layout.setSpacing(8)
        weak_card.body_layout().addLayout(self.weaknesses_layout)
        weak_card.body_layout().addStretch(1)

        hw_grid.addWidget(strengths_card, 0, 0)
        hw_grid.addWidget(weak_card, 0, 1)
        hw_grid.setColumnStretch(0, 1)
        hw_grid.setColumnStretch(1, 1)
        main.addLayout(hw_grid)

        # Multi-Match Development, Scoped Weaknesses & Training History
        dev_grid = QGridLayout()
        dev_grid.setSpacing(16)

        dev_card = CardFrame(padding=18)
        dev_title = QLabel("Multi-Match Development & Confirmed Improvements")
        dev_title.setProperty("role", "sectionTitle")
        dev_card.body_layout().addWidget(dev_title)
        self.mech_tac_lbl = QLabel("No supporting match data yet.")
        self.mech_tac_lbl.setProperty("role", "subtitle")
        self.mech_tac_lbl.setWordWrap(True)
        dev_card.body_layout().addWidget(self.mech_tac_lbl)
        self.improvements_layout = QVBoxLayout()
        self.improvements_layout.setSpacing(6)
        dev_card.body_layout().addLayout(self.improvements_layout)
        dev_card.body_layout().addStretch(1)

        scoped_card = CardFrame(padding=18)
        sc_title = QLabel("Weaknesses by Map, Agent & Training History")
        sc_title.setProperty("role", "sectionTitle")
        scoped_card.body_layout().addWidget(sc_title)
        self.scoped_layout = QVBoxLayout()
        self.scoped_layout.setSpacing(6)
        scoped_card.body_layout().addLayout(self.scoped_layout)
        scoped_card.body_layout().addStretch(1)

        dev_grid.addWidget(dev_card, 0, 0)
        dev_grid.addWidget(scoped_card, 0, 1)
        dev_grid.setColumnStretch(0, 1)
        dev_grid.setColumnStretch(1, 1)
        main.addLayout(dev_grid)

        # Prompt 7 Analytics Charts Grid + Measurement Transparency Notice
        analytics_note = CardFrame(subtle=True, padding=12)
        an_lbl = QLabel(
            "<b>Measurement Transparency:</b> AI Visual Estimates (0–100 coaching scores & "
            "mechanical/tactical curves) are computed from video analysis; Counts (matches, "
            "mistake frequency, win/loss splits, and training completions) are objectively "
            "measured from stored records. Charts remain blank until supporting data exists."
        )
        an_lbl.setProperty("role", "muted")
        an_lbl.setWordWrap(True)
        analytics_note.body_layout().addWidget(an_lbl)
        main.addWidget(analytics_note)

        charts_grid = QGridLayout()
        charts_grid.setSpacing(16)

        mech_tac_card = CardFrame(padding=18)
        mt_t = QLabel("Historical Mechanical vs Tactical Development (AI Estimates)")
        mt_t.setProperty("role", "sectionTitle")
        mech_tac_card.body_layout().addWidget(mt_t)
        self.dual_trend_chart = DualTrendChartWidget()
        mech_tac_card.body_layout().addWidget(self.dual_trend_chart)

        weak_chart_card = CardFrame(padding=18)
        wc_t = QLabel("Repeated Mistakes & Weakness Frequency (Measured)")
        wc_t.setProperty("role", "sectionTitle")
        weak_chart_card.body_layout().addWidget(wc_t)
        self.weakness_freq_chart = HorizontalBarChartWidget(
            empty_message="No repeated weaknesses recorded across matches yet.",
            max_value=5.0,
            bar_color="#F59E0B",
        )
        weak_chart_card.body_layout().addWidget(self.weakness_freq_chart)

        map_chart_card = CardFrame(padding=18)
        mc_t = QLabel("Map-Specific Coaching Scores (AI Estimates)")
        mc_t.setProperty("role", "sectionTitle")
        map_chart_card.body_layout().addWidget(mc_t)
        self.map_perf_chart = HorizontalBarChartWidget(
            empty_message="Analyze matches on specific maps to populate map chart.",
            max_value=100.0,
            bar_color="#38BDF8",
        )
        map_chart_card.body_layout().addWidget(self.map_perf_chart)

        train_chart_card = CardFrame(padding=18)
        tc_t = QLabel("Agent Scores & Training Consistency (Measured + AI Est.)")
        tc_t.setProperty("role", "sectionTitle")
        train_chart_card.body_layout().addWidget(tc_t)
        self.training_agent_chart = HorizontalBarChartWidget(
            empty_message="Analyze agent matches or add training drills to populate consistency.",
            max_value=100.0,
            bar_color="#8B5CF6",
        )
        train_chart_card.body_layout().addWidget(self.training_agent_chart)

        charts_grid.addWidget(mech_tac_card, 0, 0)
        charts_grid.addWidget(weak_chart_card, 0, 1)
        charts_grid.addWidget(map_chart_card, 1, 0)
        charts_grid.addWidget(train_chart_card, 1, 1)
        charts_grid.setColumnStretch(0, 1)
        charts_grid.setColumnStretch(1, 1)
        main.addLayout(charts_grid)

        main.addStretch(1)

        self._controller.data_changed.connect(self.refresh)
        self.refresh()

    def _on_save_identity(self) -> None:
        roles: list[AgentRole] = [
            role for role, chk in self._role_checks.items() if chk.isChecked()
        ]
        agents = [a.strip() for a in self.agents_input.text().split(",") if a.strip()]
        self._controller.save_profile_identity(
            player_tag=self.tag_input.text(),
            primary_roles=roles,
            favorite_agents=agents,
        )

    def refresh(self) -> None:
        profile = self._controller.get_profile()
        agg = self._controller.compute_profile_aggregates()
        snapshots = self._controller.list_skill_snapshots()

        self.tag_input.setText(profile.player_tag)
        self.agents_input.setText(", ".join(profile.favorite_agents))
        for role, chk in self._role_checks.items():
            chk.setChecked(role in profile.primary_roles)

        self.kpi_matches.set_data(str(agg.total_matches))
        self.kpi_tokens.set_data(f"{agg.total_tokens_used:,}")
        if agg.average_coaching_score is not None:
            self.kpi_overall.set_data(
                f"{agg.average_coaching_score:.1f} / 100",
                "App-generated coaching metric · Not an official VALORANT rank",
                "APP METRIC",
                "purple",
            )
        else:
            self.kpi_overall.set_data(
                "No supporting data",
                "App-generated coaching metric · Not an official VALORANT rank",
                "APP METRIC",
                "purple",
            )

        # Skill dimension bars: strictly None when 0 reports exist
        if agg.average_skill_scores is not None:
            sc = agg.average_skill_scores
            self.dim_bars["mechanical"].set_score(sc.duel_mechanics)
            self.dim_bars["crosshair"].set_score(sc.crosshair_placement)
            self.dim_bars["positioning"].set_score(sc.positioning)
            self.dim_bars["decision_awareness"].set_score(sc.map_awareness)
            self.dim_bars["decision_economy"].set_score(sc.economy_management)
            self.dim_bars["utility"].set_score(sc.utility_usage)
        else:
            for bar in self.dim_bars.values():
                bar.set_score(None)

        # Trend chart
        points: list[tuple[str, float]] = []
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
            points.append((f"M{idx} · {snap.recorded_at.strftime('%b %d')}", mean_val))
        self.trend_chart.set_series(points)

        # Map table
        has_maps = bool(agg.map_performance)
        self.map_empty.setVisible(not has_maps)
        self.map_table.setVisible(has_maps)
        self.map_table.setRowCount(0)
        for idx, row in enumerate(agg.map_performance):
            self.map_table.insertRow(idx)
            self.map_table.setItem(idx, 0, QTableWidgetItem(row.map_name))
            self.map_table.setItem(idx, 1, QTableWidgetItem(str(row.matches)))
            self.map_table.setItem(idx, 2, QTableWidgetItem(f"{row.wins}W / {row.losses}L"))
            self.map_table.setItem(idx, 3, QTableWidgetItem(f"{row.avg_score:.1f}"))

        # Agent table
        has_agents = bool(agg.agent_performance)
        self.agent_empty.setVisible(not has_agents)
        self.agent_table.setVisible(has_agents)
        self.agent_table.setRowCount(0)
        for idx, row in enumerate(agg.agent_performance):
            self.agent_table.insertRow(idx)
            self.agent_table.setItem(idx, 0, QTableWidgetItem(row.agent_name))
            self.agent_table.setItem(idx, 1, QTableWidgetItem(row.agent_role))
            self.agent_table.setItem(idx, 2, QTableWidgetItem(str(row.matches)))
            self.agent_table.setItem(idx, 3, QTableWidgetItem(f"{row.wins}W / {row.losses}L"))
            self.agent_table.setItem(idx, 4, QTableWidgetItem(f"{row.avg_score:.1f}"))

        # Strengths
        self._clear_layout(self.strengths_layout)
        if agg.strengths:
            for dim_name, val in agg.strengths:
                box = QFrame()
                box.setProperty("cardSubtle", "true")
                bl = QHBoxLayout(box)
                bl.setContentsMargins(12, 9, 12, 9)
                lbl = QLabel(dim_name)
                lbl.setStyleSheet("font-weight: 600;")
                bl.addWidget(lbl, 1)
                bl.addWidget(StatusBadge(f"{val:.1f} / 100", "success"))
                self.strengths_layout.addWidget(box)
        else:
            self.strengths_layout.addWidget(
                EmptyStateWidget(
                    "No Strength Data Yet",
                    "Complete at least one post-match analysis to identify your highest-scoring "
                    "dimensions.",
                )
            )

        # Historical Weaknesses
        self._clear_layout(self.weaknesses_layout)
        if profile.recurring_weaknesses:
            for w in profile.recurring_weaknesses:
                box = QFrame()
                box.setProperty("cardSubtle", "true")
                bl = QVBoxLayout(box)
                bl.setContentsMargins(12, 9, 12, 9)
                bl.setSpacing(3)
                top = QHBoxLayout()
                lbl = QLabel(w.title)
                lbl.setStyleSheet("font-weight: 600;")
                top.addWidget(lbl, 1)
                top.addWidget(StatusBadge(f"{w.occurrences}x · {w.category}", "warning"))
                bl.addLayout(top)
                presc = QLabel(w.latest_prescription)
                presc.setProperty("role", "muted")
                presc.setWordWrap(True)
                bl.addWidget(presc)
                self.weaknesses_layout.addWidget(box)
        elif agg.weakest_dimensions:
            for dim_name, val in agg.weakest_dimensions:
                box = QFrame()
                box.setProperty("cardSubtle", "true")
                bl = QHBoxLayout(box)
                bl.setContentsMargins(12, 9, 12, 9)
                lbl = QLabel(dim_name)
                lbl.setStyleSheet("font-weight: 600;")
                bl.addWidget(lbl, 1)
                bl.addWidget(StatusBadge(f"{val:.1f} / 100", "warning"))
                self.weaknesses_layout.addWidget(box)
        else:
            self.weaknesses_layout.addWidget(
                EmptyStateWidget(
                    "No Weakness Data Yet",
                    "Recurring habits and low-scoring areas will populate automatically from "
                    "post-match reports.",
                )
            )

        # Multi-match development & training history
        dev = self._controller.get_development_report()
        if dev.mechanical_score is not None and dev.tactical_score is not None:
            self.mech_tac_lbl.setText(
                f"Mechanical Avg: {dev.mechanical_score:.1f}/100 ({dev.mechanical_note})\n"
                f"Tactical Avg: {dev.tactical_score:.1f}/100 ({dev.tactical_note})"
            )
        else:
            self.mech_tac_lbl.setText("No supporting match data yet.")

        self._clear_layout(self.improvements_layout)
        for msg in dev.confirmed_improvements:
            lbl = QLabel(f"• {msg}")
            lbl.setProperty("role", "muted")
            lbl.setWordWrap(True)
            self.improvements_layout.addWidget(lbl)

        self._clear_layout(self.scoped_layout)
        train_lbl = QLabel(
            f"<b>Training History:</b> {dev.training_completed} routine(s) completed · "
            f"{dev.training_pending} active in plan"
        )
        train_lbl.setProperty("role", "subtitle")
        self.scoped_layout.addWidget(train_lbl)

        if dev.weaknesses_by_map:
            top_maps = ", ".join(
                f"{r.scope_name}: {r.title} ({r.occurrences}x)"
                for r in dev.weaknesses_by_map[:3]
            )
            ml = QLabel(f"<b>By Map:</b> {top_maps}")
            ml.setProperty("role", "muted")
            ml.setWordWrap(True)
            self.scoped_layout.addWidget(ml)

        if dev.weaknesses_by_agent:
            top_agents = ", ".join(
                f"{r.scope_name}: {r.title} ({r.occurrences}x)"
                for r in dev.weaknesses_by_agent[:3]
            )
            al = QLabel(f"<b>By Agent:</b> {top_agents}")
            al.setProperty("role", "muted")
            al.setWordWrap(True)
            self.scoped_layout.addWidget(al)

        if dev.recent_completed_drills:
            done_txt = ", ".join(d.title for d in dev.recent_completed_drills[:3])
            dl = QLabel(f"<b>Recently Completed Drills:</b> {done_txt}")
            dl.setProperty("role", "muted")
            dl.setWordWrap(True)
            self.scoped_layout.addWidget(dl)

        # Populate Analytics Charts cleanly with strict data gating
        self.dual_trend_chart.set_series(dev.series_mechanical_tactical)

        if profile.recurring_weaknesses:
            top_w = profile.recurring_weaknesses[:5]
            max_occ = float(max(w.occurrences for w in top_w))
            self.weakness_freq_chart.set_bars(
                [(w.title, float(w.occurrences), f"{w.occurrences}x") for w in top_w],
                max_value=max(3.0, max_occ),
            )
        else:
            self.weakness_freq_chart.set_bars([])

        if agg.map_performance:
            self.map_perf_chart.set_bars(
                [
                    (r.map_name, r.avg_score, f"{r.avg_score:.0f}/100")
                    for r in agg.map_performance[:5]
                ]
            )
        else:
            self.map_perf_chart.set_bars([])

        train_agent_bars: list[tuple[str, float, str]] = []
        total_drills = dev.training_completed + dev.training_pending
        if total_drills > 0:
            pct = (dev.training_completed / total_drills) * 100.0
            train_agent_bars.append(
                (
                    "Training Consistency",
                    pct,
                    f"{dev.training_completed}/{total_drills} done",
                )
            )
        for row in agg.agent_performance[:4]:
            train_agent_bars.append(
                (f"Agent: {row.agent_name}", row.avg_score, f"{row.avg_score:.0f}/100")
            )
        self.training_agent_chart.set_bars(train_agent_bars)

    def _on_delete_all_history(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        ans = QMessageBox.question(
            self,
            "Delete Stored Player History",
            "Delete all stored match reports, player skill history, training plans, Q&A logs, "
            "and generated voice audio? (Your raw local MP4 recordings will remain intact.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._controller.delete_all_player_history(delete_recordings=False)

    @staticmethod
    def _clear_layout(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
