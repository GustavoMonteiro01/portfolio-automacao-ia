# Relatórios em painéis

Estudo de como trocar relatórios que só existem como planilha por telas que respondem direto à pergunta de quem usa. Inclui o método, um inventário de exemplo e uma tela que funciona no navegador.

**Status:** estudo com protótipo. Não está em produção.

**Como foi feito:** o método e as regras são meus; o código foi escrito em par com IA, e eu reviso e decido o que entra. Os dados são simulados; o inventário e os nomes dos parceiros são inventados.

![Painel de pedidos com dados simulados](docs/img/painel-pedidos.png)

## O problema

A pessoa baixa a planilha inteira, abre no Excel e filtra, só para achar um número. Depois manda o arquivo a um colega, e a cópia envelhece.

## A regra

O destino de cada relatório depende da pergunta que a pessoa faz ao abrir.

| Pergunta | Destino | O que aparece |
|---|---|---|
| Quanto? Está subindo ou caindo? | **Painel** | Indicadores, tendência e ranking |
| Onde está? Qual a situação? | **Tela de consulta** | Filtros, totais e lista |
| Preciso enviar ou arquivar? | **Exportação** | Só o que está filtrado na tela |

Todos leem a mesma fonte, para o número do painel bater com o da lista.

## Ver funcionando

Baixe o repositório e abra `projetos/relatorios-em-paineis/painel-pedidos.html` no navegador. Não precisa instalar nada.

1. Clique em **Cancelados**: a lista, o gráfico e o ranking mostram só os cancelados.
2. Copie o endereço e abra em outra aba: os filtros vão junto.
3. Clique em **Exportar**: o arquivo traz só as linhas filtradas.

## Decisões

- **Comparar períodos iguais.** Os últimos 30 dias são comparados com os 30 anteriores, nunca mês parcial com mês cheio.
- **Valor com definição escrita.** O indicador soma todas as situações, inclusive cancelados e reembolsados. Para ver só a venda concluída, filtre por Concluído.
- **Indicador leva à lista.** Quem vê um número fora do normal chega aos pedidos sem trocar de tela.
- **Evento ou fotografia.** Pedido tem data, e o histórico já está no banco. Estoque só mostra o valor de agora: sem uma cópia diária, o passado se perde.
- **Dado pessoal fica fora do painel.** Nome e e-mail só na consulta, para quem tem permissão.

O inventário de exemplo e o roteiro de levantamento estão em [docs/estudo.md](docs/estudo.md).

## Teste

Dentro de `projetos/relatorios-em-paineis`:

```bash
pip install playwright && playwright install chromium
python testes/teste_tela.py
```

O teste abre a tela e confere filtros, totais, endereço, paginação e exportação.

## Limites

- Os dados são gerados na própria página. Com dados reais, filtro, soma e paginação devem ser feitos no servidor.
- Não há login nem permissão no protótipo.
