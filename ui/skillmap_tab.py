"""
ui/skillmap_tab.py
------------------
The SkillMap tab that plugs into the existing AppUI notebook.

Layout (inside a ttk.Frame given to it as `parent`):
┌─────────────────────────────────────────────────────────────────────┐
│  HEADER BAR   [jobs indexed]  [roles]  [skills]  [top skill]        │
├──────────────────────┬──────────────────────────────────────────────┤
│  LEFT PANEL          │  RIGHT PANEL (tabbed)                        │
│  ─────────────       │  ┌──────────────┬──────────────────────────┐ │
│  Portal preset       │  │ Skill Demand │  Co-Occurrence Map        │ │
│  Seed URL entry      │  └──────────────┴──────────────────────────┘ │
│  [Start Crawl]       │                                              │
│  ──────────────      │  [bar chart or force-graph canvas]           │
│  Role entry / pills  │                                              │
│  [Analyze]           │                                              │
│  ──────────────      │                                              │
│  Status / log        │                                              │
└──────────────────────┴──────────────────────────────────────────────┘

All UI updates happen on the main thread via a polled queue.
Crawl is triggered via the existing CrawlerManager (passed in).
SkillRanker is queried directly (read-only, so no locking concern).
"""

import math
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Callable

from search.skill_ranker import SkillRanker
from indexer.skill_index import SkillIndex
from utils.config import (
    SKILLMAP_TIER_COLORS,
    SKILLMAP_BAR_MAX_WIDTH, SKILLMAP_BAR_HEIGHT, SKILLMAP_BAR_GAP,
    SKILLMAP_CHART_PADDING_X, SKILLMAP_CHART_PADDING_Y,
    SKILLMAP_COOC_NODE_RADIUS, SKILLMAP_COOC_MIN_COUNT,
    SKILLMAP_COOC_TOP_SKILLS, SKILLMAP_COOC_MAX_PAIRS,
    SKILLMAP_SEED_URLS, SKILLMAP_ROLE_PRESETS, SKILLMAP_CRAWL_PRESETS,
)


# ── Colour palette (keep in sync with overall app feel) ───────────────────
_BG           = "#0f172a"   # dark navy — main background
_PANEL_BG     = "#1e293b"   # slightly lighter panel
_CARD_BG      = "#273548"   # card / canvas background
_ACCENT       = "#6366f1"   # indigo accent
_ACCENT2      = "#22d3ee"   # cyan
_TEXT         = "#e2e8f0"
_TEXT_DIM     = "#94a3b8"
_BORDER       = "#334155"
_GREEN        = "#22c55e"
_AMBER        = "#f59e0b"
_SLATE        = "#94a3b8"
_RED          = "#ef4444"

_FONT_TITLE   = ("Segoe UI", 11, "bold")
_FONT_BODY    = ("Segoe UI", 9)
_FONT_SMALL   = ("Segoe UI", 8)
_FONT_MONO    = ("Consolas", 9)
_FONT_STAT    = ("Segoe UI", 18, "bold")
_FONT_STAT_LB = ("Segoe UI", 8)


class SkillMapTab:
    """
    Self-contained SkillMap tab.  Attach to a ttk.Notebook with:

        tab = SkillMapTab(notebook, skill_index, start_crawl_fn)
        notebook.add(tab.frame, text="SkillMap")
    """

    def __init__(
        self,
        parent: ttk.Notebook,
        skill_index: SkillIndex,
    ):
        self._skill_index   = skill_index
        self._ranker        = SkillRanker(skill_index)
        
        self._current_role  = tk.StringVar(value="")
        self._crawling      = False

        # Build the outer frame (this is what gets added to the notebook)
        self.frame = ttk.Frame(parent)
        self.frame.configure(style="Dark.TFrame")
        self.frame.columnconfigure(1, weight=1)
        self.frame.rowconfigure(1, weight=1)

        self._build_header()
        self._build_left_panel()
        self._build_right_panel()

        # Refresh header stats once at startup
        self._refresh_header()
        self._refresh_roles_list()

    # ═══════════════════════════════════════════════════════════════
    # BUILD — Header
    # ═══════════════════════════════════════════════════════════════

    def _build_header(self) -> None:
        hdr = tk.Frame(self.frame, bg=_PANEL_BG, pady=10)
        hdr.grid(row=0, column=0, columnspan=2, sticky="ew")
        hdr.columnconfigure((0, 1, 2, 3, 4), weight=1)

        title = tk.Label(
            hdr, text="⚡ SkillMap", bg=_PANEL_BG, fg=_ACCENT,
            font=("Segoe UI", 14, "bold"), padx=16,
        )
        title.grid(row=0, column=0, sticky="w")

        subtitle = tk.Label(
            hdr,
            text="Real-time skill demand from live job crawls",
            bg=_PANEL_BG, fg=_TEXT_DIM, font=_FONT_SMALL,
        )
        subtitle.grid(row=1, column=0, sticky="w", padx=16)

        # Stat cards
        self._stat_vars = {}
        stats_config = [
            ("total_jobs",   "Jobs Indexed",  _ACCENT2,  1),
            ("total_roles",  "Roles",         _GREEN,    2),
            ("total_skills", "Skills",        _AMBER,    3),
            ("top_skill",    "Top Skill",     _TEXT,     4),
        ]
        for key, label, color, col in stats_config:
            card = tk.Frame(hdr, bg=_CARD_BG, padx=12, pady=6, relief="flat")
            card.grid(row=0, column=col, rowspan=2, padx=6, pady=6, sticky="nsew")

            val_var = tk.StringVar(value="—")
            self._stat_vars[key] = val_var

            tk.Label(card, textvariable=val_var, bg=_CARD_BG,
                     fg=color, font=_FONT_STAT).pack()
            tk.Label(card, text=label, bg=_CARD_BG,
                     fg=_TEXT_DIM, font=_FONT_STAT_LB).pack()

    # ═══════════════════════════════════════════════════════════════
    # BUILD — Left panel (controls)
    # ═══════════════════════════════════════════════════════════════

    def _build_left_panel(self) -> None:
        left = tk.Frame(self.frame, bg=_PANEL_BG, width=240)
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 1))
        left.pack_propagate(False)
        left.columnconfigure(0, weight=1)

        # ── Section: Analyze Role ──────────────────────────────
        self._section(left, "ANALYZE ROLE")

        tk.Label(left, text="Role name", bg=_PANEL_BG,
                 fg=_TEXT_DIM, font=_FONT_SMALL).pack(anchor="w", padx=12)

        role_frame = tk.Frame(left, bg=_PANEL_BG)
        role_frame.pack(fill="x", padx=12, pady=(0, 6))

        self._role_cb = ttk.Combobox(
            role_frame, textvariable=self._current_role,
            state="normal", font=_FONT_MONO
        )
        self._role_cb.pack(side="left", fill="x", expand=True)
        self._role_cb.bind("<Return>", lambda e: self._on_analyze())
        self._role_cb.bind("<<ComboboxSelected>>", lambda e: self._on_analyze())


        # Analyze button
        analyze_btn = tk.Button(
            left, text="🔍  Analyze Skills", command=self._on_analyze,
            bg=_ACCENT2, fg=_BG, font=_FONT_TITLE,
            relief="flat", padx=10, pady=6, cursor="hand2",
            activebackground="#06b6d4",
        )
        analyze_btn.pack(fill="x", padx=12, pady=8)

        # ── Status label ───────────────────────────────────────
        self._status_var = tk.StringVar(value="Ready.")
        tk.Label(
            left, textvariable=self._status_var,
            bg=_PANEL_BG, fg=_TEXT_DIM, font=_FONT_SMALL,
            wraplength=200, justify="left",
        ).pack(padx=12, pady=4, anchor="w")

    # ═══════════════════════════════════════════════════════════════
    # BUILD — Right panel (charts)
    # ═══════════════════════════════════════════════════════════════

    def _build_right_panel(self) -> None:
        right = tk.Frame(self.frame, bg=_BG)
        right.grid(row=1, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        # Tab strip (manual, not ttk.Notebook, for full style control)
        tab_bar = tk.Frame(right, bg=_PANEL_BG, pady=0)
        tab_bar.grid(row=0, column=0, sticky="ew")

        self._chart_frame = tk.Frame(right, bg=_BG)
        self._chart_frame.grid(row=1, column=0, sticky="nsew")
        self._chart_frame.columnconfigure(0, weight=1)
        self._chart_frame.rowconfigure(0, weight=1)

        self._active_tab = tk.StringVar(value="demand")
        for tab_id, label in [("demand", "📊  Skill Demand"), ("cooc", "🕸  Co-Occurrence Map")]:
            btn = tk.Button(
                tab_bar, text=label,
                command=lambda t=tab_id: self._switch_tab(t),
                bg=_ACCENT if tab_id == "demand" else _PANEL_BG,
                fg="white" if tab_id == "demand" else _TEXT_DIM,
                font=_FONT_BODY, relief="flat", padx=16, pady=8,
                cursor="hand2",
            )
            btn.pack(side="left")
            # Store reference so we can update colours on switch
            if not hasattr(self, "_tab_buttons"):
                self._tab_buttons = {}
            self._tab_buttons[tab_id] = btn

        # Build both chart canvases (stacked; only one visible at a time)
        self._build_demand_chart(self._chart_frame)
        self._build_cooc_canvas(self._chart_frame)

        self._switch_tab("demand")

    def _build_demand_chart(self, parent: tk.Frame) -> None:
        """Canvas-based horizontal bar chart."""
        container = tk.Frame(parent, bg=_BG)
        container.grid(row=0, column=0, sticky="nsew")
        container.columnconfigure(0, weight=1)
        container.rowconfigure(1, weight=1)
        self._demand_container = container

        # Role info strip
        info = tk.Frame(container, bg=_PANEL_BG, pady=8)
        info.grid(row=0, column=0, sticky="ew")
        self._demand_role_lbl = tk.Label(
            info, text="Select a role and click Analyze",
            bg=_PANEL_BG, fg=_TEXT, font=_FONT_TITLE, padx=16,
        )
        self._demand_role_lbl.pack(side="left")
        self._demand_count_lbl = tk.Label(
            info, text="", bg=_PANEL_BG, fg=_TEXT_DIM, font=_FONT_SMALL, padx=16,
        )
        self._demand_count_lbl.pack(side="left")

        # Scrollable canvas for bars
        scroll_frame = tk.Frame(container, bg=_BG)
        scroll_frame.grid(row=1, column=0, sticky="nsew", padx=16, pady=12)
        scroll_frame.columnconfigure(0, weight=1)
        scroll_frame.rowconfigure(0, weight=1)

        self._demand_canvas = tk.Canvas(scroll_frame, bg=_CARD_BG, highlightthickness=0)
        vsb = ttk.Scrollbar(scroll_frame, orient="vertical",
                             command=self._demand_canvas.yview)
        self._demand_canvas.configure(yscrollcommand=vsb.set)
        self._demand_canvas.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        self._demand_canvas.bind("<MouseWheel>", self._on_mousewheel)

    def _build_cooc_canvas(self, parent: tk.Frame) -> None:
        """Force-layout-style canvas for the co-occurrence network."""
        container = tk.Frame(parent, bg=_BG)
        container.grid(row=0, column=0, sticky="nsew")
        container.columnconfigure(0, weight=1)
        container.rowconfigure(1, weight=1)
        self._cooc_container = container

        info = tk.Frame(container, bg=_PANEL_BG, pady=8)
        info.grid(row=0, column=0, sticky="ew")
        tk.Label(
            info,
            text="Skills that appear together in the same job description",
            bg=_PANEL_BG, fg=_TEXT_DIM, font=_FONT_SMALL, padx=16,
        ).pack(side="left")

        self._cooc_canvas = tk.Canvas(container, bg=_CARD_BG, highlightthickness=0)
        self._cooc_canvas.grid(row=1, column=0, sticky="nsew", padx=16, pady=12)

    # ═══════════════════════════════════════════════════════════════
    # CHART RENDERING — Demand bar chart
    # ═══════════════════════════════════════════════════════════════

    def _render_demand_chart(self, role: str) -> None:
        """Draw the horizontal bar chart for the given role."""
        results = self._ranker.rank_skills_for_role(role, top_n=20)
        count   = self._skill_index.get_role_job_count(role)

        self._demand_role_lbl.config(text=f"Skills for:  {role}")
        self._demand_count_lbl.config(
            text=f"({count} job posting{'s' if count != 1 else ''} indexed)"
        )

        c = self._demand_canvas
        c.delete("all")

        if not results:
            c.create_text(
                200, 60, text="No data yet.\nCrawl a job portal first.",
                fill=_TEXT_DIM, font=_FONT_TITLE, justify="center",
            )
            return

        px = SKILLMAP_CHART_PADDING_X
        py = SKILLMAP_CHART_PADDING_Y
        bar_h  = SKILLMAP_BAR_HEIGHT
        gap    = SKILLMAP_BAR_GAP
        label_w = 160   # pixels reserved for skill name on the left
        bar_max = SKILLMAP_BAR_MAX_WIDTH

        total_h = py * 2 + len(results) * (bar_h + gap)
        c.configure(scrollregion=(0, 0, label_w + bar_max + 80, total_h))

        for i, (skill, pct, tier) in enumerate(results):
            y_top = py + i * (bar_h + gap)
            y_mid = y_top + bar_h // 2

            # Skill label (right-aligned)
            c.create_text(
                px + label_w - 8, y_mid,
                text=skill, anchor="e", fill=_TEXT, font=_FONT_BODY,
            )

            # Background track
            c.create_rectangle(
                px + label_w, y_top,
                px + label_w + bar_max, y_top + bar_h,
                fill=_BG, outline="", width=0,
            )

            # Filled bar
            bar_w = int(bar_max * pct)
            color = SKILLMAP_TIER_COLORS.get(tier, _SLATE)
            if bar_w > 0:
                c.create_rectangle(
                    px + label_w, y_top,
                    px + label_w + bar_w, y_top + bar_h,
                    fill=color, outline="", width=0,
                )

            # Percentage label
            c.create_text(
                px + label_w + bar_max + 6, y_mid,
                text=f"{pct:.0%}", anchor="w",
                fill=color, font=_FONT_BODY,
            )

            # Tier badge on hover (static display for now)
            if pct >= 0.60:
                c.create_text(
                    px + label_w + bar_w - 6, y_mid,
                    text=tier, anchor="e",
                    fill=_BG, font=_FONT_SMALL,
                )

        # Legend
        legend_y = total_h - py
        for idx, (label, color) in enumerate(SKILLMAP_TIER_COLORS.items()):
            lx = px + idx * 140
            c.create_rectangle(lx, legend_y - 8, lx + 12, legend_y + 4,
                                fill=color, outline="")
            c.create_text(lx + 16, legend_y - 2, text=label, anchor="w",
                          fill=_TEXT_DIM, font=_FONT_SMALL)

    # ═══════════════════════════════════════════════════════════════
    # CHART RENDERING — Co-Occurrence map
    # ═══════════════════════════════════════════════════════════════

    def _render_cooc_map(self, role: str | None = None) -> None:
        """
        Draw a circular node-link diagram for skill co-occurrence.
        Nodes = top skills, Edges = co-occurrence frequency.
        """
        pairs = self._ranker.get_cooccurrence_pairs(
            role=role,
            top_skills=SKILLMAP_COOC_TOP_SKILLS,
            min_count=SKILLMAP_COOC_MIN_COUNT,
            max_pairs=SKILLMAP_COOC_MAX_PAIRS,
        )

        c = self._cooc_canvas
        c.delete("all")
        c.update_idletasks()

        W = c.winfo_width()  or 600
        H = c.winfo_height() or 400

        if not pairs:
            c.create_text(
                W // 2, H // 2,
                text="No co-occurrence data yet.\nCrawl more job pages.",
                fill=_TEXT_DIM, font=_FONT_TITLE, justify="center",
            )
            return

        # Collect unique nodes
        nodes: dict[str, int] = {}   # skill → frequency (edge weight sum)
        for a, b, cnt in pairs:
            nodes[a] = nodes.get(a, 0) + cnt
            nodes[b] = nodes.get(b, 0) + cnt

        node_list = sorted(nodes.keys(), key=lambda s: -nodes[s])
        n = len(node_list)

        # Place nodes in a circle
        cx, cy = W // 2, H // 2
        radius = min(W, H) // 2 - SKILLMAP_COOC_NODE_RADIUS - 30
        positions: dict[str, tuple[float, float]] = {}
        for i, skill in enumerate(node_list):
            angle = 2 * math.pi * i / n - math.pi / 2
            x = cx + radius * math.cos(angle)
            y = cy + radius * math.sin(angle)
            positions[skill] = (x, y)

        # Draw edges
        max_cnt = max(cnt for _, _, cnt in pairs)
        for a, b, cnt in pairs:
            ax, ay = positions[a]
            bx, by = positions[b]
            weight = cnt / max_cnt
            width  = max(1, int(weight * 5))
            alpha_hex = format(int(40 + weight * 160), "02x")
            # Tkinter doesn't support alpha on canvas lines; use grey shading
            grey  = int(30 + weight * 120)
            color = f"#{grey:02x}{grey:02x}{min(255, grey + 80):02x}"
            c.create_line(ax, ay, bx, by, fill=color, width=width)
            # Co-occurrence count label at midpoint
            mx, my = (ax + bx) / 2, (ay + by) / 2
            c.create_text(mx, my, text=str(cnt), fill=_TEXT_DIM,
                          font=_FONT_SMALL)

        # Draw nodes on top of edges
        nr = SKILLMAP_COOC_NODE_RADIUS
        max_freq = max(nodes.values())
        for skill, (x, y) in positions.items():
            freq_ratio = nodes[skill] / max_freq
            node_r = int(nr * 0.6 + nr * 0.4 * freq_ratio)
            # Colour by tier based on global demand
            global_stats = self._ranker.rank_global_skills(top_n=100)
            pct_map = {s: p for s, p, _ in global_stats}
            pct   = pct_map.get(skill, 0)
            color = (
                _GREEN if pct >= 0.60 else
                _AMBER if pct >= 0.30 else
                _SLATE
            )
            c.create_oval(
                x - node_r, y - node_r, x + node_r, y + node_r,
                fill=color, outline=_BG, width=2,
            )
            c.create_text(
                x, y, text=skill, fill=_BG,
                font=_FONT_SMALL,
                width=node_r * 2 - 4,
            )

    # ═══════════════════════════════════════════════════════════════
    # EVENT HANDLERS
    # ═══════════════════════════════════════════════════════════════

    def clear_view(self) -> None:
        self._current_role.set('')
        self._demand_canvas.delete('all')
        self._cooc_canvas.delete('all')
        self._demand_role_lbl.config(text='Select a role and click Analyze')
        self._demand_count_lbl.config(text='')
        self._refresh_header()
        self._refresh_roles_list()
        self._set_status('Data reset.')

    def notify_crawl_done(self) -> None:
        """
        Called by AppUI (on main thread via root.after) when the crawl
        monitor thread posts '__CRAWL_DONE__' to the UI queue.
        """
        self._refresh_header()
        self._refresh_roles_list()
        self._set_status("✓ Crawl complete. Analyze a role to see results.")

    def _refresh_roles_list(self) -> None:
        """Dynamically populate the roles combobox with actually indexed roles."""
        roles = self._skill_index.get_all_roles()
        if hasattr(self, '_role_cb'):
            if roles:
                self._role_cb['values'] = roles
                if not self._current_role.get():
                    self._current_role.set(roles[0])
            else:
                self._role_cb['values'] = []
                self._current_role.set("")

    def _on_analyze(self) -> None:
        role = self._current_role.get().strip()
        if not role:
            self._set_status("Enter a role name first.")
            return

        if not self._ranker.role_has_data(role):
            self._set_status(
                f"No data for '{role}'. "
                "Try crawling a job portal, or check the exact role name."
            )
            return

        self._render_demand_chart(role)
        self._render_cooc_map(role)
        self._switch_tab("demand")
        self._set_status(f"Showing top skills for: {role}")
        self._refresh_header()
        self._refresh_roles_list()

    def _select_role(self, role: str) -> None:
        self._current_role.set(role)
        self._on_analyze()

    def _switch_tab(self, tab_id: str) -> None:
        self._active_tab.set(tab_id)
        if tab_id == "demand":
            self._demand_container.tkraise()
        else:
            self._cooc_container.tkraise()
        # Update tab button colours
        for tid, btn in self._tab_buttons.items():
            if tid == tab_id:
                btn.config(bg=_ACCENT, fg="white")
            else:
                btn.config(bg=_PANEL_BG, fg=_TEXT_DIM)

    def _on_mousewheel(self, event) -> None:
        self._demand_canvas.yview_scroll(-1 * (event.delta // 120), "units")

    # ═══════════════════════════════════════════════════════════════
    # HELPERS
    # ═══════════════════════════════════════════════════════════════

    def _refresh_header(self) -> None:
        """Pull fresh stats from the SkillRanker and update the header cards."""
        summary = self._ranker.get_summary()
        self._stat_vars["total_jobs"].set(str(summary["total_jobs"]))
        self._stat_vars["total_roles"].set(str(summary["total_roles"]))
        self._stat_vars["total_skills"].set(str(summary["total_skills"]))
        self._stat_vars["top_skill"].set(summary["top_skill"] or "—")

    def _set_status(self, msg: str) -> None:
        self._status_var.set(msg)

    def _section(self, parent: tk.Frame, title: str) -> None:
        """Render a section divider label."""
        tk.Label(
            parent, text=title, bg=_PANEL_BG, fg=_ACCENT,
            font=("Segoe UI", 8, "bold"), pady=6, padx=12,
        ).pack(anchor="w")
        tk.Frame(parent, bg=_BORDER, height=1).pack(fill="x", padx=12, pady=(0, 8))


