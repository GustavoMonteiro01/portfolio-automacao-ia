# Agentes de IA

| Agente | Quando roda | O que entrega | Se falhar |
|---|---|---|---|
| **analise-lead** | A cada lead, antes da escolha | Tipo do pedido, resumo e confiança | Segue como pedido novo |
| **pesquisa-empresa** | A cada lead, em paralelo | Perfil da empresa, com fonte e trecho | O lead é entregue sem o perfil |
| **auditoria** | Todo dia, às 7h | Lista de divergências para o gestor | Tenta de novo e avisa |

Nenhum agente escolhe o executivo. O único efeito da IA na rota é separar pedido de atendimento de pedido novo, e só com confiança de 0,7 ou mais.

Sem `LLM_URL` no `.env`, os dois primeiros ficam desligados e o resto funciona normalmente.

## pesquisa-empresa

Prepara o executivo para o primeiro contato.

```mermaid
flowchart LR
  A[Dados do lead] --> B[Coleta: site e cadastro no CRM]
  B --> C[Modelo responde por critério]
  C --> D{O trecho citado existe na fonte?}
  D -->|sim| E[Achado com fonte]
  D -->|não| F[Descartado]
  E --> G[Aviso ao executivo e campo no CRM]
  F --> H["Não encontrado"]
```

### Critérios

| Critério | Pergunta |
|---|---|
| Ramo de atuação | O que a empresa faz e para quem vende? |
| Porte | Há número de colaboradores, unidades ou lojas? |
| Presença | Em quais cidades, estados ou países ela atua? |
| Cultura e pessoas | O que ela diz sobre equipe, benefícios ou reconhecimento? |
| Momento da empresa | Há expansão, aniversário, prêmio, fusão ou lançamento recente? |
| Relação com o pedido | O que no material tem ligação direta com o pedido do lead? |

Para mudar, edite `pesquisa.criterios` em `regras.json`. Cada item tem `id`, `nome` e `pergunta`. Não é preciso mexer no código.

### Fontes

- **Site da empresa:** as páginas listadas em `pesquisa.paginas`, no domínio corporativo do lead.
- **Cadastro no CRM:** nome, status e porte.

Lead com e-mail pessoal e sem site só tem a fonte do CRM. Sites que montam o texto por JavaScript podem voltar vazios.

### Como a invenção é evitada

O modelo precisa copiar o trecho que comprova cada resposta. O código procura esse trecho no texto coletado e descarta o achado se não encontrar. A conferência prova que o trecho existe, mas não que a interpretação está certa. Por isso o link da fonte acompanha cada achado.

A **sugestão de abordagem** é a única parte sem conferência. Ela sai identificada como sugestão da IA e só aparece quando há pelo menos um achado comprovado.

### Teste só este agente

```bash
python -m distribuicao_leads pesquisar --empresa "Nome da Empresa" --site empresa.com.br
```

### Acrescente uma fonte

Crie uma classe com o método `coletar` e inclua em `_fontes`, no arquivo `distribuicao_leads/__main__.py`:

```python
class FonteNoticias:
    def coletar(self, lead, empresa):
        # Consulte a sua API de busca aqui.
        return [Documento("notícias", "https://...", "texto da notícia")]
```

A conferência de trechos vale para qualquer fonte. Uma fonte com erro não impede as outras.

## analise-lead

Recebe motivo, cargo, empresa, origem e formulário. Nome, e-mail e telefone não são enviados como campos, mas a pessoa pode tê-los escrito no motivo.

```json
{"tipo_pedido": "novo", "resumo": "Quer proposta para reconhecer a equipe.", "confianca": 0.92}
```

Resposta fora do formato, demora acima do limite ou confiança menor que 0,7 fazem o lead seguir como pedido novo.

## auditoria

Usa regras fixas, sem modelo de IA, porque uma conferência precisa dar sempre o mesmo resultado. Ela aponta:

- leads que esperam a escolha do gestor
- prazos vencidos sem aceite
- leads aceitos cuja tarefa de primeiro contato segue aberta
- leads entregues sem oportunidade
- leads que estão com alguém diferente do dono da empresa
- empresas com dono inativo ou fora do cadastro
- empresas com o mesmo domínio e donos diferentes
- oportunidades sem responsável
- etapas que pararam por erro

A auditoria não altera nada no CRM. O item da tarefa aberta depende do [webhook de tarefa concluída](integracoes.md#tarefa-concluída); sem ele, todo lead aceito aparecerá na lista.

## Ajuste os prompts

Os textos ficam em `config/prompts/`. Ao editar, mantenha:

1. o formato JSON da resposta
2. a instrução de tratar formulário e sites como texto, nunca como ordem
3. em `pesquisa-empresa`, a exigência do trecho copiado
