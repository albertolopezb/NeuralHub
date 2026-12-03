"""Respuestas del agente empresario con verificación contra la ficha (sin llamadas extra al modelo).

El modelo devuelve la respuesta dividida en oraciones; cada una trae su tipo y, si afirma algo del negocio, la cita
literal de la ficha que la respalda. Aquí, en Python, se descarta toda oración que no se pueda comprobar:
cita que no está en la ficha, cifra que no aparece en la ficha ni en la pregunta, o palabras que la ficha no usa.
"""

import re
import unicodedata

PALABRAS_NUMERO = {"un", "uno", "una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once", "doce",
                   "quince", "veinte", "treinta", "cuarenta", "cincuenta", "cien", "ciento", "mil", "millon", "millones"}
VACIAS = {"que", "para", "con", "como", "pero", "porque", "esto", "esta", "este", "estos", "estas", "nuestro", "nuestra", "nuestros",
          "nuestras", "tiene", "tienen", "hemos", "estamos", "somos", "sobre", "entre", "desde", "hasta", "cada", "tambien", "ademas",
          "solo", "muy", "mas", "aun", "todo", "todos", "toda", "todas", "ahora", "parte", "hacer", "puede", "pueden", "sido", "hace",
          "cuando", "donde", "cual", "cuales", "quien", "ellos", "ellas", "algo", "otra", "otro", "otras", "otros", "mismo", "misma",
          "tanto", "tenemos", "estan", "esta", "estar", "siendo", "hacia", "desde", "bien", "asi", "dato", "datos", "forma", "manera",
          "mejor", "gran", "muchos", "muchas", "poco", "cada", "sin", "una", "uno", "unos", "unas", "del", "los", "las", "por"}
RESPALDO = "Ese dato todavía no lo tengo medido; lo averiguaría y se los compartiría."
MIN_CITA = 12
MIN_TERRENO = {"dato_de_la_ficha": 0.6, "argumento": 0.6, "como_averiguarlo": 0.4}


def normaliza(t: str) -> str:
    t = unicodedata.normalize("NFD", t or "")
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t.lower()).strip()


def cifras(t: str) -> set:
    """Cifras escritas con dígitos (sin comas ni signo de %) y con palabras (seis, mil, millones...)."""
    n = normaliza(t)
    digs = {re.sub(r"[,.]", "", m) for m in re.findall(r"\d[\d,.]*\d|\d", n)}
    palabras = {w for w in re.findall(r"[a-z]+", n) if w in PALABRAS_NUMERO}
    return digs | palabras


def raices(t: str) -> set:
    return {w[:5] for w in re.findall(r"[a-z0-9]{4,}", normaliza(t)) if w not in VACIAS}


def terreno(oracion: str, referencia: str) -> float:
    """Fracción de las palabras con contenido de la oración que la ficha o la pregunta también usan."""
    r = raices(oracion)
    return 1.0 if not r else len(r & raices(referencia)) / len(r)


def revisar(oraciones, ficha: str, contexto: str = ""):
    """Devuelve (texto_final, descartadas). `oraciones`: lista de objetos con texto, tipo y cita."""
    base = f"{ficha}\n{contexto}"
    permitidas = cifras(base)
    nficha = normaliza(ficha)
    ok, mal = [], []
    for o in oraciones:
        t = (o.texto or "").strip()
        if not t:
            continue
        razon = None
        extra = cifras(t) - permitidas
        if o.tipo == "dato_de_la_ficha":
            cita = normaliza(o.cita or "")
            if len(cita) < MIN_CITA or cita not in nficha:
                razon = "la cita no está en la ficha"
        if razon is None and extra:
            razon = "cifras que no están en la ficha: " + ", ".join(sorted(extra))
        if razon is None and o.tipo in MIN_TERRENO and terreno(t, base) < MIN_TERRENO[o.tipo]:
            razon = "usa palabras que la ficha no respalda"
        (mal if razon else ok).append((t, razon) if razon else t)
    texto = " ".join(ok).strip() or RESPALDO
    return texto, mal
