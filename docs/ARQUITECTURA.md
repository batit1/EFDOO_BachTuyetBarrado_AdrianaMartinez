# Arquitectura

## Capas

![Arquitectura](uml/5_arquitectura.png)

| Capa | Archivos | Responsabilidad |
|---|---|---|
| Presentación | `ui/` | Páginas NiceGUI, formularios, sesión y plano SVG |
| Fachada | `core/invernadero.py` | Única entrada de la UI al negocio; identidad y aislamiento |
| Negocio | `core/`, `auth/` | Zonas, dispositivos, alarmas, programas e identidad |
| Persistencia | `db/repositorio.py` | SQLite, migración y sincronización de operaciones |

`app.py` arranca el motor y registra su parada. La UI utiliza exclusivamente `Invernadero` para acceder
al negocio; no construye usuarios ni consulta servicios de autenticación o repositorios directamente.
`configuracion.py` valida `STORAGE_SECRET`, `PORT` y `SIM_VELOCIDAD`; si no se proporciona un secreto
genera uno aleatorio seguro. `registro.py` instala un `RotatingFileHandler` en `data/logs/app.log`
(1 MB y tres copias). NiceGUI muestra errores de página y de acción con mensajes legibles; el detalle
técnico queda en el log. El bucle del simulador registra un fallo y continúa en el siguiente ciclo.
Los módulos de presentación reciben diccionarios y capturan las excepciones propias del dominio.
`/actividad` consulta `eventos` mediante la fachada con filtros y paginación; Histórico solicita
series por periodo y exporta CSV/PDF desde `ui/exportacion.py`. El panel obtiene indicadores de 24 h
por zona. Los índices por fecha en `lecturas` y `eventos` se crean también en bases existentes.
La eliminación con deshacer se programa en `ui/eliminacion.py` y solo llama a la fachada cuando
vence el plazo; el tour se recuerda por usuario en `app.storage.user`.

## POO y patrones

| Pilar | Aplicación |
|---|---|
| Abstracción | `Sensor`, `Actuador` y `EstadoAlarma` son clases abstractas |
| Herencia | Familias de sensores, actuadores, estados y excepciones |
| Polimorfismo | Cada dispositivo implementa lectura/efecto; cada estado decide las transiciones |
| Encapsulamiento | Propiedades de solo lectura y métodos que controlan los cambios de estado |

`Usuario` es una clase concreta con un nombre y un huerto derivado de ese nombre. No tiene subclases
de roles ni listas de permisos. La POO se conserva en las entidades y servicios del dominio.

| Patrón | Uso |
|---|---|
| Facade | `Invernadero` coordina consultas y acciones de la UI |
| Builder | `ConstructorZona` construye dispositivos según el perfil del cultivo |
| Singleton | `Repositorio` comparte una conexión SQLite protegida por un candado |
| Observer | `BusEventos` comunica lecturas, cambios de dispositivos y alarmas |
| State | `Activa`, `Reconocida` y `Resuelta` implementan el ciclo de `Alarma` |

![Dispositivos](uml/1_dispositivos.png)

![Sistema](uml/2_sistema.png)

![Identidad y alarmas](uml/3_usuarios_alarmas.png)

## Autenticación y aislamiento

Las contraseñas usan PBKDF2-SHA256, 100.000 iteraciones y una sal aleatoria de 16 bytes. La verificación
compara hashes con `hmac.compare_digest`. Los usuarios se normalizan a minúsculas; el registro valida
formato y longitud, y SQLite impone la unicidad dentro de la operación de creación.

La pantalla `/login` tiene **Iniciar sesión** y **Crear cuenta**: validación en línea, Enter para enviar,
controles de visibilidad de contraseña y mensajes de error. El registro inicia sesión y abre un huerto
vacío con la acción **Añade tu primera zona**.

`ui/sesion.py` guarda solamente `usuario_v2` en el almacenamiento de usuario del servidor de NiceGUI.
La fachada resuelve ese nombre contra las cuentas actuales en cada página. No acepta el `rol` ni el
`huerto` de sesiones anteriores; estas deben autenticarse de nuevo. Cerrar sesión elimina la identidad
y conserva la preferencia visual del tema.

Todas las consultas públicas del huerto reciben `Usuario`: instantánea, alarmas, capacidad, posiciones,
horario, riego, lecturas, nombre de zona y eventos. Las acciones sobre una zona comprueban su pertenencia;
reconocer alarmas limita los IDs a las zonas propias. Los horarios y programas se resuelven desde
`usuario.huerto`. Los eventos visibles se filtran por usuario. El borrado de configuración usa igualdad
exacta, evitando que `pos_z1` afecte a `pos_z10`.

## Persistencia y migración

Tablas: `usuarios` (id, nombre, hash), `nombres_retirados`, `zonas`, `lecturas`, `alarmas`,
`modos_actuadores`, `configuracion` y `eventos`. La apertura no siembra cuentas ni zonas.

Al detectar `rol` o `huerto` en la tabla antigua, el repositorio reconstruye `usuarios` en una transacción
explícita, conservando IDs y hashes. Admite también la versión sin columna `huerto`. Un fallo revierte
toda la reconstrucción; el siguiente arranque puede volver a intentarlo.

Las cuentas predefinidas con credenciales originales se retiran y sus nombres se reservan. Las cuentas
con contraseña modificada se conservan. No se borran zonas, lecturas, alarmas, eventos ni configuraciones;
los datos de cuentas retiradas quedan sin acceso en la UI. Tampoco se permite registrar un nombre que
ya identifique un huerto sin cuenta, para evitar apropiarse de sus datos. Las antiguas asignaciones
compartidas se descartan: solo se accede a las zonas cuyo propietario coincide con el nombre de usuario.

La migración añade `severidad` y `tipo` a las alarmas antiguas con valores `AVISO` y `UMBRAL`,
y crea `modos_actuadores` sin alterar las filas existentes. `GestorAlarmas` recupera las alarmas
abiertas al arrancar y las reconcilia con la siguiente lectura. Una orden manual vigente se restaura;
si ya caducó, vuelve a AUTO y queda auditada.

## Sensores, concurrencia y automatismos

`Simulador` ejecuta un ciclo en un hilo de trabajo: actualiza clima y fallos, obtiene una lectura por
sensor, vigila dispositivos, aplica automatismos, comprueba umbrales, predice tendencias y escala
alarmas. Un `RLock` serializa el ciclo con altas, bajas, órdenes e instantáneas; los dispositivos,
`Repositorio`, `GestorAlarmas`, `GestorHorario` y `ProgramaRiego` también protegen sus estados.
El reloj y la semilla aleatoria son inyectables. `SIM_VELOCIDAD` multiplica el tiempo del modelo
(valor predeterminado 1); duraciones, plazos y eventos se miden en ese tiempo. La UI escribe siempre
a través de `Invernadero`.

`ClimaExterior` comparte un ciclo de 24 horas: temperatura mayor hacia las 15:00, humedad inversa,
sol entre las 07:00 y las 19:00. Los eventos surgen por tiempos de espera aleatorios, duran un
intervalo y entran/salen gradualmente. Sus parámetros son orientativos, no un pronóstico local:

| Evento | Espera media | Duración | Efecto máximo exterior |
|---|---:|---:|---|
| Ola de calor | 30 días | 12–72 h | +10 °C, −18 puntos de humedad; algo más de luz |
| Helada | 45 días | 2–8 h | −20 °C, +8 puntos de humedad; empieza de noche |
| Nublado | 12 h | 0,5–6 h | −3 °C, +10 puntos de humedad, 25 % de la luz |
| Ventolera | 48 h | 10 min–2 h | +10 m/s de viento, −2 °C, −12 puntos de humedad |

Cada perfil de cultivo convierte ese exterior en temperatura, humedad y luz propias de su zona:
respuesta térmica, pérdida de humedad por viento y escala de luz distintas. Las lecturas se relajan
hacia esas condiciones; ventilación, riego e iluminación las corrigen. El ruido de los sensores usa
generadores independientes derivados de la semilla para repetir escenarios en pruebas.

- Cada cultivo aporta rangos ideales e histéresis; el catálogo contiene 11 perfiles.
- Ventilación y riego responden a temperatura y humedad. Cada actuador admite AUTO o MANUAL con
  orden de encendido/apagado y duración de 1 minuto a 24 horas desde la UI. MANUAL tiene prioridad
  sobre el automatismo y caduca a AUTO; cada cambio registra usuario y detalle en `eventos`.
  Los programas de riego actúan una vez por hora y zona cuando el actuador está en AUTO.
- La iluminación funciona solo dentro del horario del propietario. La oscuridad exterior a ese horario
  es esperada para las alarmas. La lámpara aporta 12.000 lux y la histéresis evita encendidos
  intermitentes; una orden MANUAL tiene prioridad también aquí.

El planificador provoca fallos transitorios poco frecuentes: espera media de 30 días por sensor
(2–15 min de caída) y 90 días por actuador (5–30 min de avería). Un sensor desconectado deja de
enviar; el vigilante crea `FALLO` tras 60 s sin datos. Un actuador averiado crea `FALLO` de inmediato
y deja de actuar. Al recuperarse, las alarmas correspondientes se resuelven solas.

`GestorAlarmas` distingue `UMBRAL`, `FALLO` y `PREDICTIVA`. Una regresión lineal usa al menos cinco
lecturas de los últimos 30 min, separadas por un tramo de al menos 2 min, y avisa si prevé cruzar el
rango en menos de 15 min; descarta series ruidosas o interrumpidas. Toda alarma nace `AVISO` y pasa
a `CRITICA` tras 10 min activa sin reconocer. El reconocimiento es opcional: cuando cesa la condición,
`Activa` o `Reconocida` pasan a `Resuelta`. Si había reconocimiento, `reconocida_por` y
`ts_reconocida` permanecen en SQLite; si no, siguen nulos. El panel muestra ambas severidades.

## Secuencia de uso

![Registro, zona y lecturas](uml/4_secuencia_huerto.png)

## Pruebas

`python -m unittest discover -s tests -t .` verifica negocio, presentación, sesiones y migraciones.
Las pruebas usan SQLite en memoria o archivos temporales; comprueban conservación de datos,
idempotencia, retirada de credenciales predefinidas, aislamiento entre cuentas, clima con reloj y
semilla inyectados, fallos, escalado, predicción y caducidad de MANUAL.
La prueba opcional `python -m tests.comprobar_interfaz` recorre la aplicación real con Playwright,
incluido el acceso a 360 px. Véase [MEJORAS_UX.md](MEJORAS_UX.md).
