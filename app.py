from nicegui import ui

ui.label('Invernadero funcionando 🌱')

if __name__ in {"__main__", "__mp_main__"}:
    ui.run(title='Invernadero', port=8080)