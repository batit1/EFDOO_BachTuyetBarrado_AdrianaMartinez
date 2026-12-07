# 🌱 Invernadero inteligente (EFDOO — Desarrollo Orientado a Objetos)

Aplicación web en Python para crear y supervisar tu propio huerto o invernadero inteligente: cualquier persona
se registra, **elige qué plantar** de un catálogo de 11 cultivos y el sistema simula y controla temperatura,
humedad y luz de cada zona. Interfaz con **NiceGUI**, datos en **SQLite**.

## Cómo ejecutarla

```bash
python3 -m venv .venv
source .venv/bin/activate          # En Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Abre <http://localhost:8080>. La base de datos (`data/invernadero.db`) se crea sola la primera vez.

## Tu propio huerto

1. En la pantalla de inicio pulsa **Crear cuenta** (usuario de 3 a 20 caracteres y contraseña de mínimo 6).
2. Tu huerto empieza vacío. Pulsa **Añadir zona**, elige el cultivo (tomate, lechuga, zanahoria, pimiento, fresa,
   pepino, berenjena, cebolla, albahaca, patata o brócoli) y ponle nombre. Hasta 6 zonas por huerto.
3. Cada zona trae sensores de temperatura, humedad y luz y ventilación, riego e iluminación automáticos con los
   rangos ideales de su cultivo. Para quitarla: abre la zona y pulsa **Eliminar zona**.

Cada usuario ve y gestiona **solo su huerto**: sus zonas, lecturas, alarmas, horario de luz y riego programado.
Todo se guarda en SQLite y sigue ahí al reiniciar.

## Cuentas de prueba

| Usuario     | Contraseña     | Rol           | Puede                                                              |
|-------------|----------------|---------------|--------------------------------------------------------------------|
| `admin`     | `admin123`     | Administrador | Todo en su huerto de demostración (5 zonas): simular, forzar riego, reconocer alarmas, horario, añadir y mover zonas |
| `operario`  | `operario123`  | Operario      | Trabaja en el huerto de `admin`: ver, reconocer alarmas y forzar riego |
| `visitante` | `visitante123` | Visitante     | Solo ver el huerto de `admin`                                      |

Las cuentas que se crean con **Crear cuenta** son administradoras de su propio huerto.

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

0. (Opcional) Pulsa **Crear cuenta**, regístrate y añade una zona eligiendo un cultivo: aparece al instante en el plano.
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
autenticación, registro, catálogo de cultivos y aislamiento entre huertos. Usan una base de datos en memoria y un reloj simulado.

## Documentación

- [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md): resumen de arquitectura, pilares de la POO, patrones y concurrencia.
- [`docs/MEJORAS_UX.md`](docs/MEJORAS_UX.md): mejoras de interfaz, pruebas y pasos para revisar los cambios en un Pull Request.
- [`docs/uml/`](docs/uml): diagramas UML (clases, secuencia y arquitectura) en `.png` y su código fuente Mermaid `.mmd`.
