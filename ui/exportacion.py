"""Exportaciones de presentación sin acceso al negocio ni dependencias nuevas."""
import csv
import io


def csv_exportar(cabeceras, filas) -> bytes:
    salida = io.StringIO(newline="")
    escritor = csv.writer(salida)
    escritor.writerow(cabeceras)
    for fila in filas:
        escritor.writerow([_celda(valor) for valor in fila])
    return salida.getvalue().encode("utf-8-sig")


def _celda(valor):
    if isinstance(valor, (int, float)):
        return valor
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto.lstrip().startswith(("=", "+", "-", "@")) else texto


def pdf_historial(titulo: str, periodo: str, lecturas: list, rango: tuple) -> bytes:
    """Informe PDF vectorial de una página: serie, rango y resumen de lecturas."""
    valores = [float(f["valor"]) for f in lecturas]
    def texto(x, y, contenido, tamano=11):
        dato = str(contenido).encode("cp1252", "replace").decode("cp1252")
        dato = dato.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        return f"BT /F1 {tamano} Tf {x} {y} Td ({dato}) Tj ET\n"

    comandos = "0.10 0.19 0.16 rg\n" + texto(42, 790, titulo, 18)
    comandos += "0.30 0.37 0.33 rg\n" + texto(42, 767, periodo)
    comandos += "0.06 0.39 0.27 rg\n" + texto(42, 744,
        f"Rango ideal: {rango[0]:g} - {rango[1]:g} | Muestras representadas: {len(valores)}")
    if valores:
        comandos += texto(42, 721,
            f"Mínimo: {min(valores):.1f} | Máximo: {max(valores):.1f} | Último: {valores[-1]:.1f}")
        bajo, alto = min(min(valores), rango[0]), max(max(valores), rango[1])
        amplitud = max(1, alto - bajo)
        def y(valor): return 490 + (valor - bajo) * 170 / amplitud
        comandos += f"0.85 0.94 0.87 rg 42 {y(rango[0]):.1f} 510 {max(1,y(rango[1])-y(rango[0])):.1f} re f\n"
        comandos += "0.08 0.40 0.28 RG 1.8 w\n"
        for i, valor in enumerate(valores):
            x = 42 + i * 510 / max(1, len(valores) - 1)
            comandos += f"{x:.1f} {y(valor):.1f} {'m' if i == 0 else 'l'}\n"
        comandos += "S\n"
        comandos += "0.30 0.37 0.33 rg\n" + texto(42, 468, "Últimas lecturas del periodo", 12)
        for i, fila in enumerate(lecturas[-20:]):
            comandos += texto(42, 448 - i * 18,
                f"{fila['ts'].replace('T', ' ')[:19]}    {fila['valor']:.2f}", 10)
    else:
        comandos += texto(42, 690, "Aún no hay lecturas para este periodo.")
    comandos += "0.45 0.50 0.47 rg\n" + texto(42, 45, "Invernadero · informe generado desde el histórico", 9)
    contenido = comandos.encode("cp1252", "replace")
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length " + str(len(contenido)).encode() + b" >>\nstream\n" + contenido + b"endstream",
    ]
    salida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    posiciones = [0]
    for numero, objeto in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida.extend(f"{numero} 0 obj\n".encode() + objeto + b"\nendobj\n")
    inicio = len(salida)
    salida.extend(f"xref\n0 {len(objetos)+1}\n0000000000 65535 f \n".encode())
    for posicion in posiciones[1:]:
        salida.extend(f"{posicion:010d} 00000 n \n".encode())
    salida.extend(f"trailer\n<< /Size {len(objetos)+1} /Root 1 0 R >>\nstartxref\n{inicio}\n%%EOF".encode())
    return bytes(salida)
