"""Textos y opciones de presentación, sin acceso al negocio ni a la base de datos."""


def estado_variable(zona: dict, variable: str) -> tuple[str, str, str]:
    """Texto, icono y color; las incidencias las decide la fachada, no la UI."""
    valor, _ = zona["lecturas"][variable]
    minimo, maximo = zona["rangos"][variable]
    if valor is None:
        return "Esperando lectura", "hourglass_empty", "grey"
    if minimo <= valor <= maximo:
        return "En rango", "check_circle", "green"
    if variable == "luz" and valor < minimo and not zona["en_horario"]:
        return "Oscuridad esperada · fuera de horario", "dark_mode", "grey"
    incidencia = f"{variable.capitalize()} {'alta' if valor > maximo else 'baja'}"
    if incidencia not in zona["estado"]:
        return "Fuera de rango · ajuste automático", "autorenew", "grey"
    return ("Demasiado alta" if valor > maximo else "Demasiado baja", "warning", "red")


def resumen_huerto(zonas: list, alarmas: list) -> dict:
    """Distingue incidencias actuales y alarmas que aún esperan reconocimiento."""
    pendientes = [a for a in alarmas if a["estado"] == "Activa"]
    afectadas = {a["zona_id"] for a in pendientes}
    afectadas.update(z["id"] for z in zonas if z["estado"] != "Normal")
    nombres = [z["nombre"] for z in zonas if z["id"] in afectadas]
    esperando = any(valor is None for z in zonas for valor, _ in z["lecturas"].values())
    if afectadas:
        titulo = "Requiere atención"
        detalle = "Zonas: " + ", ".join(nombres)
    elif not zonas:
        titulo, detalle = "Tu huerto está listo para empezar", "Añade tu primera zona."
    elif esperando:
        titulo, detalle = "Esperando lecturas", "El resumen se actualizará automáticamente."
    else:
        titulo, detalle = "Todo en orden", "Sin incidencias actuales ni alarmas pendientes."
    return {"titulo": titulo, "detalle": detalle, "pendientes": len(pendientes),
            "atencion": bool(afectadas)}


def opciones_historial(lecturas: list, variable: str, unidad: str, rango: tuple) -> dict:
    """Opciones ECharts con el rango ideal siempre incluido en el eje vertical."""
    minimo, maximo = rango
    valores = [fila["valor"] for fila in lecturas]
    bajo, alto = min([minimo, *valores]), max([maximo, *valores])
    margen = max((alto - bajo) * 0.1, 1)
    return {
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 65, "right": 25, "bottom": 75, "top": 45},
        "xAxis": {"type": "category", "data": [f["ts"].replace("T", " ") for f in lecturas]},
        "yAxis": {"type": "value", "name": unidad, "min": bajo - margen, "max": alto + margen},
        "dataZoom": [{"type": "inside"}, {"type": "slider"}],
        "series": [{
            "type": "line", "name": variable, "data": valores,
            "itemStyle": {"color": "#2e7d32"},
            "markArea": {
                "silent": True, "itemStyle": {"color": "rgba(76, 175, 80, 0.18)"},
                "data": [[{"name": "Rango ideal", "yAxis": minimo}, {"yAxis": maximo}]],
            },
        }],
    }
