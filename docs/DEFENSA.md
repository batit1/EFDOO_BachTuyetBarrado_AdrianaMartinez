# Defensa del proyecto · 5 minutos

Seis diapositivas. Lleva abierto el proyecto, la terminal y un navegador en `/login`.
Para la demostración usa una instalación sin cuentas ni zonas (`data/` no forma parte del ZIP).

| Tiempo | Diapositiva | Qué decir y mostrar |
|---|---|---|
| 0:00–0:35 | 1. Problema | «Un invernadero necesita vigilar condiciones variables sin depender de una persona delante de la pantalla». Mostrar un panel con zonas y una alarma con motivo concreto. Cada cuenta tiene su propio huerto. |
| 0:35–1:20 | 2. Arquitectura | Mostrar `docs/uml/5_arquitectura.png`: NiceGUI → fachada `Invernadero` → dominio POO → repositorio SQLite. La UI nunca accede directamente a la base. El simulador corre en un hilo; el reloj y la semilla se pueden inyectar. |
| 1:20–2:10 | 3. Pilares POO | Señalar el código de abajo. Explicar abstracción y herencia en sensores/actuadores, polimorfismo al leer o actuar, encapsulamiento mediante métodos y locks. Citar Facade, Builder, Observer y State. |
| 2:10–3:35 | 4. Demo en vivo | En **Crear cuenta**, registrar un usuario nuevo. Mostrar «Añade tu primera zona», elegir cultivo y nombre, guardar. Abrir la zona, enseñar lecturas y salud 24 h; entrar en Alarmas y explicar **Reconocer**. Si no surge una alarma durante la demo, usar una captura: los eventos meteorológicos y fallos son espontáneos. |
| 3:35–4:25 | 5. Tests y concurrencia | Ejecutar `python -m unittest discover -s tests -t .`. Indicar que los tests usan SQLite en memoria y relojes/semillas deterministas; comprueban aislamiento, migraciones, alarmas y concurrencia. `RLock` serializa ciclo y órdenes; el log rotativo recoge errores. |
| 4:25–5:00 | 6. Mejoras futuras | Proponer sensores físicos por MQTT, copias de seguridad y métricas de energía. Cerrar mostrando el ZIP instalable sin datos privados y las capturas de escritorio y 360 px. |

## Fragmentos para la diapositiva POO

```python
# core/invernadero.py: Builder; cada método devuelve el mismo constructor.
ConstructorZona(id_zona, nombre, huerto).cultivo(perfil).equipamiento_estandar().construir()

# core/simulador.py: encapsulamiento de los cambios compartidos.
with self._candado:
    self._zonas[zona.id] = zona
```

`Sensor` y `Actuador` definen interfaces comunes; sus subclases implementan las operaciones de cada
dispositivo. La fachada `Invernadero` mantiene el aislamiento por usuario y evita que NiceGUI dependa
de la implementación de SQLite o del simulador. Las alarmas cambian de estado mediante objetos
`Activa`, `Reconocida` y `Resuelta`.

## Ensayo rápido

1. Comprobar que `iniciar.bat` o `python app.py` abre el puerto indicado y que no hay una cuenta previa.
2. Tener preparada una captura de [Alarmas](capturas/alarmas.png) para la parte no determinista.
3. Ensayar el registro y la primera zona una vez; usar otra base limpia para la exposición real.
