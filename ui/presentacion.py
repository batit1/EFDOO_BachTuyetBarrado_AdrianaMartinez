"""Textos y opciones de presentación, sin acceso al negocio ni a la base de datos."""

from html import escape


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


def motivo_alerta(zona: dict, alarmas: list | None = None) -> str:
    """Explica el primer desvío con su lectura y límite; evita alertar por la noche esperada."""
    for variable, (valor, unidad) in zona["lecturas"].items():
        if valor is None:
            return f"Sin lectura de {variable}"
        minimo, maximo = zona["rangos"][variable]
        if variable == "luz" and valor < minimo and not zona["en_horario"]:
            continue
        if valor < minimo or valor > maximo:
            sentido = "baja" if valor < minimo else "alta"
            borde = f"mín. {minimo:g}" if valor < minimo else f"máx. {maximo:g}"
            return f"{variable.capitalize()} {sentido} · {valor:g} {unidad} · {borde} {unidad}"
    propias = [a for a in (alarmas or []) if a["zona_id"] == zona["id"] and a["estado"] != "Resuelta"]
    return propias[0]["descripcion"] if propias else "Todas las variables en rango"


def minigrafica(lecturas: list, rango: tuple, nombre: str) -> str:
    """SVG compacto y accesible; sin librerías de gráficos adicionales."""
    valores = [float(f["valor"]) for f in lecturas]
    if not valores:
        return '<span class="texto-secundario">Esperando datos para la tendencia</span>'
    bajo, alto = min(min(valores), rango[0]), max(max(valores), rango[1])
    amplitud = max(1, alto - bajo)
    trazado = valores if len(valores) > 1 else [valores[0], valores[0]]
    puntos = " ".join(
        f"{8 + i * 224 / (len(trazado) - 1):.1f},{64 - (v - bajo) * 52 / amplitud:.1f}"
        for i, v in enumerate(trazado))
    ultimo_y = 64 - (valores[-1] - bajo) * 52 / amplitud
    y_max = 64 - (rango[1] - bajo) * 52 / amplitud
    y_min = 64 - (rango[0] - bajo) * 52 / amplitud
    etiqueta = escape(f"Tendencia de temperatura de {nombre} en 24 horas", quote=True)
    return (f'<svg viewBox="0 0 240 72" role="img" aria-label="{etiqueta}" '
            'preserveAspectRatio="none" class="mini-grafica">'
            f'<rect x="0" y="{y_max:.1f}" width="240" height="{max(1,y_min-y_max):.1f}" '
            'fill="#d8eee0"/><polyline points="' + puntos + '" fill="none" '
            'stroke="#176244" stroke-width="2.5" stroke-linecap="round" '
            'stroke-linejoin="round"/>'
            f'<circle cx="232" cy="{ultimo_y:.1f}" r="3.5" fill="#176244"/></svg>')


def opciones_historial(lecturas: list, variable: str, unidad: str, rango: tuple,
                       oscuro: bool = False) -> dict:
    """Opciones ECharts con el rango ideal siempre incluido en el eje vertical."""
    minimo, maximo = rango
    valores = [fila["valor"] for fila in lecturas]
    bajo, alto = min([minimo, *valores]), max([maximo, *valores])
    margen = max((alto - bajo) * 0.1, 1)
    tinta = "#d8e6db" if oscuro else "#37474f"
    return {
        "textStyle": {"color": tinta},
        "tooltip": {"trigger": "axis", "backgroundColor": "#182923" if oscuro else "#ffffff",
                    "textStyle": {"color": tinta}},
        "grid": {"left": 65, "right": 25, "bottom": 75, "top": 45},
        "xAxis": {"type": "category", "data": [f["ts"].replace("T", " ")[:16] for f in lecturas],
                  "axisLabel": {"color": tinta}},
        "yAxis": {"type": "value", "name": unidad, "min": bajo - margen, "max": alto + margen,
                  "axisLabel": {"color": tinta}},
        "dataZoom": [{"type": "inside"}, {"type": "slider"}],
        "series": [{
            "type": "line", "name": variable, "data": valores,
            "showSymbol": True, "symbolSize": 8,
            "itemStyle": {"color": "#9bdfaf" if oscuro else "#176244"},
            "lineStyle": {"width": 2.5},
            "markArea": {
                "silent": True, "itemStyle": {"color": "rgba(76, 175, 80, 0.3)" if oscuro
                                               else "rgba(76, 175, 80, 0.18)"},
                "data": [[{"name": "Rango ideal", "yAxis": minimo}, {"yAxis": maximo}]],
            },
        }],
    }
