import flet as ft
from config import APP_NAME
from ui.main_view import MainView

def main(page: ft.Page):
    page.title = APP_NAME
    page.theme_mode = ft.ThemeMode.LIGHT
    page.window.width = 1100
    page.window.height = 720
    page.window.min_width = 900
    page.window.min_height = 600
    page.padding = 0

    view = MainView(page)
    page.add(view.build())

if __name__ == "__main__":
    ft.run(main)
