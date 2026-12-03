"""El agente empresario solo conserva lo que se puede comprobar con su ficha."""

from neuralhub import esquemas as E
from neuralhub.fundamentar import RESPALDO, cifras, revisar

FICHA = ("Negocio: Tamales Express\nValidación con clientes: 420 clientes recurrentes, 38 % repite en el mes\n"
         "Modelo de ingresos: Venta por pedido (promedio $210 MXN) y suscripción semanal de $480 MXN con envío incluido.\n"
         "Equipo: 2 fundador(es); roles: cocina y operación\nUso de los fondos: Abrir una segunda cocina en San Pedro")


def o(texto, tipo, cita=""):
    return E.Oracion(texto=texto, tipo=tipo, cita=cita)


def test_conserva_un_dato_con_cita_real():
    t, mal = revisar([o("Tenemos 420 clientes recurrentes.", "dato_de_la_ficha", "420 clientes recurrentes, 38 % repite en el mes")], FICHA)
    assert "420" in t and not mal


def test_descarta_cita_que_no_esta_en_la_ficha():
    t, mal = revisar([o("Tenemos alianzas firmadas con tres cadenas.", "dato_de_la_ficha", "alianzas firmadas con tres cadenas")], FICHA)
    assert t == RESPALDO and "cita" in mal[0][1]


def test_descarta_cifras_inventadas_aunque_la_cita_sea_real():
    t, mal = revisar([o("Tenemos 900 clientes recurrentes.", "dato_de_la_ficha", "420 clientes recurrentes, 38 % repite en el mes")], FICHA)
    assert t == RESPALDO and "cifras" in mal[0][1]


def test_descarta_plazos_escritos_con_palabras():
    t, mal = revisar([o("Haremos un piloto de seis meses.", "como_averiguarlo")], FICHA)
    assert t == RESPALDO and "seis" in mal[0][1]


def test_conserva_el_reconocimiento_y_el_uso_de_fondos():
    t, mal = revisar([o("Aún no tenemos medido el costo de adquisición.", "no_se"),
                      o("Los fondos serían para abrir una segunda cocina en San Pedro.", "dato_de_la_ficha", "Abrir una segunda cocina en San Pedro")], FICHA, "¿Cómo usarán el dinero?")
    assert "costo de adquisición" in t and "segunda cocina" in t and not mal


def test_descarta_un_argumento_con_palabras_que_la_ficha_no_respalda():
    t, mal = revisar([o("Contamos con asesores legales y una profesora experta en laboratorio.", "argumento")], FICHA)
    assert t == RESPALDO and mal


def test_cifras_normaliza_comas_y_palabras():
    assert cifras("$1,200 y 38 % y seis meses") == {"1200", "38", "seis"}
