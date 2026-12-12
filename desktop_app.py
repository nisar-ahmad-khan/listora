"""Listora — Marketplace Listing Manager desktop app.

CustomTkinter frontend connected to the local SQLite backend in
``marketplace_manager``. This app organises listing data locally only: it
never posts to Facebook, never automates a browser, and stores no passwords
or sessions. The publishing queue is a manual checklist.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

from marketplace_manager import catalogue, services
from marketplace_manager.database import (
    database_path,
    get_engine,
    get_session_factory,
    init_db,
    resolve_data_dir,
)


APP_ROOT = Path(__file__).resolve().parent


def resource_path(relative: str) -> Path:
    """Resolve a bundled resource in dev and in the PyInstaller build.

    When frozen (onedir), PyInstaller sets ``sys._MEIPASS`` to the
    ``_internal`` folder where bundled data files land. When running from
    source there is no ``_MEIPASS``, so resources resolve next to this file.
    """
    base = Path(getattr(sys, "_MEIPASS", APP_ROOT))
    candidate = base / relative
    if candidate.exists():
        return candidate
    return APP_ROOT / relative


CSV_DIRECTORY = resource_path("csvs")

COLORS = {
    "background": "#F4F7FA",
    "sidebar": "#101C2C",
    "navy": "#1D3557",
    "teal": "#0D9488",
    "teal_hover": "#0F766E",
    "success": "#16A34A",
    "warning": "#D97706",
    "error": "#DC2626",
    "text": "#172033",
    "muted": "#64748B",
    "border": "#E2E8F0",
    "white": "#FFFFFF",
}

NAVIGATION = (
    "Dashboard",
    "Products",
    "Templates",
    "Bulk Import",
    "Catalogue Export",
    "Image Library",
    "Publishing Queue",
    "Publishing History",
    "Facebook Accounts",
    "Groups",
    "Settings",
    "Help & Documentation",
)

STATUS_FILTERS = ("All", "draft", "ready", "published", "archived")
STATUS_VALUES = ("draft", "ready", "published", "archived")


class MarketplaceListingManager(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("light")
        self.title("Marketplace Listing Manager")
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        window_width = min(1366, screen_width - 40)
        window_height = min(768, screen_height - 40)
        self.geometry(f"{window_width}x{window_height}")
        self.minsize(min(1100, window_width), min(680, window_height))
        self.configure(fg_color=COLORS["background"])

        # Local backend: SQLite database in the per-user data directory.
        self.data_dir = resolve_data_dir()
        self.db_path = database_path(self.data_dir)
        self.engine = get_engine(self.data_dir)
        init_db(self.engine)
        self.session_factory = get_session_factory(self.engine)
        try:
            with self._session() as session:
                services.ensure_default_templates(session)
        except Exception:
            pass  # seeding must never stop the app opening
        self.currency_symbol = self._load_currency_symbol()

        # Page state kept across re-renders.
        self.products_kind = "Items"
        self.products_search = ""
        self.products_status = "All"
        self.import_kind = "Items"
        self.import_result = ""
        self.catalogue_result = ""
        self.template_preview = ""

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.active_page = "Dashboard"
        self.navigation_buttons: dict[str, ctk.CTkButton] = {}

        self._build_sidebar()
        self.content = ctk.CTkFrame(self, fg_color=COLORS["background"], corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)
        self.show_page("Dashboard")

    # ------------------------------------------------------------------
    # Backend plumbing
    # ------------------------------------------------------------------

    @contextmanager
    def _session(self):
        session = self.session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def _load_currency_symbol(self) -> str:
        try:
            with self._session() as session:
                return services.get_setting(session, "currency_symbol", "$") or "$"
        except Exception:
            return "$"

    def _show_error(self, error: Exception) -> None:
        messagebox.showerror("Listora", str(error), parent=self)

    def _format_price(self, price: float | None) -> str:
        if price is None:
            return "—"
        text = f"{price:,.2f}"
        if text.endswith(".00"):
            text = text[:-3]
        return f"{self.currency_symbol}{text}"

    @staticmethod
    def _format_datetime(value: datetime | None) -> str:
        return value.strftime("%d %b %Y, %H:%M") if value else "—"

    # ------------------------------------------------------------------
    # Sidebar / navigation
    # ------------------------------------------------------------------

    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(self, width=238, fg_color=COLORS["sidebar"], corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(2, weight=1)

        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=20, pady=(24, 28))
        ctk.CTkLabel(
            brand,
            text="MARKETPLACE",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#7DD3C7",
            anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            brand,
            text="Listing Manager",
            font=ctk.CTkFont(size=19, weight="bold"),
            text_color=COLORS["white"],
            anchor="w",
        ).pack(fill="x", pady=(3, 0))

        nav = ctk.CTkFrame(sidebar, fg_color="transparent")
        nav.grid(row=1, column=0, sticky="new", padx=12)
        nav.grid_columnconfigure(0, weight=1)
        for index, page in enumerate(NAVIGATION):
            button = ctk.CTkButton(
                nav,
                text=page,
                anchor="w",
                height=40,
                corner_radius=8,
                fg_color="transparent",
                hover_color=COLORS["navy"],
                text_color="#D5DFEA",
                font=ctk.CTkFont(size=13, weight="bold" if page == "Dashboard" else "normal"),
                command=lambda selected_page=page: self.show_page(selected_page),
            )
            button.grid(row=index, column=0, sticky="ew", pady=2)
            self.navigation_buttons[page] = button

        footer = ctk.CTkFrame(sidebar, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", padx=20, pady=20)
        ctk.CTkLabel(
            footer,
            text="LOCAL WORKSPACE",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#93A4B8",
            anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            footer,
            text="v0.2.0  |  Local backend",
            font=ctk.CTkFont(size=11),
            text_color="#D5DFEA",
            anchor="w",
        ).pack(fill="x", pady=(4, 0))

    def show_page(self, page: str) -> None:
        self.active_page = page
        for name, button in self.navigation_buttons.items():
            is_active = name == page
            button.configure(
                fg_color=COLORS["navy"] if is_active else "transparent",
                text_color=COLORS["white"] if is_active else "#D5DFEA",
            )

        for child in self.content.winfo_children():
            child.destroy()

        renderers = {
            "Dashboard": self._render_dashboard,
            "Products": self._render_products,
            "Templates": self._render_templates,
            "Bulk Import": self._render_import,
            "Catalogue Export": self._render_catalogue,
            "Image Library": self._render_images,
            "Publishing Queue": self._render_queue,
            "Publishing History": self._render_history,
            "Facebook Accounts": self._render_accounts,
            "Groups": self._render_groups,
            "Settings": self._render_settings,
            "Help & Documentation": self._render_help,
        }
        try:
            renderers[page]()
        except Exception as error:  # keep the shell alive on backend errors
            self._render_page_error(page, error)

    # ------------------------------------------------------------------
    # Shared widgets
    # ------------------------------------------------------------------

    def _scroll_page(self, page_name: str, title: str, subtitle: str):
        page = ctk.CTkScrollableFrame(
            self.content,
            fg_color="transparent",
            scrollbar_button_color=COLORS["border"],
        )
        page.grid(row=0, column=0, sticky="nsew", padx=28, pady=24)
        page.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(page, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 20))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header,
            text=f"Workspace  /  {page_name}",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["muted"],
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header,
            text=title,
            font=ctk.CTkFont(size=27, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(7, 3))
        ctk.CTkLabel(
            header,
            text=subtitle,
            font=ctk.CTkFont(size=13),
            text_color=COLORS["muted"],
            anchor="w",
            wraplength=900,
            justify=tk.LEFT,
        ).grid(row=2, column=0, sticky="w")
        return page

    def _card(self, parent, row: int, column: int = 0, columnspan: int = 1, pady=(0, 14)):
        card = ctk.CTkFrame(
            parent,
            fg_color=COLORS["white"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=12,
        )
        card.grid(row=row, column=column, columnspan=columnspan, sticky="ew", pady=pady)
        card.grid_columnconfigure(0, weight=1)
        return card

    def _primary_button(self, parent, text: str, command, width: int = 150):
        return ctk.CTkButton(
            parent,
            text=text,
            width=width,
            height=38,
            fg_color=COLORS["teal"],
            hover_color=COLORS["teal_hover"],
            text_color=COLORS["white"],
            font=ctk.CTkFont(size=13, weight="bold"),
            command=command,
        )

    def _secondary_button(self, parent, text: str, command, width: int = 110):
        return ctk.CTkButton(
            parent,
            text=text,
            width=width,
            height=36,
            fg_color=COLORS["white"],
            hover_color="#EAF0F5",
            text_color=COLORS["navy"],
            border_width=1,
            border_color=COLORS["border"],
            command=command,
        )

    def _danger_button(self, parent, text: str, command, width: int = 90):
        return ctk.CTkButton(
            parent,
            text=text,
            width=width,
            height=36,
            fg_color=COLORS["white"],
            hover_color="#FEF2F2",
            text_color=COLORS["error"],
            border_width=1,
            border_color="#FECACA",
            command=command,
        )

    def _section_title(self, parent, row: int, text: str) -> None:
        ctk.CTkLabel(
            parent,
            text=text,
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).grid(row=row, column=0, sticky="ew", pady=(10, 10))

    def _empty_state(self, parent, row: int, message: str) -> None:
        card = self._card(parent, row)
        ctk.CTkLabel(
            card,
            text=message,
            font=ctk.CTkFont(size=13),
            text_color=COLORS["muted"],
            anchor="w",
            wraplength=850,
            justify=tk.LEFT,
        ).pack(fill="x", padx=18, pady=16)

    def _note_card(self, parent, row: int, eyebrow: str, message: str) -> None:
        card = ctk.CTkFrame(
            parent,
            fg_color="#FFF8EB",
            border_color="#F3D6A4",
            border_width=1,
            corner_radius=12,
        )
        card.grid(row=row, column=0, sticky="ew", pady=(0, 14))
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card,
            text=eyebrow,
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#9A5B08",
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(14, 4))
        ctk.CTkLabel(
            card,
            text=message,
            font=ctk.CTkFont(size=13),
            text_color=COLORS["text"],
            anchor="w",
            wraplength=900,
            justify=tk.LEFT,
        ).grid(row=1, column=0, sticky="w", padx=18, pady=(0, 14))

    def _render_page_error(self, page_name: str, error: Exception) -> None:
        panel = ctk.CTkFrame(self.content, fg_color="transparent")
        panel.grid(row=0, column=0, sticky="nsew", padx=42, pady=38)
        panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            panel,
            text=f"{page_name} could not be loaded",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=COLORS["error"],
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            panel,
            text=str(error),
            font=ctk.CTkFont(size=13),
            text_color=COLORS["text"],
            anchor="w",
            wraplength=800,
            justify=tk.LEFT,
        ).grid(row=1, column=0, sticky="w", pady=(10, 0))

    def _confirm(self, message: str) -> bool:
        return bool(messagebox.askyesno("Listora", message, parent=self))

    # ------------------------------------------------------------------
    # Dashboard
    # ------------------------------------------------------------------

    def _render_dashboard(self) -> None:
        page = self._scroll_page(
            "Dashboard",
            "Your listings at a glance",
            "A local overview of your products, vehicles, groups, and checklist.",
        )
        for column in range(4):
            page.grid_columnconfigure(column, weight=1, uniform="metrics")

        with self._session() as session:
            stats = services.dashboard_stats(session)
            pending = [
                (job.title, job.note)
                for job in services.list_queue(session, status="pending")[:5]
            ]
            recent = [
                (entry.action, entry.detail, entry.created_at)
                for entry in stats["recent_activity"]
            ]
            stale = services.stale_listings(session)
            renewals = [
                ("Items", item.id, item.title, item.renewal_age_days)
                for item in stale["products"]
            ] + [
                ("Vehicles", item.id, item.display_title, item.renewal_age_days)
                for item in stale["vehicles"]
            ]
            renewal_days = services.renewal_days(session)

        metrics = (
            ("PRODUCTS", str(stats["products"]), "Items in your library", COLORS["teal"]),
            ("VEHICLES", str(stats["vehicles"]), "Vehicles in your library", COLORS["navy"]),
            ("GROUPS", str(stats["groups"]), "Saved group names", COLORS["navy"]),
            ("QUEUE PENDING", str(stats["queue_pending"]), "Checklist items to post", COLORS["navy"]),
        )
        for column, metric in enumerate(metrics):
            self._metric_card(page, column, metric)

        page.grid_columnconfigure(0, weight=1, uniform="panels")
        page.grid_columnconfigure(1, weight=1, uniform="panels")
        page.grid_columnconfigure(2, weight=1, uniform="panels")
        page.grid_columnconfigure(3, weight=1, uniform="panels")

        activity_lines = [
            f"{self._format_datetime(created)} — {detail or action}"
            for action, detail, created in recent
        ]
        self._list_panel(
            page, row=2, column=0, columnspan=2,
            eyebrow="ACTIVITY", title="Recent activity",
            lines=activity_lines,
            empty="No activity yet. Add a product or import a CSV to get started.",
        )
        queue_lines = [
            title + (f" — {note}" if note else "") for title, note in pending
        ]
        self._list_panel(
            page, row=2, column=2, columnspan=2,
            eyebrow="UP NEXT", title="Publishing queue",
            lines=queue_lines,
            empty="Nothing waiting on your checklist.",
            footer="Manual checklist only — you post listings yourself; "
                   "the app does not post to Facebook.",
        )

        self._renewals_panel(page, renewals, renewal_days)

        security = ctk.CTkFrame(
            page,
            fg_color="#FFF8EB",
            border_color="#F3D6A4",
            border_width=1,
            corner_radius=12,
        )
        security.grid(row=4, column=0, columnspan=4, sticky="ew", pady=(16, 0))
        security.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            security,
            text="ACCOUNT SESSION  |  NOT CHECKED",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#9A5B08",
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(14, 4))
        ctk.CTkLabel(
            security,
            text="The app does not store passwords or sessions and has not "
                 "inspected or validated a browser session.",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
            wraplength=900,
            justify=tk.LEFT,
        ).grid(row=1, column=0, sticky="w", padx=18, pady=(0, 14))

        actions = ctk.CTkFrame(page, fg_color="transparent")
        actions.grid(row=5, column=0, columnspan=4, sticky="ew", pady=(24, 4))
        for column, (label, destination) in enumerate(
            (
                ("Products", "Products"),
                ("Import CSV", "Bulk Import"),
                ("Manage images", "Image Library"),
                ("Review queue", "Publishing Queue"),
            )
        ):
            button = (
                self._primary_button(actions, label, lambda d=destination: self.show_page(d))
                if column == 0
                else self._secondary_button(actions, label, lambda d=destination: self.show_page(d))
            )
            button.configure(width=160)
            button.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 10, 0))
            actions.grid_columnconfigure(column, weight=1)

    def _metric_card(self, parent, column: int, metric: tuple[str, str, str, str]) -> None:
        title, value, detail, accent = metric
        card = ctk.CTkFrame(
            parent,
            fg_color=COLORS["white"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=12,
        )
        card.grid(row=1, column=column, sticky="ew", padx=(0 if column == 0 else 12, 0), pady=(0, 16))
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card, text=title, font=ctk.CTkFont(size=10, weight="bold"),
            text_color=COLORS["muted"], anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=16, pady=(15, 5))
        ctk.CTkLabel(
            card, text=value, font=ctk.CTkFont(size=27, weight="bold"),
            text_color=accent, anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=16)
        ctk.CTkLabel(
            card, text=detail, font=ctk.CTkFont(size=11),
            text_color=COLORS["muted"], anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=16, pady=(2, 15))

    def _list_panel(self, parent, row, column, columnspan, eyebrow, title, lines,
                    empty, footer="") -> None:
        panel = ctk.CTkFrame(
            parent,
            fg_color=COLORS["white"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=12,
        )
        panel.grid(row=row, column=column, columnspan=columnspan, sticky="nsew",
                   padx=(0 if column == 0 else 12, 0))
        panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            panel, text=eyebrow, font=ctk.CTkFont(size=10, weight="bold"),
            text_color=COLORS["teal"], anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 3))
        ctk.CTkLabel(
            panel, text=title, font=ctk.CTkFont(size=17, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 10))
        body = "\n".join(f"•  {line}" for line in lines) if lines else empty
        ctk.CTkLabel(
            panel, text=body, font=ctk.CTkFont(size=12),
            text_color=COLORS["text"] if lines else COLORS["muted"],
            anchor="w", justify=tk.LEFT, wraplength=440,
        ).grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 8 if footer else 16))
        if footer:
            ctk.CTkLabel(
                panel, text=footer, font=ctk.CTkFont(size=11),
                text_color=COLORS["muted"], anchor="w", justify=tk.LEFT, wraplength=440,
            ).grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 16))


    def _renewals_panel(self, page, renewals, renewal_days: int) -> None:
        panel = ctk.CTkFrame(
            page, fg_color=COLORS["white"], border_color=COLORS["border"],
            border_width=1, corner_radius=12,
        )
        panel.grid(row=3, column=0, columnspan=4, sticky="ew", pady=(16, 0))
        panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            panel, text="RENEWALS DUE", font=ctk.CTkFont(size=10, weight="bold"),
            text_color=COLORS["warning"], anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 3))
        ctk.CTkLabel(
            panel,
            text=f"Renewals due ({len(renewals)})",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 4))
        ctk.CTkLabel(
            panel,
            text=f"Published listings not renewed in the last {renewal_days} "
                 "day(s). Renew them yourself on Facebook, then mark them here.",
            font=ctk.CTkFont(size=12), text_color=COLORS["muted"], anchor="w",
            wraplength=900, justify=tk.LEFT,
        ).grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 10))
        if not renewals:
            ctk.CTkLabel(
                panel, text="Nothing due for renewal.",
                font=ctk.CTkFont(size=13), text_color=COLORS["muted"], anchor="w",
            ).grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 16))
            return
        for index, (kind, listing_id, title, age_days) in enumerate(renewals):
            age = (
                "published date unknown" if age_days is None
                else f"{age_days} day(s) since published/renewed"
            )
            ctk.CTkLabel(
                panel, text=f"{title}  —  {age}",
                font=ctk.CTkFont(size=13), text_color=COLORS["text"], anchor="w",
                wraplength=700, justify=tk.LEFT,
            ).grid(row=3 + index, column=0, sticky="ew", padx=18,
                   pady=(4, 12 if index == len(renewals) - 1 else 4))
            self._secondary_button(
                panel, "Mark renewed",
                lambda k=kind, rid=listing_id: self._mark_renewed(k, rid, "Dashboard"),
                width=130,
            ).grid(row=3 + index, column=1, sticky="e", padx=(10, 18),
                   pady=(4, 12 if index == len(renewals) - 1 else 4))

    def _mark_renewed(self, kind: str, listing_id: int, refresh_page: str) -> None:
        try:
            with self._session() as session:
                if kind == "Items":
                    services.mark_renewed(session, product_id=listing_id)
                else:
                    services.mark_renewed(session, vehicle_id=listing_id)
        except Exception as error:
            self._show_error(error)
            return
        self.show_page(refresh_page)

    # ------------------------------------------------------------------
    # Products / Vehicles
    # ------------------------------------------------------------------

    def _render_products(self) -> None:
        is_items = self.products_kind == "Items"
        page = self._scroll_page(
            "Products",
            "Products" if is_items else "Vehicles",
            "Your local listing library. Add, edit, search, and organise "
            "entries before you post them yourself.",
        )

        controls = ctk.CTkFrame(page, fg_color="transparent")
        controls.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        controls.grid_columnconfigure(1, weight=1)

        toggle = ctk.CTkSegmentedButton(
            controls,
            values=["Items", "Vehicles"],
            command=self._set_products_kind,
            fg_color=COLORS["white"],
            selected_color=COLORS["teal"],
            selected_hover_color=COLORS["teal_hover"],
            unselected_color=COLORS["white"],
            unselected_hover_color="#EAF0F5",
            text_color=COLORS["text"],
        )
        toggle.set(self.products_kind)
        toggle.grid(row=0, column=0, sticky="w")

        search_entry = ctk.CTkEntry(
            controls, placeholder_text="Search…", height=38,
            fg_color=COLORS["white"], border_color=COLORS["border"],
            text_color=COLORS["text"],
        )
        search_entry.insert(0, self.products_search)
        search_entry.grid(row=0, column=1, sticky="ew", padx=(14, 10))
        search_entry.bind("<Return>", lambda _e: self._apply_product_filter(search_entry, status_menu))

        status_menu = ctk.CTkOptionMenu(
            controls, values=list(STATUS_FILTERS), height=38, width=130,
            fg_color=COLORS["white"], button_color=COLORS["navy"],
            button_hover_color=COLORS["teal"], text_color=COLORS["text"],
        )
        status_menu.set(self.products_status)
        status_menu.grid(row=0, column=2, sticky="e", padx=(0, 10))

        self._secondary_button(
            controls, "Search",
            lambda: self._apply_product_filter(search_entry, status_menu), width=90,
        ).grid(row=0, column=3, sticky="e", padx=(0, 10))
        self._primary_button(
            controls,
            "Add product" if is_items else "Add vehicle",
            lambda: self._open_listing_form(None),
            width=140,
        ).grid(row=0, column=4, sticky="e")

        search = self.products_search or None
        status = None if self.products_status == "All" else self.products_status
        rows: list[dict] = []
        with self._session() as session:
            if is_items:
                for product in services.list_products(session, search=search, status=status):
                    subtitle = "  •  ".join(
                        part for part in (product.category, product.brand, product.location) if part
                    )
                    rows.append({
                        "id": product.id, "title": product.title,
                        "subtitle": subtitle, "price": product.price,
                        "status": product.status,
                        "published_at": product.published_at,
                        "last_renewed_at": product.last_renewed_at,
                        "groups": "; ".join(g.name for g in product.groups),
                    })
            else:
                for vehicle in services.list_vehicles(session, search=search, status=status):
                    bits = [vehicle.vehicle_type]
                    if vehicle.mileage is not None:
                        bits.append(f"{vehicle.mileage:,} miles")
                    bits.append(vehicle.location)
                    rows.append({
                        "id": vehicle.id, "title": vehicle.display_title,
                        "subtitle": "  •  ".join(part for part in bits if part),
                        "price": vehicle.price, "status": vehicle.status,
                        "published_at": vehicle.published_at,
                        "last_renewed_at": vehicle.last_renewed_at,
                        "groups": "; ".join(g.name for g in vehicle.groups),
                    })

        if not rows:
            self._empty_state(
                page, 2,
                "Nothing here yet. Use the Add button, or import your existing "
                "CSV from Bulk Import.",
            )
            return

        for index, row_data in enumerate(rows):
            card = self._card(page, 2 + index, pady=(0, 10))
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                card, text=row_data["title"],
                font=ctk.CTkFont(size=15, weight="bold"),
                text_color=COLORS["text"], anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 2))
            detail = row_data["subtitle"]
            if row_data["status"] == "published":
                dates = []
                if row_data.get("published_at"):
                    dates.append(
                        f"Published {self._format_datetime(row_data['published_at'])}"
                    )
                if row_data.get("last_renewed_at"):
                    dates.append(
                        f"Renewed {self._format_datetime(row_data['last_renewed_at'])}"
                    )
                if dates:
                    detail = f"{detail}   |   {'   |   '.join(dates)}" if detail else "   |   ".join(dates)
            if row_data["groups"]:
                detail = f"{detail}   |   Groups: {row_data['groups']}" if detail else f"Groups: {row_data['groups']}"
            ctk.CTkLabel(
                card, text=detail or "—", font=ctk.CTkFont(size=12),
                text_color=COLORS["muted"], anchor="w", wraplength=620, justify=tk.LEFT,
            ).grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))
            ctk.CTkLabel(
                card, text=self._format_price(row_data["price"]),
                font=ctk.CTkFont(size=15, weight="bold"),
                text_color=COLORS["teal"], anchor="e", width=110,
            ).grid(row=0, column=1, rowspan=2, sticky="e", padx=(10, 6))
            ctk.CTkLabel(
                card, text=row_data["status"].title(),
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=COLORS["navy"], fg_color="#EAF0F5",
                corner_radius=8, width=92, height=28,
            ).grid(row=0, column=2, rowspan=2, sticky="e", padx=6)
            if row_data["status"] == "published":
                self._secondary_button(
                    card, "Renew",
                    lambda rid=row_data["id"]: self._mark_renewed(
                        self.products_kind, rid, "Products"
                    ),
                    width=80,
                ).grid(row=0, column=3, rowspan=2, sticky="e", padx=6)
            self._secondary_button(
                card, "Edit",
                lambda rid=row_data["id"]: self._open_listing_form(rid), width=80,
            ).grid(row=0, column=4, rowspan=2, sticky="e", padx=6)
            self._danger_button(
                card, "Delete",
                lambda rid=row_data["id"], t=row_data["title"]: self._delete_listing(rid, t),
                width=80,
            ).grid(row=0, column=5, rowspan=2, sticky="e", padx=(6, 14))

    def _set_products_kind(self, kind: str) -> None:
        self.products_kind = kind
        self.show_page("Products")

    def _apply_product_filter(self, search_entry, status_menu) -> None:
        self.products_search = search_entry.get().strip()
        self.products_status = status_menu.get()
        self.show_page("Products")

    def _delete_listing(self, listing_id: int, title: str) -> None:
        if not self._confirm(f"Delete '{title}' from your local library?"):
            return
        try:
            with self._session() as session:
                if self.products_kind == "Items":
                    services.delete_product(session, listing_id)
                else:
                    services.delete_vehicle(session, listing_id)
        except Exception as error:
            self._show_error(error)
            return
        self.show_page("Products")

    def _listing_form_fields(self, existing: dict | None) -> list[dict]:
        values = existing or {}
        if self.products_kind == "Items":
            fields = [
                ("title", "Title *", "entry"),
                ("price", "Price", "entry"),
                ("category", "Category", "entry"),
                ("condition", "Condition", "entry"),
                ("brand", "Brand", "entry"),
                ("location", "Location", "entry"),
                ("photos_folder", "Photos folder", "entry"),
                ("photos_names", "Photo names (; separated)", "entry"),
                ("description", "Description", "text"),
            ]
        else:
            fields = [
                ("vehicle_type", "Vehicle type", "entry"),
                ("year", "Year", "entry"),
                ("make", "Make", "entry"),
                ("model", "Model", "entry"),
                ("mileage", "Mileage", "entry"),
                ("fuel_type", "Fuel type", "entry"),
                ("price", "Price", "entry"),
                ("location", "Location", "entry"),
                ("photos_folder", "Photos folder", "entry"),
                ("photos_names", "Photo names (; separated)", "entry"),
                ("description", "Description", "text"),
            ]
        form_fields = [
            {"key": key, "label": label, "kind": kind,
             "value": "" if values.get(key) is None else str(values.get(key, ""))}
            for key, label, kind in fields
        ]
        form_fields.append({
            "key": "groups", "label": "Groups (; separated)", "kind": "entry",
            "value": values.get("groups", ""),
        })
        form_fields.append({
            "key": "status", "label": "Status", "kind": "option",
            "options": list(STATUS_VALUES), "value": values.get("status", "draft"),
        })
        return form_fields

    def _open_listing_form(self, listing_id: int | None) -> None:
        existing = None
        if listing_id is not None:
            try:
                with self._session() as session:
                    if self.products_kind == "Items":
                        item = services.get_product(session, listing_id)
                        if item is None:
                            raise ValueError("That product no longer exists.")
                        existing = {
                            "title": item.title, "price": item.price,
                            "category": item.category, "condition": item.condition,
                            "brand": item.brand, "location": item.location,
                            "photos_folder": item.photos_folder,
                            "photos_names": item.photos_names,
                            "description": item.description, "status": item.status,
                            "groups": "; ".join(g.name for g in item.groups),
                        }
                    else:
                        item = services.get_vehicle(session, listing_id)
                        if item is None:
                            raise ValueError("That vehicle no longer exists.")
                        existing = {
                            "vehicle_type": item.vehicle_type, "year": item.year,
                            "make": item.make, "model": item.model,
                            "mileage": item.mileage, "fuel_type": item.fuel_type,
                            "price": item.price, "location": item.location,
                            "photos_folder": item.photos_folder,
                            "photos_names": item.photos_names,
                            "description": item.description, "status": item.status,
                            "groups": "; ".join(g.name for g in item.groups),
                        }
            except Exception as error:
                self._show_error(error)
                return

        noun = "product" if self.products_kind == "Items" else "vehicle"
        title = f"{'Edit' if listing_id else 'Add'} {noun}"
        try:
            with self._session() as session:
                kind = "items" if self.products_kind == "Items" else "vehicles"
                template_options = [
                    (template.id, template.name)
                    for template in services.list_templates(session, kind=kind)
                ]
        except Exception:
            template_options = []

        def apply_template(values: dict, template_id: int) -> tuple[str, str]:
            listing = dict(values)
            try:
                listing["price"] = float(str(listing.get("price", "")).replace(",", ""))
            except ValueError:
                listing["price"] = None
            for numeric in ("year", "mileage"):
                try:
                    listing[numeric] = int(str(listing.get(numeric, "")).replace(",", ""))
                except ValueError:
                    listing[numeric] = None
            with self._session() as session:
                template = services.get_template(session, template_id)
                if template is None:
                    raise ValueError("That template no longer exists.")
                return services.render_template(template, listing)

        def save(values: dict) -> None:
            groups = [name.strip() for name in values.pop("groups", "").split(";") if name.strip()]
            with self._session() as session:
                if self.products_kind == "Items":
                    if listing_id is None:
                        services.create_product(session, values, group_names=groups)
                    else:
                        services.update_product(session, listing_id, values, group_names=groups)
                else:
                    if listing_id is None:
                        services.create_vehicle(session, values, group_names=groups)
                    else:
                        services.update_vehicle(session, listing_id, values, group_names=groups)
            self.show_page("Products")

        self._open_form_dialog(
            title, self._listing_form_fields(existing), save,
            template_options=template_options, on_apply_template=apply_template,
        )

    def _open_form_dialog(
        self, title: str, fields: list[dict], on_save,
        hint: str = "", template_options=None, on_apply_template=None,
    ) -> None:
        dialog = ctk.CTkToplevel(self)
        dialog.title(title)
        dialog.geometry("560x680")
        dialog.configure(fg_color=COLORS["background"])
        dialog.transient(self)
        dialog.grab_set()
        dialog.grid_columnconfigure(0, weight=1)
        dialog.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            dialog, text=title, font=ctk.CTkFont(size=20, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 12))

        top = ctk.CTkFrame(dialog, fg_color="transparent")
        top.grid(row=1, column=0, sticky="ew", padx=24)
        top.grid_columnconfigure(0, weight=1)
        rendered_title_label = None
        if hint:
            ctk.CTkLabel(
                top, text=hint, font=ctk.CTkFont(size=12),
                text_color=COLORS["muted"], anchor="w",
                wraplength=510, justify=tk.LEFT,
            ).grid(row=0, column=0, sticky="ew", pady=(0, 8))

        body = ctk.CTkScrollableFrame(dialog, fg_color="transparent")
        body.grid(row=2, column=0, sticky="nsew", padx=24)
        body.grid_columnconfigure(0, weight=1)

        widgets: dict[str, object] = {}
        for index, field in enumerate(fields):
            ctk.CTkLabel(
                body, text=field["label"], font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COLORS["muted"], anchor="w",
            ).grid(row=index * 2, column=0, sticky="ew", pady=(8, 3))
            if field["kind"] == "text":
                widget = ctk.CTkTextbox(
                    body, height=90, fg_color=COLORS["white"],
                    border_color=COLORS["border"], border_width=1,
                    text_color=COLORS["text"],
                )
                widget.insert("1.0", field.get("value", ""))
            elif field["kind"] == "option":
                widget = ctk.CTkOptionMenu(
                    body, values=field["options"], height=38,
                    fg_color=COLORS["white"], button_color=COLORS["navy"],
                    button_hover_color=COLORS["teal"], text_color=COLORS["text"],
                )
                widget.set(field.get("value") or field["options"][0])
            else:
                widget = ctk.CTkEntry(
                    body, height=38, fg_color=COLORS["white"],
                    border_color=COLORS["border"], text_color=COLORS["text"],
                )
                widget.insert(0, field.get("value", ""))
            widget.grid(row=index * 2 + 1, column=0, sticky="ew")
            widgets[field["key"]] = (field["kind"], widget)

        def collect_values() -> dict[str, str]:
            values: dict[str, str] = {}
            for key, (kind, widget) in widgets.items():
                if kind == "text":
                    values[key] = widget.get("1.0", "end").strip()
                else:
                    values[key] = widget.get().strip()
            return values

        if template_options and on_apply_template is not None:
            template_ids = {name: tid for tid, name in template_options}
            bar = ctk.CTkFrame(top, fg_color="transparent")
            bar.grid(row=1, column=0, sticky="ew", pady=(0, 4))
            bar.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(
                bar, text="Apply template", font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COLORS["muted"], anchor="w",
            ).grid(row=0, column=0, sticky="w", padx=(0, 10))
            template_menu = ctk.CTkOptionMenu(
                bar, values=[name for _tid, name in template_options], height=36,
                fg_color=COLORS["white"], button_color=COLORS["navy"],
                button_hover_color=COLORS["teal"], text_color=COLORS["text"],
            )
            template_menu.set(template_options[0][1])
            template_menu.grid(row=0, column=1, sticky="ew", padx=(0, 10))

            def apply_selected_template() -> None:
                try:
                    rendered_title, rendered_description = on_apply_template(
                        collect_values(), template_ids[template_menu.get()]
                    )
                except Exception as error:
                    messagebox.showerror("Listora", str(error), parent=dialog)
                    return
                if "title" in widgets and rendered_title:
                    _kind, title_widget = widgets["title"]
                    title_widget.delete(0, "end")
                    title_widget.insert(0, rendered_title)
                elif rendered_title_label is not None:
                    rendered_title_label.configure(
                        text=f"Rendered title: {rendered_title}"
                    )
                if "description" in widgets:
                    _kind, description_widget = widgets["description"]
                    description_widget.delete("1.0", "end")
                    description_widget.insert("1.0", rendered_description)

            self._secondary_button(
                bar, "Apply", apply_selected_template, width=90,
            ).grid(row=0, column=2, sticky="e")
            if "title" not in widgets:
                rendered_title_label = ctk.CTkLabel(
                    top, text="", font=ctk.CTkFont(size=12),
                    text_color=COLORS["navy"], anchor="w",
                    wraplength=510, justify=tk.LEFT,
                )
                rendered_title_label.grid(row=2, column=0, sticky="ew", pady=(2, 6))

        buttons = ctk.CTkFrame(dialog, fg_color="transparent")
        buttons.grid(row=3, column=0, sticky="ew", padx=24, pady=18)
        buttons.grid_columnconfigure(0, weight=1)

        def collect_and_save() -> None:
            values = collect_values()
            try:
                on_save(values)
            except Exception as error:
                messagebox.showerror("Listora", str(error), parent=dialog)
                return
            dialog.destroy()

        self._secondary_button(buttons, "Cancel", dialog.destroy, width=110).grid(
            row=0, column=1, sticky="e", padx=(0, 10)
        )
        self._primary_button(buttons, "Save", collect_and_save, width=130).grid(
            row=0, column=2, sticky="e"
        )


    # ------------------------------------------------------------------
    # Templates
    # ------------------------------------------------------------------

    def _render_templates(self) -> None:
        page = self._scroll_page(
            "Templates",
            "Listing Templates",
            "Reusable title and description text with placeholders such as "
            "{title}, {brand}, {price}, {year}, {make}, and {model}. Apply a "
            "template from the Products add/edit form, or preview it below.",
        )

        with self._session() as session:
            templates = [
                (t.id, t.name, t.kind, t.title_template)
                for t in services.list_templates(session)
            ]
            listings = [
                (f"Item #{p.id}: {p.title}", "Items", p.id)
                for p in services.list_products(session)
            ] + [
                (f"Vehicle #{v.id}: {v.display_title}", "Vehicles", v.id)
                for v in services.list_vehicles(session)
            ]

        header = ctk.CTkFrame(page, fg_color="transparent")
        header.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header, text="Your templates", font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self._primary_button(
            header, "Add template", lambda: self._open_template_form(None), width=150,
        ).grid(row=0, column=1, sticky="e")

        row = 2
        if not templates:
            self._empty_state(page, row, "No templates yet. Add one to get started.")
            row += 1
        for template_id, name, kind, title_template in templates:
            card = self._card(page, row, pady=(0, 10))
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                card, text=name, font=ctk.CTkFont(size=15, weight="bold"),
                text_color=COLORS["text"], anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 2))
            ctk.CTkLabel(
                card,
                text=f"Kind: {kind}   |   Title: {title_template or '—'}",
                font=ctk.CTkFont(size=12), text_color=COLORS["muted"], anchor="w",
                wraplength=620, justify=tk.LEFT,
            ).grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))
            self._secondary_button(
                card, "Edit",
                lambda tid=template_id: self._open_template_form(tid), width=80,
            ).grid(row=0, column=1, rowspan=2, sticky="e", padx=6)
            self._danger_button(
                card, "Delete",
                lambda tid=template_id, n=name: self._delete_template(tid, n),
                width=80,
            ).grid(row=0, column=2, rowspan=2, sticky="e", padx=(6, 14))
            row += 1

        self._section_title(page, row, "Preview")
        row += 1
        card = self._card(page, row)
        if not templates or not listings:
            ctk.CTkLabel(
                card,
                text="Add at least one template and one product or vehicle "
                     "to preview rendered text here.",
                font=ctk.CTkFont(size=13), text_color=COLORS["muted"], anchor="w",
                wraplength=850, justify=tk.LEFT,
            ).pack(fill="x", padx=18, pady=16)
            return
        form = ctk.CTkFrame(card, fg_color="transparent")
        form.pack(fill="x", padx=18, pady=16)
        form.grid_columnconfigure(0, weight=1)
        form.grid_columnconfigure(1, weight=1)
        template_menu = ctk.CTkOptionMenu(
            form, values=[name for _id, name, _k, _t in templates], height=38,
            fg_color=COLORS["white"], button_color=COLORS["navy"],
            button_hover_color=COLORS["teal"], text_color=COLORS["text"],
        )
        template_menu.set(templates[0][1])
        template_menu.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        listing_menu = ctk.CTkOptionMenu(
            form, values=[label for label, _k, _id in listings], height=38,
            fg_color=COLORS["white"], button_color=COLORS["navy"],
            button_hover_color=COLORS["teal"], text_color=COLORS["text"],
        )
        listing_menu.set(listings[0][0])
        listing_menu.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        template_ids = {name: tid for tid, name, _k, _t in templates}
        listing_map = {label: (kind, lid) for label, kind, lid in listings}
        self._primary_button(
            form, "Preview",
            lambda: self._preview_template(
                template_ids[template_menu.get()],
                *listing_map[listing_menu.get()],
            ),
            width=120,
        ).grid(row=0, column=2, sticky="e")
        if self.template_preview:
            ctk.CTkLabel(
                card, text=self.template_preview, font=ctk.CTkFont(size=13),
                text_color=COLORS["text"], anchor="w",
                wraplength=850, justify=tk.LEFT,
            ).pack(fill="x", padx=18, pady=(0, 16))

    def _preview_template(self, template_id: int, kind: str, listing_id: int) -> None:
        try:
            with self._session() as session:
                template = services.get_template(session, template_id)
                listing = (
                    services.get_product(session, listing_id)
                    if kind == "Items"
                    else services.get_vehicle(session, listing_id)
                )
                if template is None or listing is None:
                    raise ValueError("That template or listing no longer exists.")
                title, description = services.render_template(template, listing)
        except Exception as error:
            self._show_error(error)
            return
        self.template_preview = f"Title: {title}\n\nDescription:\n{description}"
        self.show_page("Templates")

    def _open_template_form(self, template_id: int | None) -> None:
        existing = None
        if template_id is not None:
            try:
                with self._session() as session:
                    template = services.get_template(session, template_id)
                    if template is None:
                        raise ValueError("That template no longer exists.")
                    existing = {
                        "name": template.name, "kind": template.kind,
                        "title_template": template.title_template,
                        "description_template": template.description_template,
                    }
            except Exception as error:
                self._show_error(error)
                return
        values = existing or {}
        fields = [
            {"key": "name", "label": "Name *", "kind": "entry",
             "value": values.get("name", "")},
            {"key": "kind", "label": "Kind", "kind": "option",
             "options": ["items", "vehicles", "both"],
             "value": values.get("kind", "both")},
            {"key": "title_template", "label": "Title template", "kind": "entry",
             "value": values.get("title_template", "")},
            {"key": "description_template", "label": "Description template",
             "kind": "text", "value": values.get("description_template", "")},
        ]

        def save(form_values: dict) -> None:
            with self._session() as session:
                if template_id is None:
                    services.create_template(session, data=form_values)
                else:
                    services.update_template(session, template_id, data=form_values)
            self.show_page("Templates")

        self._open_form_dialog(
            f"{'Edit' if template_id else 'Add'} template", fields, save,
            hint="Placeholders — items: {title} {brand} {category} {condition} "
                 "{price} {location}. Vehicles: {year} {make} {model} "
                 "{mileage} {fuel_type} {vehicle_type} {price} {location} "
                 "{title}. Unknown placeholders are left as written.",
        )

    def _delete_template(self, template_id: int, name: str) -> None:
        if not self._confirm(f"Delete template '{name}'?"):
            return
        try:
            with self._session() as session:
                services.delete_template(session, template_id)
        except Exception as error:
            self._show_error(error)
            return
        self.show_page("Templates")

    # ------------------------------------------------------------------
    # Bulk import
    # ------------------------------------------------------------------

    def _render_import(self) -> None:
        page = self._scroll_page(
            "Bulk Import",
            "Bulk Import",
            "Import your existing item and vehicle CSV files into the local "
            "library. Invalid rows are skipped and reported, never guessed.",
        )

        card = self._card(page, 1)
        ctk.CTkLabel(
            card, text="Bundled CSV files", font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 4))
        ctk.CTkLabel(
            card,
            text="Import csvs/items.csv or csvs/vehicles.csv from the app folder.",
            font=ctk.CTkFont(size=12), text_color=COLORS["muted"], anchor="w",
        ).pack(fill="x", padx=18, pady=(0, 12))
        bundled = ctk.CTkFrame(card, fg_color="transparent")
        bundled.pack(fill="x", padx=18, pady=(0, 16))
        self._primary_button(
            bundled, "Import bundled items.csv",
            lambda: self._run_import(CSV_DIRECTORY / "items.csv", "Items"), width=220,
        ).pack(side="left", padx=(0, 10))
        self._primary_button(
            bundled, "Import bundled vehicles.csv",
            lambda: self._run_import(CSV_DIRECTORY / "vehicles.csv", "Vehicles"), width=240,
        ).pack(side="left")

        card = self._card(page, 2)
        ctk.CTkLabel(
            card, text="Custom CSV file", font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 4))
        ctk.CTkLabel(
            card,
            text="Choose whether the file contains items or vehicles, then pick "
                 "the CSV. It must use the same column headers as the bundled files.",
            font=ctk.CTkFont(size=12), text_color=COLORS["muted"], anchor="w",
            wraplength=850, justify=tk.LEFT,
        ).pack(fill="x", padx=18, pady=(0, 12))
        custom = ctk.CTkFrame(card, fg_color="transparent")
        custom.pack(fill="x", padx=18, pady=(0, 16))
        kind_toggle = ctk.CTkSegmentedButton(
            custom, values=["Items", "Vehicles"],
            command=lambda kind: setattr(self, "import_kind", kind),
            fg_color=COLORS["white"], selected_color=COLORS["teal"],
            selected_hover_color=COLORS["teal_hover"],
            unselected_color=COLORS["white"], unselected_hover_color="#EAF0F5",
            text_color=COLORS["text"],
        )
        kind_toggle.set(self.import_kind)
        kind_toggle.pack(side="left", padx=(0, 12))
        self._secondary_button(
            custom, "Choose CSV file…", self._choose_import_file, width=180,
        ).pack(side="left")

        row = 3
        if self.import_result:
            self._section_title(page, row, "Last import result")
            row += 1
            card = self._card(page, row)
            row += 1
            ctk.CTkLabel(
                card, text=self.import_result, font=ctk.CTkFont(size=12),
                text_color=COLORS["text"], anchor="w", justify=tk.LEFT,
                wraplength=900,
            ).pack(fill="x", padx=18, pady=14)

        self._section_title(page, row, "Past imports")
        row += 1
        with self._session() as session:
            batches = [
                (batch.created_at, batch.kind, Path(batch.source_file).name,
                 batch.rows_imported, batch.rows_total, batch.rows_skipped)
                for batch in services.list_import_batches(session)
            ]
        if not batches:
            self._empty_state(page, row, "No imports yet.")
            return
        for created, kind, name, imported, total, skipped in batches:
            card = self._card(page, row, pady=(0, 10))
            row += 1
            ctk.CTkLabel(
                card,
                text=f"{name}  •  {kind}  •  {imported} of {total} imported, "
                     f"{skipped} skipped  •  {self._format_datetime(created)}",
                font=ctk.CTkFont(size=13), text_color=COLORS["text"], anchor="w",
            ).pack(fill="x", padx=18, pady=12)

    def _choose_import_file(self) -> None:
        path = filedialog.askopenfilename(
            parent=self, title="Choose a CSV file",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if path:
            self._run_import(Path(path), self.import_kind)

    def _run_import(self, path: Path, kind: str) -> None:
        try:
            with self._session() as session:
                if kind == "Items":
                    batch = services.import_items_csv(session, path)
                else:
                    batch = services.import_vehicles_csv(session, path)
                result = (
                    f"{path.name}: imported {batch.rows_imported} of "
                    f"{batch.rows_total} row(s); {batch.rows_skipped} skipped."
                )
                if batch.errors:
                    result += "\n\nSkipped rows:\n" + batch.errors
        except Exception as error:
            self._show_error(error)
            return
        self.import_result = result
        self.show_page("Bulk Import")

    # ------------------------------------------------------------------
    # Catalogue export (Facebook Shops / Commerce Manager feed)
    # ------------------------------------------------------------------

    def _render_catalogue(self) -> None:
        page = self._scroll_page(
            "Catalogue Export",
            "Catalogue Export",
            "Generate a product or vehicle feed CSV for Facebook Shops / "
            "Meta Commerce Manager — the official channel. Listora only "
            "creates the file; you upload it yourself in Commerce Manager.",
        )

        with self._session() as session:
            currency_code = services.get_setting(session, "currency_code", "PKR")
            link_base = services.get_setting(session, "catalogue_link_base")
            image_base = services.get_setting(session, "catalogue_image_base")

        card = self._card(page, 1)
        ctk.CTkLabel(
            card, text="Feed settings", font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 4))
        ctk.CTkLabel(
            card,
            text="Meta requires a product link and a publicly reachable image "
                 "URL for every catalogue row. These settings provide both.",
            font=ctk.CTkFont(size=12), text_color=COLORS["muted"], anchor="w",
            wraplength=850, justify=tk.LEFT,
        ).pack(fill="x", padx=18, pady=(0, 6))

        def settings_entry(label: str, hint: str, value: str, width: int | None = None):
            ctk.CTkLabel(
                card, text=label, font=ctk.CTkFont(size=13, weight="bold"),
                text_color=COLORS["text"], anchor="w",
            ).pack(fill="x", padx=18, pady=(10, 2))
            ctk.CTkLabel(
                card, text=hint, font=ctk.CTkFont(size=12),
                text_color=COLORS["muted"], anchor="w",
                wraplength=850, justify=tk.LEFT,
            ).pack(fill="x", padx=18, pady=(0, 6))
            entry = ctk.CTkEntry(
                card, height=40, width=width or 200, fg_color=COLORS["white"],
                border_color=COLORS["border"], text_color=COLORS["text"],
            )
            entry.insert(0, value)
            if width:
                entry.pack(anchor="w", padx=18, pady=(0, 4))
            else:
                entry.pack(fill="x", padx=18, pady=(0, 4))
            return entry

        currency_entry = settings_entry(
            "Currency code",
            "ISO currency code used in feed prices, for example PKR, USD, or GBP.",
            currency_code, width=160,
        )
        link_entry = settings_entry(
            "Product link base URL",
            "Required. Each item's link becomes <base>/LISTORA-P<id> "
            "(vehicles: <base>/LISTORA-V<id>). Use the base URL of your "
            "shop or website product pages.",
            link_base,
        )
        image_entry = settings_entry(
            "Image base URL (optional)",
            "If your photos are hosted online, each image URL becomes "
            "<base>/<file name>. Leave empty if assigned images already "
            "have http(s) paths. Local photo files cannot be used by Meta "
            "until they are hosted at a public URL.",
            image_base,
        )
        self._primary_button(
            card, "Save settings",
            lambda: self._save_catalogue_settings(
                currency_entry, link_entry, image_entry
            ),
            width=160,
        ).pack(anchor="w", padx=18, pady=(12, 16))

        card = self._card(page, 2)
        ctk.CTkLabel(
            card, text="Export feed CSV", font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 4))
        ctk.CTkLabel(
            card,
            text="Exports every non-archived listing. Rows missing a price "
                 "or an image URL are skipped and reported below. Save the "
                 "settings above first — the export uses the saved values.",
            font=ctk.CTkFont(size=12), text_color=COLORS["muted"], anchor="w",
            wraplength=850, justify=tk.LEFT,
        ).pack(fill="x", padx=18, pady=(0, 12))
        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.pack(fill="x", padx=18, pady=(0, 16))
        self._primary_button(
            buttons, "Export items catalogue CSV",
            lambda: self._run_catalogue_export("Items"), width=260,
        ).pack(side="left", padx=(0, 10))
        self._primary_button(
            buttons, "Export vehicles catalogue CSV",
            lambda: self._run_catalogue_export("Vehicles"), width=280,
        ).pack(side="left")

        row = 3
        if self.catalogue_result:
            self._section_title(page, row, "Last export result")
            row += 1
            card = self._card(page, row)
            row += 1
            ctk.CTkLabel(
                card, text=self.catalogue_result, font=ctk.CTkFont(size=12),
                text_color=COLORS["text"], anchor="w", justify=tk.LEFT,
                wraplength=900,
            ).pack(fill="x", padx=18, pady=14)

        card = self._card(page, row)
        ctk.CTkLabel(
            card, text="How to upload", font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 4))
        ctk.CTkLabel(
            card,
            text="1. Open Meta Commerce Manager and select your catalogue.\n"
                 "2. Go to Data sources -> Add items, and choose the CSV "
                 "file you exported here.\n"
                 "3. Review any warnings Meta reports, then publish.\n\n"
                 "Note: every image_link in the feed must be a publicly "
                 "reachable URL. Photos that only exist on this computer "
                 "need hosting first — upload them somewhere public, set "
                 "the image base URL above to that location, and export "
                 "again.",
            font=ctk.CTkFont(size=12), text_color=COLORS["muted"], anchor="w",
            wraplength=850, justify=tk.LEFT,
        ).pack(fill="x", padx=18, pady=(0, 16))

    def _save_catalogue_settings(self, currency_entry, link_entry, image_entry) -> None:
        currency_code = currency_entry.get().strip().upper() or "PKR"
        try:
            with self._session() as session:
                services.set_setting(session, "currency_code", currency_code)
                services.set_setting(
                    session, "catalogue_link_base", link_entry.get().strip()
                )
                services.set_setting(
                    session, "catalogue_image_base", image_entry.get().strip()
                )
        except Exception as error:
            self._show_error(error)
            return
        messagebox.showinfo("Listora", "Catalogue settings saved.", parent=self)
        self.show_page("Catalogue Export")

    def _run_catalogue_export(self, kind: str) -> None:
        default_name = (
            "listora-items-catalogue.csv" if kind == "Items"
            else "listora-vehicles-catalogue.csv"
        )
        path = filedialog.asksaveasfilename(
            parent=self, title=f"Save {kind.lower()} catalogue CSV",
            initialfile=default_name, defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            with self._session() as session:
                if kind == "Items":
                    summary = catalogue.export_items_catalogue(session, path)
                else:
                    summary = catalogue.export_vehicles_catalogue(session, path)
        except Exception as error:
            self._show_error(error)
            return
        result = (
            f"{Path(summary['path']).name}: exported {summary['exported']} "
            f"row(s); {summary['skipped']} skipped."
        )
        if summary["errors"]:
            result += "\n\nSkipped listings:\n" + "\n".join(summary["errors"])
        self.catalogue_result = result
        self.show_page("Catalogue Export")

    # ------------------------------------------------------------------
    # Image library
    # ------------------------------------------------------------------

    def _render_images(self) -> None:
        page = self._scroll_page(
            "Image Library",
            "Image Library",
            "References to photo files on this computer. Originals are never "
            "copied or deleted; missing files are flagged.",
        )

        controls = ctk.CTkFrame(page, fg_color="transparent")
        controls.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        self._primary_button(
            controls, "Add images…", self._add_images, width=160,
        ).pack(side="left")

        with self._session() as session:
            images = []
            for image in services.list_images(session):
                assigned = ""
                if image.product is not None:
                    assigned = f"Product: {image.product.title}"
                elif image.vehicle is not None:
                    assigned = f"Vehicle: {image.vehicle.display_title}"
                images.append({
                    "id": image.id, "name": image.file_name,
                    "path": image.file_path, "exists": image.exists,
                    "assigned": assigned,
                })

        if not images:
            self._empty_state(
                page, 2,
                "No images yet. Add photos from your computer, then assign "
                "them to products or vehicles.",
            )
            return

        for index, image in enumerate(images):
            card = self._card(page, 2 + index, pady=(0, 10))
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                card, text=image["name"], font=ctk.CTkFont(size=15, weight="bold"),
                text_color=COLORS["text"], anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 2))
            detail = image["path"]
            if image["assigned"]:
                detail += f"\n{image['assigned']}"
            ctk.CTkLabel(
                card, text=detail, font=ctk.CTkFont(size=12),
                text_color=COLORS["muted"], anchor="w", wraplength=640, justify=tk.LEFT,
            ).grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))
            ctk.CTkLabel(
                card,
                text="Found" if image["exists"] else "Missing",
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=COLORS["success"] if image["exists"] else COLORS["error"],
                fg_color="#ECFDF5" if image["exists"] else "#FEF2F2",
                corner_radius=8, width=80, height=28,
            ).grid(row=0, column=1, rowspan=2, sticky="e", padx=6)
            self._secondary_button(
                card, "Assign",
                lambda iid=image["id"]: self._open_assign_dialog(iid), width=90,
            ).grid(row=0, column=2, rowspan=2, sticky="e", padx=6)
            self._danger_button(
                card, "Remove",
                lambda iid=image["id"], n=image["name"]: self._remove_image(iid, n),
                width=90,
            ).grid(row=0, column=3, rowspan=2, sticky="e", padx=(6, 14))

    def _add_images(self) -> None:
        paths = filedialog.askopenfilenames(
            parent=self, title="Choose images",
            filetypes=[
                ("Images", "*.jpg *.jpeg *.png *.webp *.gif *.bmp"),
                ("All files", "*.*"),
            ],
        )
        if not paths:
            return
        added, problems = 0, []
        for path in paths:
            try:
                with self._session() as session:
                    services.register_image(session, path)
                added += 1
            except Exception as error:
                problems.append(f"{Path(path).name}: {error}")
        if problems:
            messagebox.showwarning(
                "Listora",
                f"Added {added} image(s).\n\n" + "\n".join(problems),
                parent=self,
            )
        self.show_page("Image Library")

    def _remove_image(self, image_id: int, name: str) -> None:
        if not self._confirm(
            f"Remove '{name}' from the library? The file itself is not deleted."
        ):
            return
        try:
            with self._session() as session:
                services.delete_image(session, image_id)
        except Exception as error:
            self._show_error(error)
            return
        self.show_page("Image Library")

    def _open_assign_dialog(self, image_id: int) -> None:
        with self._session() as session:
            options: dict[str, tuple[str, int | None]] = {"Unassigned": ("none", None)}
            for product in services.list_products(session):
                options[f"Product: {product.title} (#{product.id})"] = ("product", product.id)
            for vehicle in services.list_vehicles(session):
                options[f"Vehicle: {vehicle.display_title} (#{vehicle.id})"] = (
                    "vehicle", vehicle.id,
                )

        dialog = ctk.CTkToplevel(self)
        dialog.title("Assign image")
        dialog.geometry("480x240")
        dialog.configure(fg_color=COLORS["background"])
        dialog.transient(self)
        dialog.grab_set()
        dialog.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            dialog, text="Assign image to…",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 12))
        menu = ctk.CTkOptionMenu(
            dialog, values=list(options), height=40,
            fg_color=COLORS["white"], button_color=COLORS["navy"],
            button_hover_color=COLORS["teal"], text_color=COLORS["text"],
        )
        menu.grid(row=1, column=0, sticky="ew", padx=24)

        buttons = ctk.CTkFrame(dialog, fg_color="transparent")
        buttons.grid(row=2, column=0, sticky="ew", padx=24, pady=20)
        buttons.grid_columnconfigure(0, weight=1)

        def save() -> None:
            kind, target_id = options[menu.get()]
            try:
                with self._session() as session:
                    services.assign_image(
                        session, image_id,
                        product_id=target_id if kind == "product" else None,
                        vehicle_id=target_id if kind == "vehicle" else None,
                    )
            except Exception as error:
                messagebox.showerror("Listora", str(error), parent=dialog)
                return
            dialog.destroy()
            self.show_page("Image Library")

        self._secondary_button(buttons, "Cancel", dialog.destroy, width=110).grid(
            row=0, column=1, sticky="e", padx=(0, 10)
        )
        self._primary_button(buttons, "Save", save, width=130).grid(
            row=0, column=2, sticky="e"
        )

    # ------------------------------------------------------------------
    # Publishing queue (manual checklist)
    # ------------------------------------------------------------------

    def _render_queue(self) -> None:
        page = self._scroll_page(
            "Publishing Queue",
            "Publishing Queue",
            "A manual checklist of listings you plan to post.",
        )
        self._note_card(
            page, 1, "MANUAL CHECKLIST",
            "You post listings yourself on Facebook. This app does not "
            "automate Facebook, log in for you, or post anything — it only "
            "helps you keep track of what still needs posting.",
        )

        with self._session() as session:
            options: dict[str, tuple[str, int]] = {}
            for product in services.list_products(session):
                options[f"Product: {product.title} (#{product.id})"] = ("product", product.id)
            for vehicle in services.list_vehicles(session):
                options[f"Vehicle: {vehicle.display_title} (#{vehicle.id})"] = (
                    "vehicle", vehicle.id,
                )
            pending = [
                (job.id, job.title, job.note, job.created_at)
                for job in services.list_queue(session, status="pending")
            ]
            finished = [
                (job.id, job.title, job.status, job.completed_at)
                for job in services.list_queue(session)
                if job.status != "pending"
            ]

        card = self._card(page, 2)
        ctk.CTkLabel(
            card, text="Add to checklist", font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 10))
        if options:
            form = ctk.CTkFrame(card, fg_color="transparent")
            form.pack(fill="x", padx=18, pady=(0, 16))
            form.grid_columnconfigure(0, weight=1)
            menu = ctk.CTkOptionMenu(
                form, values=list(options), height=40,
                fg_color=COLORS["white"], button_color=COLORS["navy"],
                button_hover_color=COLORS["teal"], text_color=COLORS["text"],
            )
            menu.grid(row=0, column=0, sticky="ew", padx=(0, 10))
            note_entry = ctk.CTkEntry(
                form, placeholder_text="Optional note (e.g. post Friday)",
                height=40, fg_color=COLORS["white"],
                border_color=COLORS["border"], text_color=COLORS["text"],
            )
            note_entry.grid(row=0, column=1, sticky="ew", padx=(0, 10))
            form.grid_columnconfigure(1, weight=1)
            self._primary_button(
                form, "Add to queue",
                lambda: self._add_to_queue(options, menu, note_entry), width=150,
            ).grid(row=0, column=2, sticky="e")
        else:
            ctk.CTkLabel(
                card,
                text="Add a product or vehicle first, then queue it here.",
                font=ctk.CTkFont(size=12), text_color=COLORS["muted"], anchor="w",
            ).pack(fill="x", padx=18, pady=(0, 16))

        row = 3
        self._section_title(page, row, "To post")
        row += 1
        if not pending:
            self._empty_state(page, row, "Nothing waiting. Your checklist is clear.")
            row += 1
        for job_id, title, note, created in pending:
            card = self._card(page, row, pady=(0, 10))
            row += 1
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                card, text=title, font=ctk.CTkFont(size=15, weight="bold"),
                text_color=COLORS["text"], anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 2))
            detail = f"Added {self._format_datetime(created)}"
            if note:
                detail += f"  •  {note}"
            ctk.CTkLabel(
                card, text=detail, font=ctk.CTkFont(size=12),
                text_color=COLORS["muted"], anchor="w",
            ).grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))
            self._primary_button(
                card, "Mark done",
                lambda jid=job_id: self._finish_queue_job(jid, done=True), width=120,
            ).grid(row=0, column=1, rowspan=2, sticky="e", padx=6)
            self._danger_button(
                card, "Cancel",
                lambda jid=job_id: self._finish_queue_job(jid, done=False), width=90,
            ).grid(row=0, column=2, rowspan=2, sticky="e", padx=(6, 14))

        self._section_title(page, row, "Completed / cancelled")
        row += 1
        if not finished:
            self._empty_state(page, row, "Nothing completed or cancelled yet.")
            return
        for _job_id, title, status, completed in finished:
            card = self._card(page, row, pady=(0, 10))
            row += 1
            ctk.CTkLabel(
                card,
                text=f"{title}  •  {status.title()}  •  {self._format_datetime(completed)}",
                font=ctk.CTkFont(size=13), text_color=COLORS["muted"], anchor="w",
            ).pack(fill="x", padx=18, pady=12)

    def _add_to_queue(self, options, menu, note_entry) -> None:
        kind, target_id = options[menu.get()]
        try:
            with self._session() as session:
                services.add_to_queue(
                    session,
                    product_id=target_id if kind == "product" else None,
                    vehicle_id=target_id if kind == "vehicle" else None,
                    note=note_entry.get(),
                )
        except Exception as error:
            self._show_error(error)
            return
        self.show_page("Publishing Queue")

    def _finish_queue_job(self, job_id: int, done: bool) -> None:
        try:
            with self._session() as session:
                if done:
                    services.complete_job(session, job_id)
                else:
                    services.cancel_job(session, job_id)
        except Exception as error:
            self._show_error(error)
            return
        self.show_page("Publishing Queue")

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------

    def _render_history(self) -> None:
        page = self._scroll_page(
            "Publishing History",
            "Publishing History",
            "A local log of what you have done in the app — imports, edits, "
            "and checklist changes.",
        )
        with self._session() as session:
            entries = [
                (entry.created_at, entry.action, entry.detail)
                for entry in services.list_activity(session, limit=100)
            ]
        if not entries:
            self._empty_state(
                page, 1,
                "No activity yet. Actions you take in the app will be recorded here.",
            )
            return
        for index, (created, action, detail) in enumerate(entries):
            card = self._card(page, 1 + index, pady=(0, 10))
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                card, text=detail or action,
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=COLORS["text"], anchor="w", wraplength=850, justify=tk.LEFT,
            ).grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 2))
            ctk.CTkLabel(
                card, text=f"{self._format_datetime(created)}  •  {action}",
                font=ctk.CTkFont(size=11), text_color=COLORS["muted"], anchor="w",
            ).grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))

    # ------------------------------------------------------------------
    # Facebook accounts (labels only)
    # ------------------------------------------------------------------

    def _render_accounts(self) -> None:
        page = self._scroll_page(
            "Facebook Accounts",
            "Facebook Accounts",
            "Labels to remind yourself which account a listing belongs to.",
        )
        self._note_card(
            page, 1, "LABELS ONLY",
            "No passwords or sessions are stored or checked. These are just "
            "names you choose, kept in your local database.",
        )

        card = self._card(page, 2)
        ctk.CTkLabel(
            card, text="Add account label", font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 10))
        form = ctk.CTkFrame(card, fg_color="transparent")
        form.pack(fill="x", padx=18, pady=(0, 16))
        form.grid_columnconfigure(0, weight=1)
        form.grid_columnconfigure(1, weight=1)
        label_entry = ctk.CTkEntry(
            form, placeholder_text="Label (e.g. Main account)", height=40,
            fg_color=COLORS["white"], border_color=COLORS["border"],
            text_color=COLORS["text"],
        )
        label_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        note_entry = ctk.CTkEntry(
            form, placeholder_text="Optional note", height=40,
            fg_color=COLORS["white"], border_color=COLORS["border"],
            text_color=COLORS["text"],
        )
        note_entry.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        self._primary_button(
            form, "Add label",
            lambda: self._add_account_label(label_entry, note_entry), width=130,
        ).grid(row=0, column=2, sticky="e")

        with self._session() as session:
            accounts = [
                (account.id, account.label, account.note)
                for account in services.list_account_labels(session)
            ]
        if not accounts:
            self._empty_state(page, 3, "No account labels yet.")
            return
        for index, (account_id, label, note) in enumerate(accounts):
            card = self._card(page, 3 + index, pady=(0, 10))
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                card, text=label, font=ctk.CTkFont(size=15, weight="bold"),
                text_color=COLORS["text"], anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 2 if note else 12))
            if note:
                ctk.CTkLabel(
                    card, text=note, font=ctk.CTkFont(size=12),
                    text_color=COLORS["muted"], anchor="w",
                ).grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))
            self._danger_button(
                card, "Delete",
                lambda aid=account_id, name=label: self._delete_account_label(aid, name),
                width=90,
            ).grid(row=0, column=1, rowspan=2, sticky="e", padx=(6, 14))

    def _add_account_label(self, label_entry, note_entry) -> None:
        try:
            with self._session() as session:
                services.create_account_label(
                    session, label_entry.get(), note=note_entry.get()
                )
        except Exception as error:
            self._show_error(error)
            return
        self.show_page("Facebook Accounts")

    def _delete_account_label(self, account_id: int, label: str) -> None:
        if not self._confirm(f"Delete account label '{label}'?"):
            return
        try:
            with self._session() as session:
                services.delete_account_label(session, account_id)
        except Exception as error:
            self._show_error(error)
            return
        self.show_page("Facebook Accounts")

    # ------------------------------------------------------------------
    # Groups
    # ------------------------------------------------------------------

    def _render_groups(self) -> None:
        page = self._scroll_page(
            "Groups",
            "Groups",
            "Group names you plan to share listings to. Products and vehicles "
            "can be tagged with groups from their edit form or CSV import.",
        )

        card = self._card(page, 1)
        ctk.CTkLabel(
            card, text="Add group", font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 10))
        form = ctk.CTkFrame(card, fg_color="transparent")
        form.pack(fill="x", padx=18, pady=(0, 16))
        form.grid_columnconfigure(0, weight=1)
        name_entry = ctk.CTkEntry(
            form, placeholder_text="Group name (exact name as on Facebook)",
            height=40, fg_color=COLORS["white"],
            border_color=COLORS["border"], text_color=COLORS["text"],
        )
        name_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        name_entry.bind("<Return>", lambda _e: self._add_group(name_entry))
        self._primary_button(
            form, "Add group", lambda: self._add_group(name_entry), width=130,
        ).grid(row=0, column=1, sticky="e")

        with self._session() as session:
            groups = [
                (group.id, group.name, group.product_count, group.vehicle_count)
                for group in services.list_groups(session)
            ]
        if not groups:
            self._empty_state(
                page, 2,
                "No groups yet. Add one above, or import a CSV with a Groups column.",
            )
            return
        for index, (group_id, name, product_count, vehicle_count) in enumerate(groups):
            card = self._card(page, 2 + index, pady=(0, 10))
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                card, text=name, font=ctk.CTkFont(size=15, weight="bold"),
                text_color=COLORS["text"], anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 2))
            ctk.CTkLabel(
                card,
                text=f"{product_count} product(s)  •  {vehicle_count} vehicle(s)",
                font=ctk.CTkFont(size=12), text_color=COLORS["muted"], anchor="w",
            ).grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))
            self._danger_button(
                card, "Delete",
                lambda gid=group_id, n=name: self._delete_group(gid, n), width=90,
            ).grid(row=0, column=1, rowspan=2, sticky="e", padx=(6, 14))

    def _add_group(self, name_entry) -> None:
        try:
            with self._session() as session:
                services.create_group(session, name_entry.get())
        except Exception as error:
            self._show_error(error)
            return
        self.show_page("Groups")

    def _delete_group(self, group_id: int, name: str) -> None:
        if not self._confirm(
            f"Delete group '{name}'? Listings tagged with it are kept."
        ):
            return
        try:
            with self._session() as session:
                services.delete_group(session, group_id)
        except Exception as error:
            self._show_error(error)
            return
        self.show_page("Groups")

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def _render_settings(self) -> None:
        page = self._scroll_page(
            "Settings",
            "Settings",
            "Local preferences and where your data is stored.",
        )

        card = self._card(page, 1)
        ctk.CTkLabel(
            card, text="Currency symbol", font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 4))
        ctk.CTkLabel(
            card,
            text="Shown before prices in the app (for example $, £, or Rs ).",
            font=ctk.CTkFont(size=12), text_color=COLORS["muted"], anchor="w",
        ).pack(fill="x", padx=18, pady=(0, 10))
        form = ctk.CTkFrame(card, fg_color="transparent")
        form.pack(fill="x", padx=18, pady=(0, 16))
        currency_entry = ctk.CTkEntry(
            form, height=40, width=160, fg_color=COLORS["white"],
            border_color=COLORS["border"], text_color=COLORS["text"],
        )
        currency_entry.insert(0, self.currency_symbol)
        currency_entry.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(
            card, text="Renewal reminder after (days)",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).pack(fill="x", padx=18, pady=(4, 4))
        ctk.CTkLabel(
            card,
            text="Published listings not renewed within this many days appear "
                 "under Renewals due on the Dashboard.",
            font=ctk.CTkFont(size=12), text_color=COLORS["muted"], anchor="w",
            wraplength=850, justify=tk.LEFT,
        ).pack(fill="x", padx=18, pady=(0, 10))
        renewal_form = ctk.CTkFrame(card, fg_color="transparent")
        renewal_form.pack(fill="x", padx=18, pady=(0, 16))
        renewal_entry = ctk.CTkEntry(
            renewal_form, height=40, width=160, fg_color=COLORS["white"],
            border_color=COLORS["border"], text_color=COLORS["text"],
        )
        try:
            with self._session() as session:
                renewal_entry.insert(0, str(services.renewal_days(session)))
        except Exception:
            renewal_entry.insert(0, "7")
        renewal_entry.pack(side="left", padx=(0, 10))
        self._primary_button(
            renewal_form, "Save",
            lambda: self._save_settings(currency_entry, renewal_entry), width=120,
        ).pack(side="left")

        card = self._card(page, 2)
        ctk.CTkLabel(
            card, text="Data storage", font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"], anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 10))
        for label, value in (
            ("Data directory", str(self.data_dir)),
            ("Database file", str(self.db_path)),
        ):
            ctk.CTkLabel(
                card, text=label, font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COLORS["muted"], anchor="w",
            ).pack(fill="x", padx=18, pady=(6, 2))
            entry = ctk.CTkEntry(
                card, height=36, fg_color=COLORS["background"],
                border_color=COLORS["border"], text_color=COLORS["text"],
            )
            entry.insert(0, value)
            entry.configure(state="readonly")
            entry.pack(fill="x", padx=18, pady=(0, 8))
        ctk.CTkLabel(
            card,
            text="Everything is stored locally in this SQLite database. "
                 "Back it up by copying the database file while the app is closed.",
            font=ctk.CTkFont(size=12), text_color=COLORS["muted"], anchor="w",
            wraplength=850, justify=tk.LEFT,
        ).pack(fill="x", padx=18, pady=(4, 16))

    def _save_settings(self, currency_entry, renewal_entry=None) -> None:
        symbol = currency_entry.get().strip() or "$"
        try:
            renewal_days = None
            if renewal_entry is not None:
                renewal_days = services.validate_renewal_days(
                    renewal_entry.get().strip()
                )
            with self._session() as session:
                services.set_setting(session, "currency_symbol", symbol)
                if renewal_days is not None:
                    services.set_setting(session, "renewal_days", str(renewal_days))
        except Exception as error:
            self._show_error(error)
            return
        self.currency_symbol = symbol
        messagebox.showinfo("Listora", "Settings saved.", parent=self)
        self.show_page("Settings")

    # ------------------------------------------------------------------
    # Help
    # ------------------------------------------------------------------

    def _render_help(self) -> None:
        page = self._scroll_page(
            "Help & Documentation",
            "Help & Documentation",
            "How Listora works, and what it deliberately does not do.",
        )
        card = self._card(page, 1)
        help_text = (
            "WORKFLOW\n"
            "1. Add products and vehicles on the Products page, or import your "
            "existing spreadsheets from Bulk Import (items.csv / vehicles.csv "
            "format).\n"
            "2. Tag listings with the Groups you plan to share them to, and "
            "register their photos in the Image Library.\n"
            "3. Add listings you are ready to post to the Publishing Queue. "
            "It is a manual checklist: post each listing yourself on "
            "Facebook, then mark it done here.\n"
            "4. Publishing History keeps a local log of imports, edits, and "
            "checklist changes.\n"
            "5. Use Templates to generate consistent titles and descriptions "
            "with placeholders, and watch Renewals due on the Dashboard for "
            "published listings that need refreshing (you renew them yourself, "
            "then mark them renewed here).\n\n"
            "YOUR DATA\n"
            "Everything is stored locally in a SQLite database in your user "
            "data directory (see Settings for the exact path). Image files "
            "are referenced where they already live — never copied, moved, "
            "or deleted by the app.\n\n"
            "SAFETY BOUNDARIES\n"
            "• The app never posts to Facebook and does not automate a browser.\n"
            "• No Facebook passwords, cookies, or sessions are stored or checked. "
            "Account entries are labels only.\n"
            "• The queue cannot repost, renew, or delete listings for you — "
            "it is only a checklist.\n"
            "• The legacy main.py script is separate from this app and is "
            "never run by it."
        )
        textbox = ctk.CTkTextbox(
            card, height=520, fg_color=COLORS["white"],
            text_color=COLORS["text"], font=ctk.CTkFont(size=13),
            wrap="word",
        )
        textbox.insert("1.0", help_text)
        textbox.configure(state="disabled")
        textbox.pack(fill="both", expand=True, padx=18, pady=16)


if __name__ == "__main__":
    MarketplaceListingManager().mainloop()
