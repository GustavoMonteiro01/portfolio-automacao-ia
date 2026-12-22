import xml.etree.ElementTree as ET
from pathlib import Path

from exemplos.sql.painel import main

PUBLICADO = Path(__file__).parent.parent / "exemplos" / "sql" / "painel.svg"


def test_painel_e_svg_valido_e_traz_os_numeros_das_consultas(tmp_path):
    destino = tmp_path / "painel.svg"

    assert main([str(destino)]) == 0

    textos = [e.text for e in ET.parse(destino).iter() if e.tag.endswith("text")]
    assert {"600", "593", "3,5%", "29,4%"} <= set(textos)


def test_painel_publicado_esta_em_dia_com_o_codigo(tmp_path):
    destino = tmp_path / "painel.svg"
    main([str(destino)])

    assert PUBLICADO.read_text(encoding="utf-8") == destino.read_text(encoding="utf-8")
