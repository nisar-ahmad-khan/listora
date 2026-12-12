from pathlib import Path
import csv
import tkinter as tk

import customtkinter as ctk

from marketplace_manager.dashboard_data import load_legacy_csv_summary


APP_ROOT = Path(__file__).resolve().parent
CSV_DIRECTORY = APP_ROOT / "csvs"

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
    "Bulk Import",
    "Image Library",
    "Publishing Queue",
    "Publishing History",
    "Facebook Accounts",
    "Groups",
    "Settings",
    "Help & Documentation",
)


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
            text="v0.1.0  |  Phase 2",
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

        if page == "Dashboard":
            self._render_dashboard()
        else:
            self._render_planned_page(page)

    def _render_dashboard(self) -> None:
        page = ctk.CTkScrollableFrame(
            self.content,
            fg_color="transparent",
            scrollbar_button_color=COLORS["border"],
        )
        page.grid(row=0, column=0, sticky="nsew", padx=28, pady=24)
        for column in range(4):
            page.grid_columnconfigure(column, weight=1)

        header = ctk.CTkFrame(page, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 22))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header,
            text="Workspace  /  Dashboard",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["muted"],
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header,
            text="Your listings at a glance",
            font=ctk.CTkFont(size=27, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(7, 3))
        ctk.CTkLabel(
            header,
            text="A local overview of your existing item and vehicle CSV files.",
            font=ctk.CTkFont(size=13),
            text_color=COLORS["muted"],
            anchor="w",
        ).grid(row=2, column=0, sticky="w")
        ctk.CTkButton(
            header,
            text="Refresh",
            width=100,
            height=36,
            fg_color=COLORS["white"],
            hover_color="#EAF0F5",
            text_color=COLORS["navy"],
            border_width=1,
            border_color=COLORS["border"],
            command=lambda: self.show_page("Dashboard"),
        ).grid(row=1, column=3, sticky="e")

        try:
            summary = load_legacy_csv_summary(CSV_DIRECTORY)
        except (OSError, UnicodeError, csv.Error) as error:
            self._render_csv_error(page, error)
            return

        metrics = (
            ("CSV LISTING ROWS", str(summary.listing_rows), "Across both legacy files", COLORS["teal"]),
            ("ITEM ROWS", str(summary.item_rows), "From items.csv", COLORS["navy"]),
            ("VEHICLE ROWS", str(summary.vehicle_rows), "From vehicles.csv", COLORS["navy"]),
            ("GROUP REFERENCES", str(summary.group_count), "Unique names in CSV rows", COLORS["navy"]),
        )
        for column, metric in enumerate(metrics):
            self._metric_card(page, column, metric)

        page.grid_columnconfigure(0, weight=1, uniform="panels")
        page.grid_columnconfigure(1, weight=1, uniform="panels")
        self._information_panel(
            page,
            row=2,
            column=0,
            column_span=2,
            title="Recent activity",
            eyebrow="ACTIVITY",
            message="No application activity has been recorded yet.",
            detail="Import history and publishing history will appear here after those features are implemented.",
        )
        self._information_panel(
            page,
            row=2,
            column=2,
            column_span=2,
            title="Publishing queue",
            eyebrow="UP NEXT",
            message="Queue management is not available in this phase.",
            detail="This dashboard does not start, schedule, or retry browser automation.",
        )

        security = ctk.CTkFrame(
            page,
            fg_color="#FFF8EB",
            border_color="#F3D6A4",
            border_width=1,
            corner_radius=12,
        )
        security.grid(row=3, column=0, columnspan=4, sticky="ew", pady=(16, 0))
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
            text="The app has not inspected or validated a browser session.",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).grid(row=1, column=0, sticky="w", padx=18, pady=(0, 14))

        actions = ctk.CTkFrame(page, fg_color="transparent")
        actions.grid(row=4, column=0, columnspan=4, sticky="ew", pady=(24, 4))
        for column, (label, destination) in enumerate(
            (
                ("Products", "Products"),
                ("Import CSV / Excel", "Bulk Import"),
                ("Manage images", "Image Library"),
                ("Review queue", "Publishing Queue"),
            )
        ):
            ctk.CTkButton(
                actions,
                text=label,
                height=38,
                fg_color=COLORS["teal"] if column == 0 else COLORS["white"],
                hover_color=COLORS["teal_hover"] if column == 0 else "#EAF0F5",
                text_color=COLORS["white"] if column == 0 else COLORS["navy"],
                border_width=0 if column == 0 else 1,
                border_color=COLORS["border"],
                command=lambda selected=destination: self.show_page(selected),
            ).grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 10, 0))
            actions.grid_columnconfigure(column, weight=1)

    def _metric_card(
        self,
        parent: ctk.CTkFrame,
        column: int,
        metric: tuple[str, str, str, str],
    ) -> None:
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
            card,
            text=title,
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=COLORS["muted"],
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=16, pady=(15, 5))
        ctk.CTkLabel(
            card,
            text=value,
            font=ctk.CTkFont(size=27, weight="bold"),
            text_color=accent,
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=16)
        ctk.CTkLabel(
            card,
            text=detail,
            font=ctk.CTkFont(size=11),
            text_color=COLORS["muted"],
            anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=16, pady=(2, 15))

    def _information_panel(
        self,
        parent: ctk.CTkFrame,
        row: int,
        column: int,
        column_span: int,
        title: str,
        eyebrow: str,
        message: str,
        detail: str,
    ) -> None:
        panel = ctk.CTkFrame(
            parent,
            fg_color=COLORS["white"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=12,
        )
        panel.grid(
            row=row,
            column=column,
            columnspan=column_span,
            sticky="nsew",
            padx=(0 if column == 0 else 12, 0),
        )
        panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            panel,
            text=eyebrow,
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=COLORS["teal"],
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 3))
        ctk.CTkLabel(
            panel,
            text=title,
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 10))
        ctk.CTkLabel(
            panel,
            text=message,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
            wraplength=420,
        ).grid(row=2, column=0, sticky="ew", padx=18)
        ctk.CTkLabel(
            panel,
            text=detail,
            font=ctk.CTkFont(size=12),
            text_color=COLORS["muted"],
            anchor="w",
            justify=tk.LEFT,
            wraplength=420,
        ).grid(row=3, column=0, sticky="ew", padx=18, pady=(4, 16))

    def _render_csv_error(self, parent: ctk.CTkFrame, error: Exception) -> None:
        error_panel = ctk.CTkFrame(
            parent,
            fg_color="#FEF2F2",
            border_color="#FECACA",
            border_width=1,
            corner_radius=12,
        )
        error_panel.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(0, 16))
        ctk.CTkLabel(
            error_panel,
            text="Dashboard data could not be loaded",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=COLORS["error"],
            anchor="w",
        ).pack(fill="x", padx=18, pady=(14, 4))
        ctk.CTkLabel(
            error_panel,
            text=f"Check that both CSV files are readable in the csvs folder. Details: {error}",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["text"],
            anchor="w",
            justify=tk.LEFT,
            wraplength=800,
        ).pack(fill="x", padx=18, pady=(0, 14))

    def _render_planned_page(self, page_name: str) -> None:
        panel = ctk.CTkFrame(self.content, fg_color="transparent")
        panel.grid(row=0, column=0, sticky="nsew", padx=42, pady=38)
        panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            panel,
            text=f"Workspace  /  {page_name}",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["muted"],
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            panel,
            text=page_name,
            font=ctk.CTkFont(size=28, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(8, 18))

        empty_state = ctk.CTkFrame(
            panel,
            fg_color=COLORS["white"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=14,
        )
        empty_state.grid(row=2, column=0, sticky="ew")
        ctk.CTkLabel(
            empty_state,
            text="This workspace is planned for a later phase.",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"],
        ).pack(padx=28, pady=(30, 8))
        ctk.CTkLabel(
            empty_state,
            text="No changes, imports, account checks, or publishing actions are performed here yet.",
            font=ctk.CTkFont(size=13),
            text_color=COLORS["muted"],
            wraplength=600,
        ).pack(padx=28, pady=(0, 30))


if __name__ == "__main__":
    MarketplaceListingManager().mainloop()
