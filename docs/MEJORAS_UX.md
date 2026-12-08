# Comprobación de experiencia de usuario

Actualizado el 8 de diciembre de 2026 para el modelo de usuario único.

## Comportamiento esperado

- Acceso con pestañas **Iniciar sesión** y **Crear cuenta**, validación en línea,
  contraseña visible/oculta y envío con Enter. El formulario no desborda a 360 px.
- Registro con entrada automática al huerto vacío y acción **Añade tu primera zona**.
- Menú común: Panel, Alarmas, Histórico, Actividad y Programación. Cada persona solo ve su huerto.
- Resumen con zonas en rango, alarmas pendientes y equipos activos; tarjetas con salud de 24 h,
  tendencia y motivo concreto. En 360 px las tarjetas quedan bajo el plano.
- Capacidad visible, creación desactivada al alcanzar el límite y recuperación tras eliminar una zona.
- Plano con teclado, zoom, arrastre y actualización que conserva nodos, foco y animaciones.
- Histórico por zona, variable y periodo, zoom, rango ideal, CSV/PDF y reintento al esperar lecturas.
- Alarmas filtrables por estado y severidad, con reconocimiento y avisos críticos. Actividad paginada
  con filtros y CSV. Programación avisa de cambios sin guardar.
- Tour de cuatro pasos, estados vacíos con acción, skeletons y eliminación reversible durante 10 s.
- Tema claro/oscuro persistente. El acceso no muestra cuentas predefinidas y Alarmas no tiene
  controles para alterar lecturas.

## Validación reproducible

```powershell
python -m unittest discover -s tests -t .
python -m pip install playwright
python -m tests.comprobar_interfaz
# Otro navegador Chromium instalado:
python -m tests.comprobar_interfaz --navegador "RUTA/AL/NAVEGADOR"
```

La prueba de navegador utiliza Edge, SQLite en memoria y sesiones temporales. Empieza sin cuentas,
registra dos personas desde la UI, prueba datos inválidos y duplicados, entrada con contraseña errónea,
visibilidad de contraseña, Enter y aislamiento. También recorre plano, histórico, programación,
control manual, límite de zonas, deshacer y eliminación. Comprueba anchos de 360 px y escritorio,
exportaciones, tema oscuro y errores JavaScript. No modifica la base de la aplicación.

La primera consulta al histórico se sustituye por una respuesta vacía para comprobar el reintento.
Las capturas quedan en `docs/capturas/`; el registro del servidor y el resultado en
`dist/validacion-ux/`.

Para revisar en un dispositivo real: arrastre táctil, zoom, selector nativo de hora, aviso al cerrar
la pestaña, contraste y lector de pantalla. Los cambios desde otra pestaña se validan de nuevo en el
servidor, aunque el formulario se hubiese abierto antes.
