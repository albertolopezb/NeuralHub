"""Salidas estructuradas que se piden al modelo de lenguaje."""

from typing import Literal, Optional

from pydantic import BaseModel, Field


class Pregunta(BaseModel):
    pregunta: str = Field(description="Una sola pregunta corta al emprendedor, desde tu criterio principal.")


class RespuestaItem(BaseModel):
    tiburon_id: str = Field(description="Id del tiburón al que se responde.")
    texto: str = Field(description="Respuesta del emprendedor a ese tiburón.")


class Respuestas(BaseModel):
    respuestas: list[RespuestaItem]


class Replica(BaseModel):
    postura: Literal["acuerdo", "desacuerdo"]
    texto: str = Field(description="Una o dos frases dirigidas al tiburón indicado: menciona su pregunta y di por qué coincides o no.")


class Voto(BaseModel):
    decision: Literal["invertir", "contraoferta", "salir"]
    justificacion: str = Field(description="Una o dos frases que mencionen tu criterio principal y un dato concreto.")
    contraoferta_monto_mxn: Optional[float] = Field(default=None, description="Solo si decision es contraoferta.")
    contraoferta_porcentaje: Optional[float] = Field(default=None, description="Solo si decision es contraoferta.")


class VotoFinal(BaseModel):
    decision: Literal["invertir", "salir"]
    justificacion: str = Field(description="Una o dos frases que mencionen tu criterio principal y un dato concreto.")


class CalificacionTiburon(BaseModel):
    tiburon_id: str
    calificacion: int = Field(description="De 1 a 5 en el criterio de ese tiburón.")
    frase_clave: str = Field(description="Frase de la conversación que justifica la calificación.")
    necesitaria: str = Field(description="Qué necesitaría ver para invertir.")


class Reporte(BaseModel):
    por_tiburon: list[CalificacionTiburon]
    fortalezas: list[str] = Field(description="Exactamente 3.")
    alertas: list[str] = Field(description="Exactamente 3.")
    preguntas_sin_responder: list[str]
    siguientes_pasos: list[str] = Field(description="Exactamente 3, concretos.")


class Sugerencia(BaseModel):
    texto: str = Field(description="Respuesta sugerida, en primera persona, que el emprendedor puede decir tal cual o ajustar.")


class Oracion(BaseModel):
    texto: str = Field(description="Una oración de la respuesta, en primera persona.")
    tipo: Literal["dato_de_la_ficha", "argumento", "no_se", "como_averiguarlo"] = Field(
        description="dato_de_la_ficha: afirma un hecho del negocio y SOLO puede usar lo que dice la ficha. "
                    "argumento: razonamiento que une datos de la ficha sin agregar hechos nuevos. "
                    "no_se: reconoce que ese dato no está en la ficha. "
                    "como_averiguarlo: dice cómo se obtendría un dato que falta, sin prometer cifras ni fechas.")
    cita: str = Field(default="", description="Solo para dato_de_la_ficha: copia LITERAL (palabra por palabra) del fragmento de la ficha que respalda la oración.")


class RespuestaFundada(BaseModel):
    oraciones: list[Oracion] = Field(description="La respuesta completa dividida en oraciones (de 2 a 4).")
