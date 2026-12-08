"""Excepciones propias del sistema del invernadero."""


class InvernaderoError(Exception):
    """Excepción base de la que heredan todas las demás."""


class LecturaInvalidaError(InvernaderoError):
    """Una lectura es físicamente imposible (p. ej. humedad del 130 %)."""


class SensorDesconectadoError(InvernaderoError):
    """El sensor no responde."""


class ActuadorAveriadoError(InvernaderoError):
    """El actuador no puede ejecutar la orden."""


class CredencialesInvalidasError(InvernaderoError):
    """Usuario o contraseña incorrectos."""


class BaseDatosError(InvernaderoError):
    """Error al leer o escribir en la base de datos."""


class TransicionAlarmaError(InvernaderoError):
    """Se intentó una transición no permitida en el ciclo de una alarma."""


class HorarioInvalidoError(InvernaderoError):
    """El horario de iluminación indicado no es válido."""


class RegistroInvalidoError(InvernaderoError):
    """Los datos para crear la cuenta no son válidos (o el usuario ya existe)."""


class CultivoDesconocidoError(InvernaderoError):
    """El cultivo elegido no está en el catálogo."""


class ZonaNoEncontradaError(InvernaderoError):
    """La zona no existe o no pertenece al huerto del usuario."""


class HuertoError(InvernaderoError):
    """No se puede completar la operación sobre el huerto (p. ej. límite de zonas)."""


class ConfiguracionInvalidaError(InvernaderoError):
    """Parámetro de funcionamiento inválido."""


class ActuadorNoEncontradoError(InvernaderoError):
    """El actuador no pertenece a la zona indicada."""
