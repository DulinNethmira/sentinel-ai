"""Competitive Profile & Riot Account Integration page."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from sentinel_ai.coaching import format_rank_display
from sentinel_ai.persistence import AgentRole, CompetitiveRankTier, RiotRegionCode
from sentinel_ai.profile import CareerQueueFilter
from sentinel_ai.riot import CONNECTION_STATE_LABELS, REGION_LABELS, RIOT_POLICY_NOTICE
from sentinel_ai.ui.state import AppController
from sentinel_ai.ui.widgets import CardFrame, EmptyStateWidget, StatCard, StatusBadge

_RANK_TIERS: tuple[CompetitiveRankTier, ...] = (
    "Unranked",
    "Iron",
    "Bronze",
    "Silver",
    "Gold",
    "Platinum",
    "Diamond",
    "Ascendant",
    "Immortal",
    "Radiant",
)
_ROLES: tuple[AgentRole, ...] = ("Duelist", "Initiator", "Controller", "Sentinel")
_QUEUES: tuple[tuple[CareerQueueFilter, str], ...] = (
    ("competitive", "Competitive (Riot VAL-MATCH-V1)"),
    ("unrated", "Unrated (Riot VAL-MATCH-V1)"),
    ("swiftplay", "Swiftplay (Riot VAL-MATCH-V1)"),
    ("deathmatch", "Deathmatch (Riot VAL-MATCH-V1)"),
    ("ai_visual_matches", "Local AI Visual Matches (Not Official Riot)"),
)


class CompetitiveProfilePage(QWidget):
    """Unified Competitive Profile, Riot Sign On status, career stats, and calibration."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        root = QVBoxLayout(content)
        root.setContentsMargins(24, 18, 24, 24)
        root.setSpacing(16)

        # ------------------------------------------------------------------
        # 1. Account Connection (Official RSO & Approval State)
        # ------------------------------------------------------------------
        acct_card = CardFrame(padding=18)
        acct_head = QHBoxLayout()
        acct_title = QLabel("Riot Account Connection")
        acct_title.setProperty("role", "sectionTitle")
        acct_head.addWidget(acct_title, 1)
        self.connection_badge = StatusBadge("Not Connected", "neutral")
        acct_head.addWidget(self.connection_badge)
        acct_card.body_layout().addLayout(acct_head)

        policy_box = CardFrame(subtle=True, padding=12)
        self.policy_lbl = QLabel(RIOT_POLICY_NOTICE)
        self.policy_lbl.setProperty("role", "muted")
        self.policy_lbl.setWordWrap(True)
        policy_box.body_layout().addWidget(self.policy_lbl)
        acct_card.body_layout().addWidget(policy_box)

        acct_meta_grid = QGridLayout()
        acct_meta_grid.setSpacing(10)
        self.acct_id_lbl = QLabel("Authorized Riot ID: Not linked")
        self.acct_puuid_lbl = QLabel("PUUID: Not authorized")
        self.acct_region_lbl = QLabel("Region Routing: AP (asia)")
        self.acct_sync_lbl = QLabel("Last Sync: Never")
        for idx, lbl in enumerate(
            (self.acct_id_lbl, self.acct_puuid_lbl, self.acct_region_lbl, self.acct_sync_lbl)
        ):
            lbl.setProperty("role", "subtitle")
            lbl.setWordWrap(True)
            acct_meta_grid.addWidget(lbl, idx // 2, idx % 2)
        acct_card.body_layout().addLayout(acct_meta_grid)

        acct_btn_row = QHBoxLayout()
        acct_btn_row.setSpacing(10)
        self.connect_riot_btn = QPushButton("Connect Riot Account (RSO Browser)")
        self.connect_riot_btn.setProperty("variant", "primary")
        self.connect_riot_btn.clicked.connect(self._on_connect_riot)
        self.refresh_riot_btn = QPushButton("Refresh Account Data")
        self.refresh_riot_btn.clicked.connect(self._controller.sync_riot_account_async)
        self.disconnect_riot_btn = QPushButton("Disconnect && Purge Riot Data")
        self.disconnect_riot_btn.setProperty("variant", "danger")
        self.disconnect_riot_btn.clicked.connect(self._on_disconnect_riot)
        acct_btn_row.addWidget(self.connect_riot_btn)
        acct_btn_row.addWidget(self.refresh_riot_btn)
        acct_btn_row.addWidget(self.disconnect_riot_btn)
        acct_btn_row.addStretch(1)
        acct_card.body_layout().addLayout(acct_btn_row)

        backend_form = QHBoxLayout()
        backend_form.setSpacing(8)
        self.backend_url_input = QLineEdit()
        self.backend_url_input.setPlaceholderText(
            "Authorized SENTINEL Riot Auth Backend URL (optional; leave blank while unapproved)"
        )
        self.auto_sync_chk = QCheckBox("Sync after recording stops")
        self.save_backend_btn = QPushButton("Save Integration Config")
        self.save_backend_btn.clicked.connect(self._on_save_backend_config)
        backend_form.addWidget(self.backend_url_input, 1)
        backend_form.addWidget(self.auto_sync_chk)
        backend_form.addWidget(self.save_backend_btn)
        acct_card.body_layout().addLayout(backend_form)
        root.addWidget(acct_card)

        # ------------------------------------------------------------------
        # 2. Rank Overview & Manual Competitive Profile Editor
        # ------------------------------------------------------------------
        rank_grid = QGridLayout()
        rank_grid.setSpacing(14)

        overview_card = CardFrame(padding=18)
        ov_head = QHBoxLayout()
        ov_title = QLabel("Rank Overview & Verification")
        ov_title.setProperty("role", "sectionTitle")
        ov_head.addWidget(ov_title, 1)
        self.rank_verify_badge = StatusBadge("User-Provided · Unverified", "warning")
        ov_head.addWidget(self.rank_verify_badge)
        overview_card.body_layout().addLayout(ov_head)

        kpi_row = QGridLayout()
        kpi_row.setSpacing(10)
        self.kpi_curr_rank = StatCard("Current Rank", "Unranked", "Not yet configured")
        self.kpi_peak_rank = StatCard("Peak Rank", "—", "Historical peak")
        self.kpi_rr = StatCard("Ranked Rating (RR)", "Unavailable", "Never estimated")
        self.kpi_act = StatCard("Act & Updated", "—", "Source transparency")
        kpi_row.addWidget(self.kpi_curr_rank, 0, 0)
        kpi_row.addWidget(self.kpi_peak_rank, 0, 1)
        kpi_row.addWidget(self.kpi_rr, 1, 0)
        kpi_row.addWidget(self.kpi_act, 1, 1)
        overview_card.body_layout().addLayout(kpi_row)

        self.rank_staleness_lbl = QLabel("")
        self.rank_staleness_lbl.setProperty("role", "muted")
        self.rank_staleness_lbl.setWordWrap(True)
        overview_card.body_layout().addWidget(self.rank_staleness_lbl)
        overview_card.body_layout().addStretch(1)
        rank_grid.addWidget(overview_card, 0, 0)

        editor_card = CardFrame(padding=18)
        ed_title = QLabel("Manual Rank & Player Context Editor (User-Provided)")
        ed_title.setProperty("role", "sectionTitle")
        editor_card.body_layout().addWidget(ed_title)

        form = QFormLayout()
        form.setSpacing(8)
        self.region_combo = QComboBox()
        for code, label in REGION_LABELS.items():
            self.region_combo.addItem(label, code)
        self.rank_combo = QComboBox()
        for r in _RANK_TIERS:
            self.rank_combo.addItem(r, r)
        self.div_combo = QComboBox()
        self.div_combo.addItem("None / N/A", None)
        for d in (1, 2, 3):
            self.div_combo.addItem(str(d), d)

        self.rr_input = QLineEdit()
        self.rr_input.setPlaceholderText("Optional RR (0-2000; leave blank if unknown)")
        self.peak_combo = QComboBox()
        self.peak_combo.addItem("Not specified", None)
        for r in _RANK_TIERS:
            if r != "Unranked":
                self.peak_combo.addItem(r, r)
        self.act_input = QLineEdit()
        self.act_input.setPlaceholderText("e.g., Episode 9 Act 3 (optional)")

        self.role_checks: dict[AgentRole, QCheckBox] = {}
        role_row = QHBoxLayout()
        for role in _ROLES:
            chk = QCheckBox(role)
            self.role_checks[role] = chk
            role_row.addWidget(chk)
        role_row.addStretch(1)

        self.agents_input = QLineEdit()
        self.agents_input.setPlaceholderText("Preferred agents comma-separated (e.g., Jett, Omen)")
        self.exp_input = QLineEdit()
        self.exp_input.setPlaceholderText("Experience level (e.g., 400h FPS, weekend comp)")
        self.goals_input = QLineEdit()
        self.goals_input.setPlaceholderText(
            "Personal goal (e.g., Reduce mid-round dry peeks and reach Platinum)"
        )

        rank_row_w = QHBoxLayout()
        rank_row_w.addWidget(self.rank_combo, 2)
        rank_row_w.addWidget(self.div_combo, 1)

        form.addRow("Region", self.region_combo)
        form.addRow("Current Rank & Div", rank_row_w)
        form.addRow("Optional RR", self.rr_input)
        form.addRow("Peak Rank", self.peak_combo)
        form.addRow("Current Act", self.act_input)
        form.addRow("Preferred Roles", role_row)
        form.addRow("Primary Agents", self.agents_input)
        form.addRow("Experience Level", self.exp_input)
        form.addRow("Coaching Goal", self.goals_input)
        for fld in (
            self.region_combo,
            self.rank_combo,
            self.div_combo,
            self.rr_input,
            self.peak_combo,
            self.act_input,
            self.agents_input,
            self.exp_input,
            self.goals_input,
        ):
            fld.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        editor_card.body_layout().addLayout(form)

        self.save_profile_btn = QPushButton("Save Manual Competitive Profile")
        self.save_profile_btn.setProperty("variant", "primary")
        self.save_profile_btn.clicked.connect(self._on_save_manual_profile)
        editor_card.body_layout().addWidget(
            self.save_profile_btn, alignment=Qt.AlignmentFlag.AlignRight
        )
        rank_grid.addWidget(editor_card, 0, 1)
        rank_grid.setColumnStretch(0, 5)
        rank_grid.setColumnStretch(1, 6)
        root.addLayout(rank_grid)

        # ------------------------------------------------------------------
        # 3. Career Overview (Queue-Separated & Source-Labelled)
        # ------------------------------------------------------------------
        career_card = CardFrame(padding=18)
        car_head = QHBoxLayout()
        car_title = QLabel("Career Performance Overview")
        car_title.setProperty("role", "sectionTitle")
        car_head.addWidget(car_title, 1)
        self.queue_combo = QComboBox()
        for q_val, q_label in _QUEUES:
            self.queue_combo.addItem(q_label, q_val)
        self.queue_combo.currentIndexChanged.connect(lambda _idx: self._render_career())
        car_head.addWidget(self.queue_combo)
        career_card.body_layout().addLayout(car_head)

        self.career_coverage_lbl = QLabel("")
        self.career_coverage_lbl.setProperty("role", "muted")
        self.career_coverage_lbl.setWordWrap(True)
        career_card.body_layout().addWidget(self.career_coverage_lbl)

        car_kpis = QGridLayout()
        car_kpis.setSpacing(10)
        self.car_matches = StatCard("Matches in Window", "0", "Separated by queue")
        self.car_wl = StatCard("Win / Loss & Rate", "—", "Decided matches only")
        self.car_kd = StatCard("K/D Ratio", "—", "Kills / max(1, Deaths)")
        self.car_combat = StatCard("ACS · HS% · ADR", "—", "Shown only when supported")
        car_kpis.addWidget(self.car_matches, 0, 0)
        car_kpis.addWidget(self.car_wl, 0, 1)
        car_kpis.addWidget(self.car_kd, 0, 2)
        car_kpis.addWidget(self.car_combat, 0, 3)
        career_card.body_layout().addLayout(car_kpis)

        self.career_detail_layout = QGridLayout()
        self.career_detail_layout.setSpacing(12)
        career_card.body_layout().addLayout(self.career_detail_layout)

        self.career_formula_lbl = QLabel("")
        self.career_formula_lbl.setProperty("role", "muted")
        self.career_formula_lbl.setWordWrap(True)
        career_card.body_layout().addWidget(self.career_formula_lbl)
        root.addWidget(career_card)

        # ------------------------------------------------------------------
        # 4. Coaching Calibration
        # ------------------------------------------------------------------
        cal_card = CardFrame(padding=18)
        cal_head = QHBoxLayout()
        cal_title = QLabel("Rank-Adaptive Coaching Calibration")
        cal_title.setProperty("role", "sectionTitle")
        cal_head.addWidget(cal_title, 1)
        self.cal_bracket_badge = StatusBadge("Iron & Bronze", "purple")
        cal_head.addWidget(self.cal_bracket_badge)
        cal_card.body_layout().addLayout(cal_head)

        self.cal_body_lbl = QLabel("")
        self.cal_body_lbl.setProperty("role", "subtitle")
        self.cal_body_lbl.setWordWrap(True)
        cal_card.body_layout().addWidget(self.cal_body_lbl)

        self.cal_grid = QGridLayout()
        self.cal_grid.setSpacing(12)
        cal_card.body_layout().addLayout(self.cal_grid)
        root.addWidget(cal_card)

        root.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        self._controller.data_changed.connect(self.refresh)
        self._controller.settings_changed.connect(lambda _s: self.refresh())
        self.refresh()

    def refresh(self) -> None:
        comp = self._controller.get_competitive_profile()
        settings = self._controller.get_settings()
        ctx = self._controller.get_competitive_context()

        # Account Connection section
        state_label = CONNECTION_STATE_LABELS.get(comp.connection_state, comp.connection_state)
        variant = (
            "success"
            if comp.connection_state == "connected"
            else (
                "warning"
                if comp.connection_state in ("connecting", "auth_expired")
                else "neutral"
            )
        )
        self.connection_badge.setText(state_label)
        self.connection_badge.set_tone(variant)
        self.acct_id_lbl.setText(
            f"Authorized Riot ID: {comp.riot_id}"
            if comp.riot_id
            else "Authorized Riot ID: Not linked (approval required)"
        )
        masked_puuid = (
            f"{comp.puuid[:10]}...{comp.puuid[-6:]}"
            if comp.puuid and len(comp.puuid) > 18
            else (comp.puuid or "Not authorized")
        )
        self.acct_puuid_lbl.setText(f"PUUID: {masked_puuid}")
        self.acct_region_lbl.setText(
            f"Region Routing: {REGION_LABELS.get(comp.region, comp.region.upper())}"
        )
        self.acct_sync_lbl.setText(
            f"Last Sync: {comp.last_synced_at.strftime('%Y-%m-%d %H:%M UTC')}"
            if comp.last_synced_at
            else "Last Sync: Never synchronized"
        )
        self.backend_url_input.setText(settings.riot_auth_backend_url or "")
        self.auto_sync_chk.setChecked(settings.sync_riot_after_recording)
        self.refresh_riot_btn.setEnabled(comp.connection_state == "connected")
        self.disconnect_riot_btn.setEnabled(
            bool(comp.riot_id or comp.puuid or comp.connection_state == "connected")
        )

        # Rank Overview
        rank_text = format_rank_display(comp.current_rank, comp.rank_division, None)
        src_text = (
            "Official Riot API (Verified)"
            if comp.rank_source == "official_riot" and comp.rank_verification_status == "verified"
            else "User-Provided (Unverified)"
        )
        self.rank_verify_badge.setText(src_text)
        self.rank_verify_badge.set_tone(
            "success" if comp.rank_verification_status == "verified" else "warning"
        )
        self.kpi_curr_rank.set_data(rank_text, f"Bracket: {ctx.rank_group_profile.display_name}")
        self.kpi_peak_rank.set_data(
            comp.peak_rank or "Not set",
            f"Queue focus: {comp.preferred_queue.title()}",
        )
        self.kpi_rr.set_data(
            f"{comp.rr} RR" if comp.rr is not None else "Unavailable",
            comp.rr_provenance.note or "Never estimated",
        )
        self.kpi_act.set_data(
            comp.current_act or "Current Act unset",
            f"Updated {comp.rank_updated_at.strftime('%Y-%m-%d')}",
        )
        self.rank_staleness_lbl.setText(
            f"Context Note: {ctx.rank_staleness_warning or ctx.sample_reliability_note}"
        )

        # Populate Editor widgets safely without triggering spurious writes
        self._set_combo_data(self.region_combo, comp.region)
        self._set_combo_data(self.rank_combo, comp.current_rank)
        self._set_combo_data(self.div_combo, comp.rank_division)
        self.rr_input.setText("" if comp.rr is None else str(comp.rr))
        self._set_combo_data(self.peak_combo, comp.peak_rank)
        self.act_input.setText(comp.current_act)
        for role, chk in self.role_checks.items():
            chk.setChecked(role in comp.preferred_roles)
        self.agents_input.setText(", ".join(comp.primary_agents))
        self.exp_input.setText(comp.experience_level)
        self.goals_input.setText(comp.improvement_goals)

        self._render_career()
        self._render_calibration(ctx)

    def _render_career(self) -> None:
        self._clear_layout(self.career_detail_layout)
        queue_val: CareerQueueFilter = self.queue_combo.currentData() or "competitive"
        summary = self._controller.get_career_statistics(queue_val)

        self.career_coverage_lbl.setText(
            f"Source: {summary.source_label} · {summary.coverage_notice}"
        )
        self.car_matches.set_data(
            str(summary.sample_count),
            f"{summary.queue_filter.replace('_', ' ').title()}",
        )
        if summary.win_rate is not None:
            self.car_wl.set_data(
                f"{summary.wins}W - {summary.losses}L ({summary.win_rate:.1f}%)",
                f"Across {summary.decided_matches} decided match(es)",
            )
        else:
            self.car_wl.set_data("No data yet", "Need decided matches")

        self.car_kd.set_data(
            f"{summary.kd_ratio:.2f}" if summary.kd_ratio is not None else "Unavailable",
            (
                f"{summary.kills}K / {summary.deaths}D / {summary.assists}A"
                if summary.kills is not None
                else "Requires official match stats"
            ),
        )
        acs_txt = f"ACS {summary.acs:.0f}" if summary.acs is not None else "ACS n/a"
        hs_txt = f"HS {summary.hs_percent:.1f}%" if summary.hs_percent is not None else "HS n/a"
        adr_txt = f"ADR {summary.adr:.0f}" if summary.adr is not None else "ADR n/a"
        self.car_combat.set_data(
            f"{acs_txt} · {hs_txt}",
            f"{adr_txt} · {summary.recent_trend_note}",
        )

        # Agent & Map panels
        agents_card = CardFrame(subtle=True, padding=12)
        ag_h = QLabel("Most Played Agents (Selected Queue)")
        ag_h.setStyleSheet("font-weight: 700; color: #C4B5FD;")
        agents_card.body_layout().addWidget(ag_h)
        if summary.most_played_agents:
            for row in summary.most_played_agents[:5]:
                wr = f"{row.win_rate:.0f}% WR" if row.win_rate is not None else "WR n/a"
                kd = f" · {row.kd_ratio:.2f} K/D" if row.deaths or row.kills else ""
                lbl = QLabel(f"• <b>{row.agent_name}</b>: {row.matches} match(es) ({wr}{kd})")
                lbl.setProperty("role", "subtitle")
                agents_card.body_layout().addWidget(lbl)
        else:
            agents_card.body_layout().addWidget(
                EmptyStateWidget(
                    "No Agent Data",
                    "Sync official matches or analyze recordings to populate agent history.",
                )
            )
        self.career_detail_layout.addWidget(agents_card, 0, 0)

        maps_card = CardFrame(subtle=True, padding=12)
        mp_h = QLabel("Map Performance (Selected Queue)")
        mp_h.setStyleSheet("font-weight: 700; color: #7DD3FC;")
        maps_card.body_layout().addWidget(mp_h)
        if summary.map_performance:
            for row in summary.map_performance[:5]:
                wr = f"{row.win_rate:.0f}% WR" if row.win_rate is not None else "WR n/a"
                kd = f" · {row.kd_ratio:.2f} K/D" if row.kd_ratio > 0 else ""
                lbl = QLabel(f"• <b>{row.map_name}</b>: {row.matches} match(es) ({wr}{kd})")
                lbl.setProperty("role", "subtitle")
                maps_card.body_layout().addWidget(lbl)
        else:
            maps_card.body_layout().addWidget(
                EmptyStateWidget(
                    "No Map Data",
                    "Map splits appear once matches exist in the selected queue.",
                )
            )
        self.career_detail_layout.addWidget(maps_card, 0, 1)

        self.career_formula_lbl.setText(
            f"Trend: {summary.recent_trend_note} | "
            f"Formulas: {summary.formula_notes.get('Win Rate', '')} "
            f"{summary.formula_notes.get('MMR/ELO Policy', '')}"
        )

    def _render_calibration(self, ctx: object) -> None:
        self._clear_layout(self.cal_grid)
        gp = ctx.rank_group_profile  # type: ignore[attr-defined]
        self.cal_bracket_badge.setText(gp.display_name)
        self.cal_bracket_badge.set_tone("purple")
        self.cal_body_lbl.setText(
            f"Coaching Style ({ctx.rank_display}, source={ctx.rank_source}): "  # type: ignore[attr-defined]
            f"{gp.explanation_style} Actual footage findings always override rank defaults."
        )

        prio_card = CardFrame(subtle=True, padding=12)
        ph = QLabel("Rank-Group Training Priorities")
        ph.setStyleSheet("font-weight: 700; color: #C4B5FD;")
        prio_card.body_layout().addWidget(ph)
        for p in ctx.current_training_priorities[:6]:  # type: ignore[attr-defined]
            lbl = QLabel(f"• {p}")
            lbl.setProperty("role", "subtitle")
            lbl.setWordWrap(True)
            prio_card.body_layout().addWidget(lbl)
        self.cal_grid.addWidget(prio_card, 0, 0)

        ev_card = CardFrame(subtle=True, padding=12)
        eh = QLabel("Evidence-Backed Weaknesses, Strengths & Objectives")
        eh.setStyleSheet("font-weight: 700; color: #7DD3FC;")
        ev_card.body_layout().addWidget(eh)
        weak_all = (
            ctx.persistent_mechanical_weaknesses + ctx.persistent_tactical_weaknesses  # type: ignore[attr-defined]
        )
        w_txt = ", ".join(weak_all[:4]) if weak_all else "No repeated multi-match weaknesses yet"
        s_txt = (
            ", ".join(ctx.consistent_strengths[:4])  # type: ignore[attr-defined]
            if ctx.consistent_strengths  # type: ignore[attr-defined]
            else "Gathering multi-match evidence (2+ matches)"
        )
        obj_txt = (
            ", ".join(ctx.recent_coaching_objectives[:3])  # type: ignore[attr-defined]
            if ctx.recent_coaching_objectives  # type: ignore[attr-defined]
            else gp.practice_expectation
        )
        for line in (
            f"<b>Persistent Weaknesses:</b> {w_txt}",
            f"<b>Strongest Areas:</b> {s_txt}",
            f"<b>Recommended Next Objectives:</b> {obj_txt}",
            f"<b>Guardrail:</b> {ctx.policy_guardrail}",  # type: ignore[attr-defined]
        ):
            lbl = QLabel(line)
            lbl.setProperty("role", "subtitle")
            lbl.setWordWrap(True)
            ev_card.body_layout().addWidget(lbl)
        self.cal_grid.addWidget(ev_card, 0, 1)

    def _on_connect_riot(self) -> None:
        self._controller.start_riot_oauth_connect()

    def _on_disconnect_riot(self) -> None:
        ans = QMessageBox.question(
            self,
            "Disconnect Riot Account",
            "Disconnect your Riot account and purge imported Riot match records, tokens, "
            "and synced rank history?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._controller.disconnect_riot_account(purge_imported_data=True)

    def _on_save_backend_config(self) -> None:
        self._controller.update_riot_integration_settings(
            backend_url=self.backend_url_input.text().strip() or None,
            sync_after_recording=self.auto_sync_chk.isChecked(),
        )

    def _on_save_manual_profile(self) -> None:
        rr_text = self.rr_input.text().strip()
        rr_val: int | None = None
        if rr_text:
            try:
                rr_val = max(0, min(2000, int(rr_text)))
            except ValueError:
                QMessageBox.warning(self, "Invalid RR", "RR must be an integer between 0 and 2000.")
                return
        region: RiotRegionCode = self.region_combo.currentData() or "ap"
        rank_tier: CompetitiveRankTier = self.rank_combo.currentData() or "Unranked"
        division: int | None = self.div_combo.currentData()
        peak_rank: CompetitiveRankTier | None = self.peak_combo.currentData()
        roles = [r for r, chk in self.role_checks.items() if chk.isChecked()]
        agents = [a.strip() for a in self.agents_input.text().split(",") if a.strip()]
        self._controller.save_manual_competitive_profile(
            region=region,
            current_rank=rank_tier,
            rank_division=division if rank_tier not in ("Unranked", "Radiant") else None,
            rr=rr_val,
            peak_rank=peak_rank,
            current_act=self.act_input.text().strip(),
            preferred_roles=roles,
            primary_agents=agents,
            experience_level=self.exp_input.text().strip(),
            improvement_goals=self.goals_input.text().strip(),
        )

    @staticmethod
    def _set_combo_data(combo: QComboBox, target: object) -> None:
        for idx in range(combo.count()):
            if combo.itemData(idx) == target:
                combo.setCurrentIndex(idx)
                return

    @staticmethod
    def _clear_layout(layout: QGridLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
