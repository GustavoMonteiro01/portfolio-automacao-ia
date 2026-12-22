"""Banco SQLite: conversões, tarefas em fila, rodízio, índice de domínios e avisos."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta

from .modelos import Empresa, Lead
from .normalizacao import dominio_de, normalizar_empresa
from .tempo import para_texto

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS conversoes (
  id INTEGER PRIMARY KEY,
  chave TEXT NOT NULL UNIQUE,
  fonte TEXT NOT NULL,
  bruto TEXT,
  lead TEXT NOT NULL,
  email TEXT, telefone TEXT, dominio TEXT,
  estado TEXT NOT NULL,
  reenvios INTEGER NOT NULL DEFAULT 0,
  empresa_id TEXT, empresa_nome TEXT,
  dono_lido TEXT,
  identificacao TEXT, analise TEXT, pesquisa TEXT,
  decisao TEXT, fila TEXT, motivo TEXT,
  executivo_id TEXT, distribuido_em TEXT,
  rodada INTEGER NOT NULL DEFAULT 0,
  caminho TEXT, contato_id TEXT, oportunidade_id TEXT, oportunidade_link TEXT, tarefa_id TEXT,
  recebido_em TEXT NOT NULL, avisado_em TEXT, aceito_em TEXT, primeiro_contato_em TEXT,
  sla_estourado INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS i_conv_empresa ON conversoes(empresa_id);
CREATE INDEX IF NOT EXISTS i_conv_dominio ON conversoes(dominio);
CREATE INDEX IF NOT EXISTS i_conv_tarefa ON conversoes(tarefa_id);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY,
  chave TEXT NOT NULL UNIQUE,
  tipo TEXT NOT NULL,
  conversao_id INTEGER,
  trilha TEXT NOT NULL DEFAULT 'entrega',
  executar_em TEXT NOT NULL,
  estado TEXT NOT NULL DEFAULT 'pendente',
  tentativas INTEGER NOT NULL DEFAULT 0,
  erro TEXT
);
CREATE INDEX IF NOT EXISTS i_jobs ON jobs(estado, trilha, executar_em);
CREATE TABLE IF NOT EXISTS rodizio (fila TEXT PRIMARY KEY, ultimo TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS avisos (
  chave TEXT NOT NULL, canal TEXT NOT NULL, enviado_em TEXT NOT NULL,
  PRIMARY KEY (chave, canal)
);
CREATE TABLE IF NOT EXISTS indice_empresas (
  id TEXT PRIMARY KEY, nome TEXT NOT NULL, nome_normalizado TEXT, dono_id TEXT
);
CREATE TABLE IF NOT EXISTS indice_dominios (
  dominio TEXT NOT NULL, empresa_id TEXT NOT NULL, PRIMARY KEY (dominio, empresa_id)
);
"""

_JSON = ("lead", "identificacao", "analise", "pesquisa")
_COLUNAS = {
    "estado", "empresa_id", "empresa_nome", "dono_lido", "identificacao", "analise", "pesquisa",
    "decisao", "fila", "motivo", "executivo_id", "distribuido_em", "rodada", "caminho",
    "contato_id", "oportunidade_id", "oportunidade_link", "tarefa_id", "avisado_em", "aceito_em",
    "primeiro_contato_em", "sla_estourado",
}


class Repositorio:
    """Uma conexão protegida por trava. Pensado para um processo por banco."""

    def __init__(self, caminho: str):
        self._trava = threading.RLock()
        self._nivel = 0
        self._con = sqlite3.connect(caminho, check_same_thread=False, isolation_level=None)
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA journal_mode=WAL")
        self._con.executescript(_ESQUEMA)

    def fechar(self) -> None:
        with self._trava:
            self._con.close()

    @contextmanager
    def transacao(self):
        with self._trava:
            if self._nivel == 0:
                self._con.execute("BEGIN IMMEDIATE")
            self._nivel += 1
            try:
                yield
            except BaseException:
                self._nivel -= 1
                if self._nivel == 0:
                    self._con.execute("ROLLBACK")
                raise
            self._nivel -= 1
            if self._nivel == 0:
                self._con.execute("COMMIT")

    def _sql(self, comando: str, valores: tuple = ()) -> list[sqlite3.Row]:
        with self._trava:
            return self._con.execute(comando, valores).fetchall()

    def _alterar(self, comando: str, valores: tuple = ()) -> int:
        with self._trava:
            return self._con.execute(comando, valores).rowcount

    # ---- conversões ----

    def registrar_conversao(
        self, chave: str, fonte: str, bruto: dict, lead: Lead, agora: datetime
    ) -> tuple[int, bool]:
        """Grava a conversão e a tarefa de processamento juntas. Reenvio só soma o contador."""
        with self.transacao():
            existente = self._sql("SELECT id FROM conversoes WHERE chave=?", (chave,))
            if existente:
                self._alterar("UPDATE conversoes SET reenvios=reenvios+1 WHERE chave=?", (chave,))
                return existente[0]["id"], False
            with self._trava:
                id_ = self._con.execute(
                    "INSERT INTO conversoes(chave,fonte,bruto,lead,email,telefone,dominio,estado,"
                    "recebido_em) VALUES(?,?,?,?,?,?,?,'recebido',?)",
                    (
                        chave, fonte, json.dumps(bruto, ensure_ascii=False),
                        json.dumps(lead.dicionario(), ensure_ascii=False),
                        lead.email, lead.telefone, lead.dominio, para_texto(agora),
                    ),
                ).lastrowid
            self.enfileirar("processar", id_, agora)
            return id_, True

    def conversao(self, id_: int) -> dict:
        linhas = self._sql("SELECT * FROM conversoes WHERE id=?", (id_,))
        if not linhas:
            raise KeyError(f"Conversão {id_} não existe")
        return self._decodificar(linhas[0])

    @staticmethod
    def _decodificar(linha: sqlite3.Row) -> dict:
        dados = dict(linha)
        for campo in _JSON:
            dados[campo] = json.loads(dados[campo]) if dados[campo] else None
        return dados

    def conversoes(self, desde: datetime | None = None) -> list[dict]:
        inicio = para_texto(desde) if desde else ""
        linhas = self._sql(
            "SELECT * FROM conversoes WHERE recebido_em>=? ORDER BY id", (inicio,)
        )
        return [self._decodificar(linha) for linha in linhas]

    def atualizar(self, id_: int, se_estado: str | None = None, **campos) -> bool:
        """Atualiza a conversão. Com se_estado, só altera se o estado ainda for esse."""
        if set(campos) - _COLUNAS:
            raise ValueError(f"Colunas inválidas: {set(campos) - _COLUNAS}")
        valores = [
            json.dumps(v, ensure_ascii=False) if c in _JSON and v is not None else v
            for c, v in campos.items()
        ]
        comando = f"UPDATE conversoes SET {','.join(f'{c}=?' for c in campos)} WHERE id=?"
        valores.append(id_)
        if se_estado:
            comando += " AND estado=?"
            valores.append(se_estado)
        return self._alterar(comando, tuple(valores)) > 0

    def aceitar(self, id_: int, executivo_id: str, rodada: int, agora: datetime) -> bool:
        return self._alterar(
            "UPDATE conversoes SET aceito_em=?, estado='aceito' WHERE id=? AND executivo_id=? "
            "AND rodada=? AND aceito_em IS NULL AND estado='aguardando_aceite'",
            (para_texto(agora), id_, executivo_id, rodada),
        ) > 0

    def marcar_primeiro_contato(self, tarefa_id: str, agora: datetime) -> bool:
        return self._alterar(
            "UPDATE conversoes SET primeiro_contato_em=? "
            "WHERE tarefa_id=? AND primeiro_contato_em IS NULL",
            (para_texto(agora), tarefa_id),
        ) > 0

    # ---- escolha do executivo ----

    def posse_provisoria(self, conv: dict, dias: int, agora: datetime) -> str | None:
        """Último executivo que recebeu lead da mesma empresa dentro do prazo."""
        if dias <= 0:
            return None
        linhas = self._sql(
            "SELECT executivo_id FROM conversoes WHERE id<>? AND executivo_id IS NOT NULL "
            "AND decisao<>'atendimento' AND distribuido_em>=? "
            "AND (empresa_id=? OR dominio=? OR email=? OR telefone=?) "
            "ORDER BY distribuido_em DESC, id DESC LIMIT 1",
            (
                conv["id"], para_texto(agora - timedelta(days=dias)),
                conv["empresa_id"], conv["dominio"], conv["email"], conv["telefone"],
            ),
        )
        return linhas[0]["executivo_id"] if linhas else None

    def sortear(
        self, id_: int, fila: str, membros: list[str], ativos: set[str], modo: str,
        janela_dias: int, motivo: str, agora: datetime,
    ) -> str | None:
        """Escolhe e grava na mesma transação: uma nova tentativa não avança a fila de novo."""
        with self.transacao():
            ja = self._sql("SELECT executivo_id FROM conversoes WHERE id=?", (id_,))[0][0]
            if ja:
                return ja
            ultimo = self._sql("SELECT ultimo FROM rodizio WHERE fila=?", (fila,))
            inicio = 0
            if ultimo and ultimo[0]["ultimo"] in membros:
                inicio = membros.index(ultimo[0]["ultimo"]) + 1
            ordem = [m for m in membros[inicio:] + membros[:inicio] if m in ativos]
            if not ordem:
                return None
            if modo == "volume":
                contagem = dict(
                    self._sql(
                        "SELECT executivo_id, COUNT(*) FROM conversoes "
                        "WHERE distribuido_em>=? AND decisao='rodizio' GROUP BY executivo_id",
                        (para_texto(agora - timedelta(days=janela_dias)),),
                    )
                )
                ordem.sort(key=lambda m: contagem.get(m, 0))  # estável: empate segue a fila
            escolhido = ordem[0]
            self._alterar(
                "INSERT INTO rodizio VALUES(?,?) ON CONFLICT(fila) DO UPDATE SET ultimo=excluded.ultimo",
                (fila, escolhido),
            )
            self.atualizar(
                id_, executivo_id=escolhido, decisao="rodizio", fila=fila, motivo=motivo,
                distribuido_em=para_texto(agora),
            )
            return escolhido

    # ---- fila de tarefas ----

    def enfileirar(
        self, tipo: str, conversao_id: int | None, quando: datetime,
        sufixo: str = "", trilha: str = "entrega",
    ) -> None:
        """A chave única impede agendar duas vezes a mesma tarefa."""
        self._alterar(
            "INSERT OR IGNORE INTO jobs(chave,tipo,conversao_id,trilha,executar_em) VALUES(?,?,?,?,?)",
            (f"{tipo}:{conversao_id or ''}:{sufixo}", tipo, conversao_id, trilha, para_texto(quando)),
        )

    def pegar_job(self, trilha: str | None, agora: datetime) -> dict | None:
        with self.transacao():
            linhas = self._sql(
                "SELECT * FROM jobs WHERE estado='pendente' AND executar_em<=? "
                "AND (? IS NULL OR trilha=?) ORDER BY executar_em, id LIMIT 1",
                (para_texto(agora), trilha, trilha),
            )
            if not linhas:
                return None
            self._alterar("UPDATE jobs SET estado='executando' WHERE id=?", (linhas[0]["id"],))
            return dict(linhas[0])

    def concluir_job(self, id_: int) -> None:
        self._alterar("UPDATE jobs SET estado='concluido', erro=NULL WHERE id=?", (id_,))

    def adiar_job(self, id_: int, quando: datetime, erro: str | None = None) -> None:
        """Com erro, conta como tentativa. Sem erro, é só uma nova consulta agendada."""
        self._alterar(
            "UPDATE jobs SET estado='pendente', executar_em=?, erro=?, tentativas=tentativas+? WHERE id=?",
            (para_texto(quando), erro, 1 if erro else 0, id_),
        )

    def falhar_job(self, id_: int, erro: str) -> None:
        self._alterar(
            "UPDATE jobs SET estado='falhou', erro=?, tentativas=tentativas+1 WHERE id=?", (erro, id_)
        )

    def recuperar_jobs(self) -> int:
        """Devolve à fila o que estava em execução quando o processo caiu."""
        return self._alterar("UPDATE jobs SET estado='pendente' WHERE estado='executando'")

    def reabrir_falhas(self, agora: datetime) -> int:
        return self._alterar(
            "UPDATE jobs SET estado='pendente', tentativas=0, executar_em=? WHERE estado='falhou'",
            (para_texto(agora),),
        )

    def jobs(self, estado: str) -> list[dict]:
        return [dict(j) for j in self._sql("SELECT * FROM jobs WHERE estado=? ORDER BY id", (estado,))]

    # ---- avisos ----

    def aviso_enviado(self, chave: str, canal: str) -> bool:
        return bool(self._sql("SELECT 1 FROM avisos WHERE chave=? AND canal=?", (chave, canal)))

    def registrar_aviso(self, chave: str, canal: str, agora: datetime) -> None:
        self._alterar("INSERT OR IGNORE INTO avisos VALUES(?,?,?)", (chave, canal, para_texto(agora)))

    # ---- índice de domínios ----

    def substituir_indice(self, empresas: list[Empresa], genericos: set[str]) -> None:
        with self.transacao():
            self._alterar("DELETE FROM indice_empresas")
            self._alterar("DELETE FROM indice_dominios")
            for e in empresas:
                self._alterar(
                    "INSERT OR REPLACE INTO indice_empresas VALUES(?,?,?,?)",
                    (e.id, e.nome, normalizar_empresa(e.nome), e.dono_id),
                )
                for dominio in {dominio_de(d) for d in e.dominios} - genericos - {None}:
                    self._alterar("INSERT OR IGNORE INTO indice_dominios VALUES(?,?)", (dominio, e.id))

    def empresas_por_dominio(self, dominio: str) -> list[str]:
        return [
            r[0] for r in self._sql("SELECT empresa_id FROM indice_dominios WHERE dominio=?", (dominio,))
        ]

    def empresas_por_nome(self, nome_normalizado: str) -> list[str]:
        return [
            r[0]
            for r in self._sql(
                "SELECT id FROM indice_empresas WHERE nome_normalizado=?", (nome_normalizado,)
            )
        ]

    def dominios_com_donos_diferentes(self) -> list[dict]:
        return [
            dict(r)
            for r in self._sql(
                "SELECT d.dominio, GROUP_CONCAT(e.nome, ', ') AS empresas FROM indice_dominios d "
                "JOIN indice_empresas e ON e.id=d.empresa_id WHERE e.dono_id IS NOT NULL "
                "GROUP BY d.dominio HAVING COUNT(DISTINCT e.dono_id)>1 ORDER BY d.dominio"
            )
        ]

    # ---- privacidade ----

    def anonimizar(self, antes_de: datetime) -> int:
        """Remove dados pessoais e mantém os números para o relatório."""
        return self._alterar(
            "UPDATE conversoes SET bruto=NULL, lead='{}', email=NULL, telefone=NULL, "
            "identificacao=NULL, analise=NULL, pesquisa=NULL, estado='anonimizado' "
            "WHERE recebido_em<? AND estado<>'anonimizado'",
            (para_texto(antes_de),),
        )
