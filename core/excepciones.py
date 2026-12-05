"""Excepciones propias del sistema del invernadero."""


class InvernaderoError(Exception):
    """Excepción base de la que heredan todas las demás."""


class LecturaInvalidaError(InvernaderoError):
    """Una lectura es físicamente imposible (p. ej. humedad del 130 %)."""


class SensorDesconectadoError(InvernaderoError):
    """El sensor no responde."""


class ActuadorAveriadoError(InvernaderoError):
    """El actuador no puede ejecutar la orden."""


class PermisoDenegadoError(InvernaderoError):
    """El usuario no tiene permiso para esta acción."""


class CredencialesInvalidasError(InvernaderoError):
    """Usuario o contraseña incorrectos."""


class BaseDatosError(InvernaderoError):
    """Error al leer o escribir en la base de datos."""


class TransicionAlarmaError(InvernaderoError):
    """Se intentó una transición no permitida en el ciclo de una alarma."""


class HorarioInvalidoError(InvernaderoError):
    """El horario de iluminación indicado no es válido."""
