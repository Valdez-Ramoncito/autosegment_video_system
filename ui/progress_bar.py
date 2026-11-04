import flet as ft

def create_progress_bar() -> ft.ProgressBar:
    bar = ft.ProgressBar(width=400, color="#1a1a2e", bgcolor="#e0e0e0")
    bar.value = 0
    bar.visible = False
    return bar
