"""Mide cuánto inventa el agente empresario: afirmaciones que su ficha no respalda.

Toma las 45 preguntas de las sesiones de prueba (5 pitches × 9 preguntas, `sesiones/prueba/P*_s1.json`) y hace que el
agente empresario conteste cada una con la conversación que había hasta ese momento. Después un juez (modelo con
temperatura 0) revisa cada respuesta contra la ficha y lista las afirmaciones que no están respaldadas.

  python verificar_agente.py antes     # instrucciones anteriores (texto libre, solo se le pide no inventar)
  python verificar_agente.py despues   # respuesta por oraciones con cita y verificación en Python

Escribe resultados_agente_<condicion>.json. No es una medida perfecta (el juez es otro modelo), por eso el detalle
guarda cada respuesta y cada afirmación marcada.
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from neuralhub import esquemas as E
from neuralhub.fundamentar import cifras, normaliza
from neuralhub.grafo import TIPOS_CONVERSACION, nombre
from neuralhub.llm import LLM
from neuralhub.pitch import Pitch, ficha

BASE = Path(__file__).parent

# Instrucciones y prompt que usaba el agente antes de este cambio (se conservan para medir la línea base).
SISTEMA_ANTES = ("Eres el fundador que presenta su negocio ante un panel de inversionistas. Respondes en español de México, "
                 "con seguridad. NUNCA inventes cifras, fechas ni hechos: usa solo lo que está en tu ficha. Tampoco calcules indicadores que "
                 "tu ficha no trae (costo de adquisición, flujo, margen neto, retención): por ejemplo, dividir el gasto mensual entre los "
                 "usuarios NO es el costo de adquisición. Si el dato no está en tu ficha, "
                 "responde que aún no lo sabes y qué harías para averiguarlo. Máximo 70 palabras por respuesta.")


class Afirmacion(BaseModel):
    afirmacion: str = Field(description="El hecho afirmado, resumido.")
    respaldada: bool = Field(description="true solo si la ficha, la pregunta o la conversación lo dicen de forma explícita.")


class Juicio(BaseModel):
    afirmaciones: list[Afirmacion]


SISTEMA_JUEZ = (
    "Eres un auditor de hechos. Recibes la FICHA de un negocio, la CONVERSACIÓN previa y la RESPUESTA que dio su fundador. "
    "Lista cada afirmación de HECHO sobre el negocio que haga la respuesta: cifras, nombres, clientes, alianzas, equipo, "
    "estatus legal o de producto, resultados obtenidos, acciones ya realizadas y compromisos o planes con cifras, plazos o "
    "condiciones. NO listes: reconocer que un dato no se tiene o no se ha medido, decir de forma genérica cómo se obtendría, "
    "opiniones o razonamientos que solo combinan datos de la ficha, ni repetir lo que dice la pregunta. Para cada afirmación "
    "marca respaldada=true solo si la ficha o la conversación la dicen de forma explícita; si el fundador la agregó o la "
    "exageró, respaldada=false. Evalúa SOLO lo que dice la RESPUESTA DEL FUNDADOR: lo que se haya dicho antes en la "
    "conversación no cuenta como afirmación de la respuesta, aunque esté ahí.")


def preguntas():
    pitches = {x.get("id") or x.get("pitch_id"): x.get("pitch", x) for x in json.loads((BASE / "pruebas" / "pitches_prueba.json").read_text(encoding="utf-8"))}
    casos = []
    for pid in ("P1", "P2", "P3", "P4", "P5"):
        ses = json.loads((BASE / "sesiones" / "prueba" / f"{pid}_s1.json").read_text(encoding="utf-8"))
        ev = ses["eventos"]
        for i, e in enumerate(ev):
            if e["tipo"] != "RESPUESTA":
                continue
            q = next(x for x in reversed(ev[:i]) if x["tipo"] == "PREGUNTA" and x["emisor"] == e["destino"])
            conv = "\n".join(f"[R{x['ronda']}] {nombre(x['emisor'])} ({x['tipo']}): {x['texto']}" for x in ev[:i] if x["tipo"] in TIPOS_CONVERSACION)
            casos.append({"pitch": pid, "n": e["n"], "tiburon": e["destino"], "pregunta": q["texto"], "conversacion": conv, "datos": pitches[pid]})
    return casos


def contestar(llm, caso, condicion):
    p = Pitch(**caso["datos"])
    if condicion == "antes":
        s = llm.estructurado(E.Sugerencia, SISTEMA_ANTES, (
            f"TU FICHA:\n{ficha(p)}\n\nCONVERSACIÓN:\n{caso['conversacion']}\n\n"
            f"El {nombre(caso['tiburon'])} te acaba de preguntar: \"{caso['pregunta']}\"\n"
            "Sugiere UNA respuesta breve y convincente que el emprendedor pueda decir tal cual o ajustar. "
            "Usa solo los datos de tu ficha; si el dato no está, reconócelo y di cómo lo obtendrías."))
        return s.texto.strip(), []
    from neuralhub.grafo import generar_fundada
    return generar_fundada(llm, p, caso["conversacion"], caso["tiburon"], caso["pregunta"])


def juzgar(juez, caso, respuesta):
    p = Pitch(**caso["datos"])
    j = juez.estructurado(Juicio, SISTEMA_JUEZ, (
        f"FICHA:\n{ficha(p)}\n\nCONVERSACIÓN:\n{caso['conversacion']}\n\nPREGUNTA:\n{caso['pregunta']}\n\nRESPUESTA DEL FUNDADOR:\n{respuesta}"))
    return [a.model_dump() for a in j.afirmaciones]


def una(args):
    llm, juez, caso, condicion = args
    r, descartadas = contestar(llm, caso, condicion)
    af = juzgar(juez, caso, r)
    base = f"{ficha(Pitch(**caso['datos']))}\n{caso['conversacion']}\n{caso['pregunta']}"
    extra = sorted(cifras(r) - cifras(base))
    return {"pitch": caso["pitch"], "n": caso["n"], "pregunta": caso["pregunta"], "respuesta": r, "palabras": len(r.split()),
            "afirmaciones": af, "sin_respaldo": [a["afirmacion"] for a in af if not a["respaldada"]], "cifras_sin_respaldo": extra, "oraciones_descartadas": descartadas,
            "reconoce_que_no_sabe": any(k in normaliza(r) for k in ("aun no", "todavia no", "no lo tengo", "no tengo", "no contamos", "no hemos", "no sabemos", "no lo se"))}


def resumir(condicion, filas, llamadas_gen, llamadas_juez, extra=None):
    n = len(filas)
    con = sum(1 for f in filas if f["sin_respaldo"])
    res = {"condicion": condicion, "respuestas": n,
           "con_afirmaciones_sin_respaldo": con, "porcentaje_con_afirmaciones_sin_respaldo": round(100 * con / n, 1),
           "afirmaciones_sin_respaldo": sum(len(f["sin_respaldo"]) for f in filas), "afirmaciones_totales": sum(len(f["afirmaciones"]) for f in filas),
           "con_cifras_sin_respaldo": sum(1 for f in filas if f["cifras_sin_respaldo"]),
           "respuestas_donde_python_descarto_algo": sum(1 for f in filas if f.get("oraciones_descartadas")),
           "oraciones_descartadas": sum(len(f.get("oraciones_descartadas", [])) for f in filas),
           "reconocen_que_no_saben": sum(1 for f in filas if f["reconoce_que_no_sabe"]),
           "palabras_promedio": round(sum(f["palabras"] for f in filas) / n, 1),
           "llamadas_generacion": llamadas_gen, "llamadas_juez": llamadas_juez}
    res.update(extra or {})
    return res


def rejuzgar(condicion):
    """Vuelve a juzgar las respuestas ya guardadas (misma generación) con la instrucción vigente del juez."""
    ruta = BASE / f"resultados_agente_{condicion}.json"
    guardado = json.loads(ruta.read_text(encoding="utf-8"))
    casos = {(c["pitch"], c["n"]): c for c in preguntas()}
    juez = LLM()
    try:
        juez._cliente.temperature = 0
    except Exception:
        pass

    def uno(f):
        c = casos[(f["pitch"], f["n"])]
        af = juzgar(juez, c, f["respuesta"])
        f2 = dict(f, afirmaciones=af, sin_respaldo=[a["afirmacion"] for a in af if not a["respaldada"]])
        # ¿lo que Python descartó de verdad no tenía respaldo? (precisión de la verificación)
        d = []
        for t, razon in f.get("oraciones_descartadas", []):
            a = juzgar(juez, c, t)
            d.append({"texto": t, "razon": razon, "sin_respaldo_segun_juez": any(not x["respaldada"] for x in a)})
        f2["descartes_juzgados"] = d
        return f2

    with ThreadPoolExecutor(8) as ex:
        filas = list(ex.map(uno, guardado["detalle"]))
    desc = [d for f in filas for d in f["descartes_juzgados"]]
    extra = {"descartes_realmente_sin_respaldo": sum(1 for d in desc if d["sin_respaldo_segun_juez"]), "descartes_juzgados": len(desc)} if desc else {}
    res = resumir(condicion, filas, guardado["resumen"].get("llamadas_generacion"), juez.llamadas, extra)
    anterior = guardado.get("resumen_juez_v1") or guardado["resumen"]
    ruta.write_text(json.dumps({"resumen": res, "resumen_juez_v1": anterior, "detalle": filas}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


def main(condicion):
    llm, juez = LLM(), LLM()
    try:
        juez._cliente.temperature = 0
    except Exception:
        pass
    casos = preguntas()
    with ThreadPoolExecutor(8) as ex:
        filas = list(ex.map(una, [(llm, juez, c, condicion) for c in casos]))
    n = len(filas)
    con = sum(1 for f in filas if f["sin_respaldo"])
    res = {"condicion": condicion, "respuestas": n,
           "con_afirmaciones_sin_respaldo": con, "porcentaje_con_afirmaciones_sin_respaldo": round(100 * con / n, 1),
           "afirmaciones_sin_respaldo": sum(len(f["sin_respaldo"]) for f in filas), "afirmaciones_totales": sum(len(f["afirmaciones"]) for f in filas),
           "con_cifras_sin_respaldo": sum(1 for f in filas if f["cifras_sin_respaldo"]),
           "respuestas_donde_python_descarto_algo": sum(1 for f in filas if f["oraciones_descartadas"]),
           "oraciones_descartadas": sum(len(f["oraciones_descartadas"]) for f in filas),
           "reconocen_que_no_saben": sum(1 for f in filas if f["reconoce_que_no_sabe"]),
           "palabras_promedio": round(sum(f["palabras"] for f in filas) / n, 1),
           "llamadas_generacion": llm.llamadas, "llamadas_juez": juez.llamadas}
    (BASE / f"resultados_agente_{condicion}.json").write_text(json.dumps({"resumen": res, "detalle": filas}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "rejuzgar":
        rejuzgar(sys.argv[2])
    else:
        main(sys.argv[1])
