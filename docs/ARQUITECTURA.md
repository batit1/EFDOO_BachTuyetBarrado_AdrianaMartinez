# Resumen de arquitectura

## 1. Visión general

Aplicación web en capas. La interfaz nunca toca sensores, hilos ni base de datos: solo habla con una fachada.

![Arquitectura](uml/5_arquitectura.png)

| Capa | Carpeta | Responsabilidad |
|------|---------|-----------------|
| Presentación | `ui/` | Páginas NiceGUI, plano SVG interactivo, sesión del usuario |
| Negocio | `core/`, `auth/` | Zonas, sensores, actuadores, alarmas, horario, usuarios y permisos |
| Datos | `db/` | Acceso a SQLite (tablas `usuarios`, `zonas`, `lecturas`, `alarmas`, `eventos`, `configuracion`) |

Punto de entrada: `app.py` (`python app.py`). Dependencias: `requirements.txt`.

## 2. Pilares de la programación orientada a objetos

| Pilar | Dónde se ve |
|-------|-------------|
| **Abstracción** | `Sensor`, `Actuador`, `Usuario` y `EstadoAlarma` son clases abstractas (`ABC`): definen *qué* hace cada familia sin decir *cómo*. |
| **Herencia** | `SensorTemperatura`, `SensorHumedad` y `SensorLuz` heredan de `Sensor`; `Ventilacion`, `Riego` e `Iluminacion` de `Actuador`; `Administrador`, `Operario` y `Visitante` de `Usuario`; todas las excepciones de `InvernaderoError`. |
| **Polimorfismo** | `Zona.aplicar_automatismos()` trata a todos los actuadores igual y llama a `debe_activarse()`, `debe_apagarse()` y `efecto()`, que cada subclase implementa a su manera. `Usuario.puede()` depende del `permisos()` de cada rol. |
| **Encapsulamiento** | Atributos privados (`_valor`, `_estado`, `_horario`…) con acceso por propiedades de solo lectura. El estado de un actuador solo cambia con `encender()`, `apagar()`, `averiar()`… |

## 3. Diagramas UML

**Sensores, actuadores y zonas**

![Dispositivos](uml/1_dispositivos.png)

**Sistema: fachada, simulador, alarmas, horario y datos**

![Sistema](uml/2_sistema.png)

**Usuarios, alarmas (patrón State) y excepciones**

![Usuarios y alarmas](uml/3_usuarios_alarmas.png)

**Secuencia de la demo: baja la luz → se enciende la iluminación → queda en el histórico**

![Secuencia](uml/4_secuencia_demo.png)

## 4. Patrones de diseño

| Patrón | Clase | Para qué |
|--------|-------|----------|
| Singleton | `Repositorio` | Una única conexión a SQLite compartida por toda la aplicación |
| Builder | `ConstructorZona` | Monta cada zona paso a paso (cultivo, sensores, actuadores) |
| Facade | `Invernadero` | Punto de entrada único para la interfaz |
| Observer | `BusEventos` | Quien produce un evento no conoce a quien lo consume |
| State | `Alarma` + `Activa` / `Reconocida` / `Resuelta` | Ciclo de vida de una alarma |
| Factory | `crear_usuario()` | Crea la subclase de `Usuario` adecuada según el rol |

## 5. Concurrencia (hilos)

Esquema **productor–consumidor** en `Simulador`:

- Un **hilo por sensor** (productores) genera lecturas y las deja en una `queue.Queue`.
- Un **único hilo consumidor** guarda en SQLite, aplica los automatismos de la zona y evalúa las alarmas.

Así solo un hilo escribe en la base de datos y solo uno cambia el estado de las zonas. Además, `Repositorio`
protege cada operación con un `Lock`, `GestorAlarmas` usa un `RLock` y `GestorHorario` un `Lock`.

## 6. Gestión de excepciones

Jerarquía propia bajo `InvernaderoError`: `LecturaInvalidaError` (lectura fuera del rango físico),
`ActuadorAveriadoError`, `PermisoDenegadoError`, `CredencialesInvalidasError`, `BaseDatosError`,
`TransicionAlarmaError`, `HorarioInvalidoError`, `RegistroInvalidoError`, `CultivoDesconocidoError`,
`ZonaNoEncontradaError` y `HuertoError`. La interfaz las captura y muestra un aviso al usuario;
un error en un sensor o en un observador no detiene al resto del sistema.

## 7. Alarmas con feedback del usuario

Una alarma nace **Activa** cuando una variable sale de rango y no se cierra sola: espera a que un usuario con
permiso la **reconozca**. Pasa a **Resuelta** cuando, además, la condición ha terminado. Todo queda registrado
en SQLite (quién la reconoció y cuándo).

## 8. Seguridad y roles

Contraseñas con PBKDF2-SHA256 y sal aleatoria (nunca en texto plano). Cada acción sensible comprueba el
permiso del usuario en el servidor (`usuario.exigir(...)`), no solo en la interfaz.

## 9. Luz e iluminación

- `SensorLuz` simula la luz natural según la hora real; la lámpara (`Iluminacion`) suma 12.000 lux al instante.
- La iluminación solo funciona dentro del **horario** configurado por el administrador (guardado en la tabla
  `configuracion`). Fuera de horario la oscuridad es esperada y no genera alarma.
- Dentro del horario, «Luz baja» solo alarma si la lámpara no puede remediarlo (averiada, ausente o sin efecto
  tras unos segundos).
- El margen de apagado (13.000 lux) es mayor que la potencia de la lámpara para evitar que parpadee.
- **Riego programado:** `ProgramaRiego` guarda en SQLite las horas del día y la duración; `Zona` lo consulta
  en cada ciclo y fuerza el riego una sola vez por hora y zona. Mientras se riega, la humedad alta es esperada
  y no genera alarma.
- **Avisos:** el marco de la interfaz muestra el número de alarmas pendientes y un aviso emergente al aparecer
  una nueva, a la espera del feedback del usuario.

## 10. Registro de usuarios y huertos propios

- Cualquier persona puede **registrarse** (`ServicioAuth.registrar`): la contraseña se guarda con PBKDF2 y sal, y la
  cuenta nueva es administradora de su propio **huerto**, que empieza vacío.
- Cada `Usuario` tiene un atributo `huerto`. La fachada `Invernadero` filtra por él todas las consultas y
  comprueba en el servidor que la zona sobre la que se actúa pertenece al usuario (`ZonaNoEncontradaError` si no).
- Las zonas se guardan en la tabla `zonas` (id, huerto, nombre, cultivo) y se reconstruyen al arrancar.
- **Catálogo de cultivos** (`core/cultivo.py`): 11 `PerfilCultivo` con rangos ideales, icono y color. Añadir un
  cultivo es añadir una línea; la zona se monta con `ConstructorZona` (Builder) a partir del perfil.
- `Simulador` admite altas y bajas de zonas **con la simulación en marcha**: arranca los hilos de los sensores de
  la zona nueva y detiene los de la eliminada, sin dejar lecturas huérfanas (un `RLock` protege el cambio).
- El horario de iluminación y el programa de riego se guardan por huerto.

## 11. Pruebas automáticas

La carpeta `tests/` contiene 71 tests con `unittest` (`python -m unittest discover -s tests -t .`). Los tests de negocio
usan una base de datos SQLite en memoria y un reloj simulado, así que son rápidos y repetibles. Comprueban la
histeresis de los actuadores, el horario (incluido el que cruza la medianoche), el riego programado, el ciclo
de vida de las alarmas, los permisos por rol y el repositorio. Las pruebas de presentación comprueban
los resúmenes, mensajes de estado, rango del gráfico y SVG. La comprobación opcional en navegador
se describe en [`MEJORAS_UX.md`](MEJORAS_UX.md).
