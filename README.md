# 🌱 Invernadero inteligente

## Cómo ejecutarlo

**Requisito:** Python 3.11 o posterior con `pip`.

1. Descomprime el ZIP y abre una terminal de PowerShell en la carpeta que contiene `app.py`.
2. Ejecuta uno de estos comandos:

   ```powershell
   .\iniciar_demo.bat
   ```

   Para iniciar la aplicación en modo normal, usa `.\iniciar.bat`. En Windows, los scripts preparan el entorno e instalan las dependencias.

3. Abre <http://localhost:8080>. Pulsa **Crear cuenta** y luego **Añade tu primera zona** para empezar.

En **Linux o macOS**, ejecuta:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Para activar el modo demostración en Linux o macOS, usa `MODO_DEMO=1 python app.py`.

## Qué probar en la demo

- Crea una zona y elige un cultivo del catálogo.
- Pulsa el botón **🧪** y simula una ola de calor o un fallo de ventilación. El aviso aparece en pantalla y se vuelve crítico si pasan 30 segundos sin reconocerlo.
- Pulsa **Reconocer** en el aviso y usa **Restablecer** en el panel de demostración para normalizar la zona.
- Para ver la interfaz móvil desde el ordenador, pulsa **F12** y activa la vista de dispositivo a **360 px**.

## Qué hace la aplicación

Aplicación web en **Python, NiceGUI 4.1.0 y SQLite**. Cada cuenta gestiona su propio huerto, con hasta seis zonas. El panel muestra las lecturas de temperatura, humedad y luz, permite programar el riego y la iluminación y registra las alarmas y la actividad. El histórico se puede exportar a CSV y PDF.

La base de datos se crea automáticamente al arrancar. La primera vez, el huerto está vacío.

## Pruebas y documentación

Con las dependencias instaladas, ejecuta las pruebas desde la carpeta del proyecto:

```bash
python -m unittest discover -s tests -t .
```

- [Arquitectura y programación orientada a objetos](docs/ARQUITECTURA.md)
- [Diagramas UML](docs/uml/)
- [Capturas de escritorio y móvil](docs/capturas/)
- [Guion de defensa](docs/DEFENSA.md)