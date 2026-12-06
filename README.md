# 🌱 Invernadero inteligente (EFDOO — Desarrollo Orientado a Objetos)

Aplicación web en Python para supervisar y controlar un invernadero con cinco zonas de cultivo
(tomates, lechugas, zanahorias, pimientos y fresas). Interfaz con **NiceGUI**, datos en **SQLite**.

## Cómo ejecutarla

```bash
python3 -m venv .venv
source .venv/bin/activate          # En Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Abre <http://localhost:8080>. La base de datos (`data/invernadero.db`) se crea sola la primera vez.

## Cuentas de prueba

| Usuario     | Contraseña     | Rol           | Puede                                                              |
|-------------|----------------|---------------|--------------------------------------------------------------------|
| `admin`     | `admin123`     | Administrador | Todo: simular, forzar riego, reconocer alarmas, horario, mover zonas |
| `operario`  | `operario123`  | Operario      | Ver, reconocer alarmas y forzar riego                              |
| `visitante` | `visitante123` | Visitante     | Solo ver                                                           |

## Qué hace

- **Panel (plano):** plano rectangular del invernadero con cada zona en tiempo real (temperatura, humedad,
  luz, ventilación, riego e iluminación). Pulsa una zona para ver su detalle. Ctrl/⌘ + rueda = zoom;
  arrastra el fondo para mover el plano. El administrador puede arrastrar las zonas y la posición se guarda.
- **Automatismos:** ventilación (calor), riego (sequedad) e iluminación (falta de luz, solo dentro del horario),
  con histéresis para que no parpadeen.
- **Histórico:** gráfica con zoom de las lecturas guardadas en SQLite (temperatura, humedad y luz).
- **Alarmas:** se generan al salir de rango y **esperan el feedback del usuario** (Activa → Reconocida → Resuelta).
- **Programación (administrador):** horario de iluminación y **riego programado** (horas fijas y duración),
  guardados en SQLite. Fuera del horario de iluminación la oscuridad es normal y no genera alarma.
- **Avisos:** un contador rojo en el menú indica las alarmas pendientes y aparece un aviso emergente en
  cualquier página cuando salta una nueva.
- **Simulación (administrador, en Alarmas):** provoca lecturas anómalas para probar alarmas y automatismos.

## Demo sugerida (2 minutos)

1. Entra como `admin`; abre el plano y pulsa una zona.
2. En **Alarmas**, elige zona + «Temperatura» → *Simular prueba*: sube el calor, arranca la ventilación y salta la alarma.
3. Elige «Luz» → *Simular prueba*: baja la luz, se enciende la iluminación y la lectura queda en **Histórico → Luz**.
4. Entra como `operario`, reconoce la alarma (feedback del usuario) y comprueba que `visitante` no puede.
5. En **Programación** cambia el horario de iluminación o pon un riego a la hora siguiente y mira cómo el sistema
   lo respeta. Arrastra una zona y recarga: se queda.

## Tests automáticos

```bash
python -m unittest discover -s tests -t . -v
```

Cubren sensores, actuadores (histéresis), horario, programa de riego, alarmas (patrón State), roles,
autenticación y repositorio. Usan una base de datos en memoria y un reloj simulado.

## Documentación

- [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md): resumen de arquitectura, pilares de la POO, patrones y concurrencia.
- [`docs/uml/`](docs/uml): diagramas UML (clases, secuencia y arquitectura) en `.png` y su código fuente Mermaid `.mmd`.
