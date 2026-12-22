"""Contrato do CRM e duas implementações: em memória e HTTP configurável."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol
from zoneinfo import ZoneInfo

from ..modelo_dados import expandir_ambiente, ler, preencher, preencher_caminho
from ..modelos import Contato, Empresa, Oportunidade
from ..tempo import de_texto, para_texto
from .http import ErroExterno, requisitar


class CRM(Protocol):
    """O que o serviço precisa de um CRM. O serviço nunca cria oportunidade nem muda a carteira."""

    def buscar_contatos(self, email: str | None = None, telefone: str | None = None) -> list[Contato]: ...
    def obter_empresa(self, id_: str) -> Empresa | None: ...
    def listar_empresas(self) -> list[Empresa]: ...
    def usuario_ativo(self, id_: str) -> bool: ...
    def buscar_oportunidades(self, email: str | None, telefone: str | None) -> list[Oportunidade]: ...
    def listar_oportunidades(self) -> list[Oportunidade]: ...
    def atualizar_oportunidade(self, id_: str, dono_id: str | None, campos: dict[str, str]) -> None: ...
    def criar_tarefa(
        self, titulo: str, descricao: str, prazo: datetime, dono_id: str,
        contato_id: str | None, oportunidade_id: str | None,
    ) -> str: ...


class CRMMemoria:
    """CRM de mentira para a demonstração e os testes."""

    def __init__(self) -> None:
        self.empresas: dict[str, Empresa] = {}
        self.contatos: list[tuple[str | None, str | None, Contato]] = []
        self.oportunidades: list[tuple[str | None, str | None, Oportunidade]] = []
        self.inativos: set[str] = set()
        self.tarefas: list[dict] = []
        self.campos: dict[str, dict] = {}

    def buscar_contatos(self, email=None, telefone=None):
        return [
            c for e, t, c in self.contatos if (email and e == email) or (telefone and t == telefone)
        ]

    def obter_empresa(self, id_):
        return self.empresas.get(id_)

    def listar_empresas(self):
        return list(self.empresas.values())

    def usuario_ativo(self, id_):
        return id_ not in self.inativos

    def buscar_oportunidades(self, email, telefone):
        return [
            o for e, t, o in self.oportunidades
            if (email and e == email) or (telefone and t == telefone)
        ]

    def listar_oportunidades(self):
        return [o for _, _, o in self.oportunidades]

    def atualizar_oportunidade(self, id_, dono_id, campos):
        for _, _, oportunidade in self.oportunidades:
            if oportunidade.id == id_ and dono_id:
                oportunidade.dono_id = dono_id
        self.campos.setdefault(id_, {}).update(campos)

    def criar_tarefa(self, titulo, descricao, prazo, dono_id, contato_id, oportunidade_id):
        self.tarefas.append(
            {
                "titulo": titulo, "descricao": descricao, "prazo": prazo, "dono_id": dono_id,
                "contato_id": contato_id, "oportunidade_id": oportunidade_id,
            }
        )
        return f"T{len(self.tarefas)}"


class CRMHttp:
    """Fala com qualquer CRM que tenha API REST em JSON, conforme config/crm.json."""

    _OBRIGATORIAS = {
        "contatos_por_email", "contatos_por_telefone", "obter_empresa", "listar_empresas",
        "oportunidades_por_email", "atualizar_oportunidade", "criar_tarefa",
    }

    def __init__(self, dados: dict, fuso: str):
        self.base = expandir_ambiente(dados["url_base"]).rstrip("/")
        self.cabecalhos = {k: expandir_ambiente(v) for k, v in dados.get("cabecalhos", {}).items()}
        self.limite = dados.get("tempo_limite_s", 15)
        self.operacoes: dict = dados["operacoes"]
        self.leitura: dict = dados["leitura"]
        self.fuso = ZoneInfo(fuso)
        faltam = self._OBRIGATORIAS - set(self.operacoes)
        if faltam:
            raise ValueError(f"crm.json: operações ausentes: {', '.join(sorted(faltam))}")

    def _chamar(self, nome: str, **valores):
        op = self.operacoes[nome]
        url = self.base + preencher_caminho(op["caminho"], valores)
        corpo = preencher(op["corpo"], valores) if "corpo" in op else None
        return requisitar(f"CRM {nome}", op["metodo"], url, self.cabecalhos, corpo, self.limite)

    def _lista(self, nome: str, **valores) -> list[dict]:
        op = self.operacoes[nome]
        try:
            itens = ler(self._chamar(nome, **valores), op.get("lista", ""))
        except ErroExterno as erro:
            if erro.codigo == 404:  # muitas APIs usam 404 para "nada encontrado"
                return []
            raise
        if itens is None:
            return []
        return itens if isinstance(itens, list) else [itens]

    def _todas_paginas(self, nome: str) -> list[dict]:
        pag = self.operacoes[nome].get("paginacao")
        if not pag:
            return self._lista(nome)
        saida: list[dict] = []
        anterior = None
        for indice in range(pag.get("maximo", 1000)):
            itens = self._lista(
                nome, pagina=pag.get("inicio", 1) + indice,
                deslocamento=indice * pag["tamanho"], tamanho=pag["tamanho"],
            )
            if not itens:
                return saida
            if itens == anterior:
                raise ErroExterno(f"CRM {nome}", "a paginação repete a mesma página")
            saida += itens
            anterior = itens
        raise ErroExterno(f"CRM {nome}", "limite de páginas atingido")

    def _campo(self, tipo: str, item: dict, campo: str) -> str | None:
        valor = ler(item, self.leitura[tipo].get(campo))
        return None if valor in (None, "") else str(valor)

    def _empresa(self, item: dict) -> Empresa:
        dominios = ler(item, self.leitura["empresa"].get("dominios")) or []
        if isinstance(dominios, str):
            dominios = dominios.replace(";", ",").split(",")
        return Empresa(
            id=self._campo("empresa", item, "id") or "",
            nome=self._campo("empresa", item, "nome") or "",
            dono_id=self._campo("empresa", item, "dono_id"),
            status=self._campo("empresa", item, "status"),
            porte=self._campo("empresa", item, "porte"),
            dominios=[str(d).strip() for d in dominios if d],
        )

    def _oportunidade(self, item: dict) -> Oportunidade:
        return Oportunidade(
            id=self._campo("oportunidade", item, "id") or "",
            dono_id=self._campo("oportunidade", item, "dono_id"),
            criada_em=de_texto(ler(item, self.leitura["oportunidade"].get("criada_em")), self.fuso),
            link=self._campo("oportunidade", item, "link"),
        )

    def buscar_contatos(self, email=None, telefone=None):
        if email:
            itens = self._lista("contatos_por_email", email=email)
        else:
            itens = self._lista(
                "contatos_por_telefone", telefone=telefone, telefone_digitos=(telefone or "").lstrip("+")
            )
        contatos = [
            Contato(
                id=self._campo("contato", i, "id") or "", nome=self._campo("contato", i, "nome"),
                empresa_id=self._campo("contato", i, "empresa_id"),
                dono_id=self._campo("contato", i, "dono_id"),
            )
            for i in itens
        ]
        return [c for c in contatos if c.id]

    def obter_empresa(self, id_):
        itens = self._lista("obter_empresa", id=id_)
        return self._empresa(itens[0]) if itens else None

    def listar_empresas(self):
        return [e for e in map(self._empresa, self._todas_paginas("listar_empresas")) if e.id]

    def usuario_ativo(self, id_):
        op = self.operacoes.get("obter_usuario")
        if not op:
            return True  # sem essa consulta no CRM, vale o campo "ativo" de regras.json
        itens = self._lista("obter_usuario", id=id_)
        return bool(itens) and ler(itens[0], op["campo_ativo"]) in op["valores_ativo"]

    def buscar_oportunidades(self, email, telefone):
        itens = self._lista("oportunidades_por_email", email=email) if email else []
        if not itens and telefone and "oportunidades_por_telefone" in self.operacoes:
            itens = self._lista(
                "oportunidades_por_telefone", telefone=telefone, telefone_digitos=telefone.lstrip("+")
            )
        return [o for o in map(self._oportunidade, itens) if o.id]

    def listar_oportunidades(self):
        if "listar_oportunidades" not in self.operacoes:
            return []
        return [o for o in map(self._oportunidade, self._todas_paginas("listar_oportunidades")) if o.id]

    def atualizar_oportunidade(self, id_, dono_id, campos):
        self._chamar("atualizar_oportunidade", id=id_, dono_id=_numero(dono_id), **campos)

    def criar_tarefa(self, titulo, descricao, prazo, dono_id, contato_id, oportunidade_id):
        resposta = self._chamar(
            "criar_tarefa", titulo=titulo, descricao=descricao, prazo=para_texto(prazo),
            dono_id=_numero(dono_id), contato_id=_numero(contato_id),
            oportunidade_id=_numero(oportunidade_id),
        )
        id_ = ler(resposta, self.operacoes["criar_tarefa"]["id"])
        if id_ in (None, ""):
            raise ErroExterno("CRM criar_tarefa", "a resposta não trouxe o id da tarefa")
        return str(id_)


def _numero(valor: str | None) -> str | int | None:
    """Identificador numérico vai como número, formato que a maioria das APIs espera."""
    if valor and valor.isdigit() and str(int(valor)) == valor:
        return int(valor)
    return valor
