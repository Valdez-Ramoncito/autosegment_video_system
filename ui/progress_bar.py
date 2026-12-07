import flet as ft
from config import COLOR_ACCENT, COLOR_SURFACE

def create_progress_bar() -> ft.ProgressBar:
    bar = ft.ProgressBar(width=400, color=COLOR_ACCENT, bgcolor=COLOR_SURFACE)
    bar.value = 0
    bar.visible = False
    return bar
