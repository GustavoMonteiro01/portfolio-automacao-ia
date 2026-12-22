"""Armazém de documentos JSON (estudo de modelo NoSQL).

Guarda cada registro como veio da API, no modelo de um banco de documentos
(coleção + id + documento JSON), em vez de quebrar em colunas na entrada.
Aqui roda em SQLite com as funções JSON, para não depender de servidor;
o mesmo desenho vai para um banco de documentos (MongoDB, Firestore etc.):

| Conceito            | Aqui                                  | Banco de documentos           |
|---------------------|---------------------------------------|-------------------------------|
| coleção             | coluna ``colecao``                    | collection                    |
| documento           | coluna ``corpo`` (JSON validado)      | document                      |
| upsert por id       | ``INSERT ... ON CONFLICT DO UPDATE``  | ``replace_one(upsert=True)``  |
| filtro por campo    | ``json_extract(corpo, '$.campo')``    | ``find({"campo": valor})``    |
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone

CAMPO_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")

ESQUEMA = """
CREATE TABLE IF NOT EXISTS documentos (
    colecao      TEXT NOT NULL,
    id           TEXT NOT NULL,
    recebido_em  TEXT NOT NULL,
    corpo        TEXT NOT NULL CHECK (json_valid(corpo)),
    PRIMARY KEY (colecao, id)
);
"""


def _caminho_json(campo: str) -> str:
    """'cliente.uf' vira '$.cliente.uf'. Só aceita nomes simples (sem injeção no caminho)."""
    if not CAMPO_RE.match(campo):
        raise ValueError(f"nome de campo inválido: {campo!r}")
    return f"$.{campo}"


class ArmazemDeDocumentos:
    def __init__(self, caminho: str = ":memory:") -> None:
        self.conexao = sqlite3.connect(caminho)
        self.conexao.execute(ESQUEMA)

    def __enter__(self) -> ArmazemDeDocumentos:
        return self

    def __exit__(self, *_: object) -> None:
        self.fechar()

    def fechar(self) -> None:
        self.conexao.close()

    def salvar(self, colecao: str, documento: dict, campo_id: str = "id") -> str:
        """Grava ou substitui o documento pelo seu id (idempotente: reprocessar não duplica)."""
        if not isinstance(documento, dict):
            raise ValueError("documento deve ser um objeto JSON")
        doc_id = documento.get(campo_id)
        if doc_id is None or isinstance(doc_id, (dict, list)) or str(doc_id).strip() == "":
            raise ValueError(f"documento sem '{campo_id}' utilizável")
        agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.conexao:
            self.conexao.execute(
                """
                INSERT INTO documentos (colecao, id, recebido_em, corpo) VALUES (?, ?, ?, ?)
                ON CONFLICT (colecao, id) DO UPDATE SET recebido_em = excluded.recebido_em,
                                                        corpo = excluded.corpo
                """,
                (colecao, str(doc_id), agora, json.dumps(documento, ensure_ascii=False)),
            )
        return str(doc_id)

    def contar(self, colecao: str) -> int:
        (total,) = self.conexao.execute(
            "SELECT COUNT(*) FROM documentos WHERE colecao = ?", (colecao,)
        ).fetchone()
        return total

    def buscar(self, colecao: str, **filtros: object) -> list[dict]:
        """Documentos cujo campo é igual ao valor, ex.: buscar("pedidos", status="falha")."""
        sql = "SELECT corpo FROM documentos WHERE colecao = ?"
        parametros: list[object] = [colecao]
        for campo, valor in filtros.items():
            sql += " AND json_extract(corpo, ?) = ?"
            parametros += [_caminho_json(campo), valor]
        sql += " ORDER BY id"
        return [json.loads(corpo) for (corpo,) in self.conexao.execute(sql, parametros)]

    def contar_por(self, colecao: str, campo: str) -> dict[str, int]:
        """Agrupa pela chave de um campo do documento (como um $group do MongoDB)."""
        linhas = self.conexao.execute(
            """
            SELECT COALESCE(json_extract(corpo, ?), '(sem valor)') AS chave, COUNT(*)
            FROM documentos WHERE colecao = ? GROUP BY chave ORDER BY chave
            """,
            (_caminho_json(campo), colecao),
        )
        return {str(chave): total for chave, total in linhas}
