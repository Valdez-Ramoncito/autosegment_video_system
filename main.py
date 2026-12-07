import flet as ft
from config import APP_NAME, COLOR_BG, COLOR_ACCENT, COLOR_TEXT, COLOR_SURFACE
from ui.main_view import MainView

def main(page: ft.Page):
    page.title = APP_NAME
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = COLOR_BG
    page.window.width = 1100
    page.window.height = 720
    page.window.min_width = 900
    page.window.min_height = 600
    page.padding = 0

    page.theme = ft.Theme(
        color_scheme_seed=COLOR_ACCENT,
        color_scheme=ft.ColorScheme(
            primary=COLOR_ACCENT,
            on_primary=COLOR_TEXT,
            surface=COLOR_SURFACE,
            on_surface=COLOR_TEXT,
        )
    )

    view = MainView(page)
    page.add(view.build())

if __name__ == "__main__":
    ft.run(main)
