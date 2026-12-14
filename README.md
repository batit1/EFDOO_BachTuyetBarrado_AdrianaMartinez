# 🌱 Invernadero inteligente

Aplicación web en Python con **NiceGUI 4.1.0 y SQLite**. Cada persona crea una cuenta y gestiona
exclusivamente su propio huerto: zonas, cultivos, lecturas, alarmas, iluminación y riego.

## Requisitos e instalación

Necesitas Python 3.11 o posterior y acceso a `pip`. No hace falta instalar SQLite por separado.
En Windows puedes hacer doble clic en `iniciar.bat`: crea `.venv`, instala `requirements.txt` y
ejecuta `python app.py`. Desde la terminal, en cualquier plataforma:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Abre <http://localhost:8080>. La base `data/invernadero.db` se crea automáticamente, sin usuarios ni zonas.

### Configuración

| Variable | Valor predeterminado | Uso |
|---|---|---|
| `STORAGE_SECRET` | Clave aleatoria segura en cada arranque | Firma las sesiones. Configura una clave estable de al menos 32 caracteres para conservarlas entre reinicios. |
| `PORT` | `8080` | Puerto HTTP, entre 1 y 65535. |
| `SIM_VELOCIDAD` | `1` | Multiplicador del tiempo ambiental, mayor que 0 y hasta 86400. |
| `MODO_DEMO` | desactivado | `1` habilita el [modo demostración](#modo-demostración). |

Un valor inválido de `PORT` o `SIM_VELOCIDAD` vuelve al predeterminado y queda registrado en
`data/logs/app.log`. El archivo rota al llegar a 1 MB y conserva tres copias. `data/` contiene
información local y queda fuera del ZIP de entrega.

Ejemplo en PowerShell, antes de arrancar:

```powershell
$env:STORAGE_SECRET = 'cambia-esta-frase-por-una-clave-aleatoria-larga'
$env:PORT = '8081'
$env:SIM_VELOCIDAD = '1'
python app.py
```

## Crear tu huerto

1. En **Crear cuenta**, escribe un usuario de 3 a 20 letras ASCII, números o guiones bajos y una
   contraseña de al menos 6 caracteres. Confirma la contraseña; puedes mostrarla u ocultarla.
2. Al registrarte entras directamente en tu huerto vacío. Pulsa **Añade tu primera zona**, elige un
   cultivo del catálogo y escribe un nombre. Puedes crear hasta 6 zonas.
3. En posteriores visitas usa la pestaña **Iniciar sesión**. Enter envía cualquiera de los formularios;
   la validación y los errores aparecen en la misma pantalla. El acceso admite anchos de 360 px.
4. Si aparece una alarma, entra en **Alarmas**, revisa el motivo y pulsa **Reconocer**. Se guardan
   tu usuario y la hora; el aviso se resuelve cuando la lectura vuelve al rango adecuado.

Todos los usuarios tienen las mismas funciones sobre su propio huerto:

- **Panel:** resumen de zonas en rango, alarmas y equipos activos; salud y tendencias de 24 h por zona,
  clima exterior, control MANUAL/AUTO y eliminación con 10 segundos para deshacer.
  Arrastra las zonas para recolocarlas. Ctrl/⌘ + rueda permite ampliar el plano.
- **Histórico:** temperatura, humedad y luz de 1 h, 24 h o 7 d, con zoom y rango ideal; exporta CSV y PDF.
- **Alarmas:** avisos por umbral, fallo o tendencia predictiva. Pasan de AVISO a CRITICA tras 10 min
  activos sin reconocer y se resuelven al recuperarse. La bandeja filtra por estado y severidad.
  Cada alarma nueva llega en cualquier página como una **notificación emergente de móvil**: tarjeta con
  el motivo en lenguaje claro, un consejo y los botones **Reconocer** y **Ver**. Los avisos leves suenan
  con un doble pitido y se cierran solos; las críticas son rojas y pulsan, suenan como una sirena,
  vibran, lanzan una notificación del sistema (también desde el móvil, con service worker) y
  permanecen en todas las páginas hasta reconocerlas. «Silenciar» conserva la tarjeta y quita
  sonido y vibración.
- **Actividad:** bitácora propia con filtros por acción y fechas, páginas y descarga CSV.
- **Programación:** horario de iluminación y horas/duración del riego, guardados por huerto.
- **Automatismos:** ventilación, riego e iluminación con histéresis sobre un ciclo exterior de día/noche
  y eventos meteorológicos espontáneos. Los fallos raros de sensores y actuadores generan alarmas.
  `SIM_VELOCIDAD` acelera el reloj ambiental (por defecto `1`).

El catálogo contiene tomate, lechuga, zanahoria, pimiento, fresa, pepino, berenjena, cebolla,
albahaca, patata y brócoli. Cada zona se equipa según las necesidades del cultivo.
El tour de bienvenida de cuatro pasos se puede saltar y se recuerda por usuario. La interfaz se
adapta a 360 px; las capturas verificadas están en [docs/capturas](docs/capturas/).

![Panel en escritorio](docs/capturas/panel.png)
![Panel en móvil de 360 px](docs/capturas/panel-360.png)
![Bandeja de alarmas](docs/capturas/alarmas.png)
![Histórico](docs/capturas/historial.png)
![Actividad](docs/capturas/actividad.png)

## Modo demostración

Los fallos y los eventos meteorológicos del simulador son raros (un fallo de actuador cada varios
días simulados de media), así que en una exposición corta no llegarían a verse. Con `MODO_DEMO=1`
(o con `iniciar_demo.bat` en Windows) la fachada `InvernaderoDemo` hereda de `Invernadero` y añade:

- **Botón flotante 🧪** con incidentes en una zona propia: ola de calor (la temperatura sube
  1 °C por segundo), avería de la ventilación o ambos a la vez, y **Restablecer**.
  La alarma salta en menos de 10 s.
- **Escalado a 30 s:** una alarma sin reconocer pasa de AVISO a CRITICA a los 30 s en lugar de a los
  10 min.
- **Probar avisos:** comprueba sonido, vibración y notificación antes de empezar.

Cada incidente queda anotado en **Actividad**. Sin `MODO_DEMO` el botón no existe y el comportamiento
es el normal: ninguna pantalla permite alterar lecturas.

```powershell
$env:MODO_DEMO = '1'
python app.py
```

Para ver el aspecto de móvil en el ordenador, abre las herramientas de desarrollo del navegador
(F12) y activa la vista de dispositivo a 360 px. Las notificaciones del sistema requieren
`localhost` o HTTPS y aceptar el permiso del navegador.

## Bases de datos existentes

La migración se ejecuta al abrir la base, es transaccional y puede repetirse sin duplicar datos.
Antes de actualizar una instalación, conserva una copia del SQLite con la aplicación detenida.

- Se eliminan las columnas antiguas `rol` y `huerto` de `usuarios`; cada huerto se identifica por el
  nombre de su propietario. Las cuentas personales conservan su ID y su hash de contraseña.
- Se retiran las antiguas cuentas predefinidas únicamente si aún conservan su contraseña original.
  Si la contraseña había cambiado, la cuenta se conserva como cualquier otra.
- Los nombres retirados quedan reservados en `nombres_retirados`: nadie puede registrarlos y heredar
  sus datos. Sus zonas, lecturas, alarmas y configuración se conservan en SQLite sin acceso desde la UI.
- Las antiguas asignaciones a huertos compartidos dejan de conceder acceso. Cada cuenta conservada
  accede solo al huerto que coincide con su nombre; si no tenía zonas propias, comienza vacío.
- Las sesiones anteriores requieren iniciar sesión de nuevo. No se crean cuentas ni zonas al reiniciar.

## Pruebas

```bash
python -m unittest discover -s tests -t .
```

Cubren autenticación, registro, migraciones SQLite, aislamiento, persistencia, sensores, actuadores,
horarios, alarmas, sesiones, presentación, modo demostración y contenido de los avisos. No modifican la base de la aplicación.
GitHub Actions ejecuta el mismo comando en cada `push` y `pull_request`.

Comprobación opcional con navegador real (Playwright y Edge):

```bash
pip install playwright
python -m tests.comprobar_interfaz
```

Usa una base en memoria y sesiones temporales. Guarda capturas en `docs/capturas/` y resultados en
`dist/validacion-ux/`.

## Preparar el ZIP de entrega

```bash
python tools/empaquetar.py
```

Genera `dist/EFDOO_Nombre.zip` con el código, pruebas, documentación y capturas. Excluye `.git`,
`.venv`, `__pycache__`, `data/`, `dist/` y archivos locales de configuración o bases SQLite.
En una carpeta limpia, extrae el ZIP, instala `requirements.txt` y ejecuta `python app.py`.

## Documentación

- [Arquitectura y POO](docs/ARQUITECTURA.md)
- [Guion de defensa de 5 minutos](docs/DEFENSA.md)
- [Comprobaciones de interfaz](docs/MEJORAS_UX.md)
- [UML en Mermaid e imágenes PNG](docs/uml/)