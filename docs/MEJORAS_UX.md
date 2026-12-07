# Mejoras de experiencia de usuario

Revisión del 7 de diciembre de 2026, sobre `d6da97506f7159ae964802c99066b917525c9fef`.
Antes de editar se leyeron README, ARQUITECTURA y todo `ui/`: los 60 tests originales pasaban.
Prioridad: visibilidad de incidencias y alarmas, prevención de errores, estabilidad del plano,
conexión con el histórico, acceso/móvil y claridad de los mensajes.

| Mejora | Archivo | Funciones |
|---|---|---|
| Resumen de incidencias, zonas afectadas y enlace a alarmas pendientes | `ui/paginas/panel.py`, `ui/presentacion.py` | `panel`, `resumen_huerto` |
| Contador y alta desactivada al alcanzar el límite por huerto o global | `ui/paginas/panel.py`, `core/invernadero.py` | `panel`, `Invernadero.capacidad_zonas` |
| Ayuda plegable y nombres accesibles/tooltips | `ui/paginas/panel.py` | `panel` |
| Mensajes claros por lectura y enlace al histórico | `ui/paginas/panel.py`, `ui/presentacion.py` | `_fila_variable`, `_abrir_detalle`, `estado_variable` |
| SVG escapado, nodos y animaciones persistentes, teclado y movimiento reducido | `ui/plano.py`, `ui/paginas/panel.py` | `_zona_svg`, `_dispositivo`, `preparar_pagina` (JS `sincronizar`, `actualizarPlano`), `panel.refrescar` |
| Login móvil, foco, Enter, cuentas demo, validación y tema persistente | `ui/paginas/login.py`, `ui/marco.py`, `core/invernadero.py` | `login`, `configurar_tema`, `Invernadero.validar_registro` |
| Menú activo, iconos en móvil y título por página | `ui/marco.py`, `ui/paginas/*.py` | `marco`, decoradores `ui.page` |
| Histórico por URL, banda ideal, actualización y reintento sin datos | `ui/paginas/panel.py`, `ui/presentacion.py` | `historial`, `opciones_historial` |
| Alarmas antes de las herramientas de simulación plegadas | `ui/paginas/panel.py` | `alarmas` |
| Horas con selector y etiquetas, eliminación y aviso de cambios sin guardar | `ui/paginas/panel.py` | `programacion` |

## Decisiones

- La UI consulta la fachada; conserva los tipos, permisos y excepciones ya usados por el proyecto.
  No se cambian `auth/`, `db/` ni los automatismos. En la fachada solo se añaden dos consultas pequeñas:
  capacidad de zonas y errores de formato del registro. Las acciones conservan sus validaciones y permisos.
- «Todo en orden» exige ausencia de incidencias **y** de alarmas activas pendientes. Un huerto vacío o
  sin lecturas tiene un mensaje propio. Oscuridad fuera de horario y ajustes automáticos respetan el estado
  que devuelve el negocio. Reconocer una alarma no equivale a normalizar una lectura.
- El plano actualiza atributos y textos conservando nodos con claves estables. El foco, zoom, arrastre y
  animaciones se mantienen durante las actualizaciones. Los nombres completos quedan en el detalle y
  en el título accesible; los largos se abrevian en el plano.
- El histórico valida la zona del enlace contra el huerto de la sesión. Si el ID no está disponible,
  avisa y permite consultar las zonas propias. Reintenta cada 2 segundos solo mientras espera lecturas;
  una vez hay datos, se actualiza con el botón para conservar el zoom mientras se consulta.
- Las horas se ordenan y no se duplican. Una hora seleccionada debe añadirse o vaciarse antes de guardar.
  Iluminación y riego mantienen avisos independientes: guardar uno no oculta cambios pendientes del otro.
  La salida usa además el aviso nativo `beforeunload`, sujeto al comportamiento del navegador.
- Se mantiene `nicegui==4.1.0`; las APIs se comprobaron en el código de esa versión instalado localmente.
  La banda de la gráfica usa las opciones de estilo de [Apache ECharts](https://echarts.apache.org/handbook/en/concepts/style/).

## Validación reproducible

En el entorno virtual con `requirements.txt` instalado:

```powershell
python -m unittest discover -s tests -t .
```

71 tests: los 60 originales y 11 nuevos sobre fachada, textos de estado, resumen, gráfico y SVG.
La prueba opcional del navegador necesita Playwright y Edge (o una ruta de Chrome/Chromium):

```powershell
python -m pip install playwright
python -m tests.comprobar_interfaz
# Alternativa: python -m tests.comprobar_interfaz --navegador "RUTA/AL/NAVEGADOR"
```

Se ejecutó la aplicación real en Edge sin ventana, en escritorio y con viewport móvil de 375 px:
login, registro, roles, navegación, histórico, alarmas, alta/baja, programación y continuidad de las
animaciones. La primera consulta al histórico se simula vacía para comprobar el reintento automático.
La prueba usa SQLite en memoria y sesiones temporales. Las capturas, el registro y el
resultado se escriben en `dist/validacion-ux/`. Playwright es una herramienta opcional de comprobación,
no una dependencia de ejecución añadida a la aplicación.

Para revisar en un dispositivo real: arrastre táctil, zoom, selector nativo de hora, aviso al cerrar
la pestaña, contraste en modo oscuro y navegación con lector de pantalla. También conviene comprobar
dos pestañas abiertas cuando otra persona elimina una zona o completa el cupo mientras un formulario
está abierto; el servidor sigue validando esas acciones.

## Rama y revisión por la compañera

Los cambios están aplicados y sin commit. Desde este directorio:

```powershell
git switch -c mejora/experiencia-usuario
git diff --check
python -m unittest discover -s tests -t .
git add README.md core/invernadero.py ui/ tests/ docs/
git diff --cached --stat
git commit -m "Mejora la experiencia de usuario del invernadero"
git push -u origin mejora/experiencia-usuario
```

En GitHub, abrir **Compare & pull request**, elegir como base la rama del equipo, explicar los cambios
y las pruebas, y seleccionar a la compañera en **Reviewers**. Ella puede abrir **Files changed**, comentar
líneas y enviar **Approve** o **Request changes**. Incorporar sus observaciones en la misma rama y hacer
`git push`; fusionar después de su revisión y de que pasen los checks.

El `.patch` se aplica a una copia limpia de la revisión base indicada arriba mediante
`git apply --check mejoras_ux.patch` y `git apply mejoras_ux.patch`. En este directorio ya está aplicado.
El ZIP contiene todo el código, requisitos, tests y documentación; excluye `.git`, `.venv`, cachés,
sesiones y bases de datos locales. Al ejecutar se crean de nuevo los datos de demostración.
