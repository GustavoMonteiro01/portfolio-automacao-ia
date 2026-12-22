# Operação

## Monitore

`GET /saude` responde:

```json
{"situacao": "ok", "tarefas_com_falha": 0}
```

Crie um alerta para quando o endereço não responder ou quando `tarefas_com_falha` for maior que zero.

## Rotina

| Quando | O quê |
|---|---|
| Todo dia | Ler a auditoria e resolver o que depende do gestor |
| Toda semana | `relatorio --dias 7 --csv semana.csv` |
| Entrada ou saída de executivo | Atualizar `regras.local.json` e reiniciar |
| Todo ano | Atualizar os feriados |

## Problemas comuns

### O lead chegou ao formulário, mas ninguém recebeu

1. Veja o log. `webhook ... recusado` indica dados inválidos.
2. Na ferramenta de formulário, veja a resposta do webhook. 401 é token errado.
3. Rode `relatorio` e veja o estado. `aguardando_gestor` quer dizer que falta a escolha da empresa. `aguardando_oportunidade` é normal por até 30 minutos.

### O gestor recebeu "Falha na distribuição"

1. Entregue o lead à mão, se for urgente.
2. Corrija a causa indicada no aviso.
3. Rode `reprocessar`. As etapas continuam de onde pararam.

Se você já entregou à mão, saiba que `reprocessar` fará a entrega automática desse lead também.

### Muitos leads "sem oportunidade"

A integração entre formulário e CRM está lenta ou parada. Confira a integração. Se ela só estiver lenta, aumente `oportunidade.espera_min`.

### Muitos conflitos

Procure contatos repetidos em empresas diferentes no CRM. Se a maioria vier de nomes parecidos, use `"nome_exato": "ignorar"`.

### O lead foi para a pessoa errada

Veja `decisao` e `motivo` no relatório em CSV. Se foi `carteira`, o dono no CRM está errado. Se foi `posse_provisoria`, outra pessoa da mesma empresa converteu há pouco tempo.

### A pesquisa volta vazia

Rode `pesquisar` com a empresa. `sem_fontes` indica que o site não abriu, bloqueia robôs ou monta o texto por JavaScript. `falhou` indica erro no modelo de IA; o log traz o motivo.

## Executivo que sai

1. No CRM, transfira as empresas dele.
2. Marque `"ativo": false` em `regras.local.json` e reinicie.
3. Redistribua no CRM os leads que ainda estavam com ele.

Enquanto a carteira não for transferida, os leads dessas empresas vão ao rodízio e elas aparecem na auditoria.

## Cópia de segurança

```bash
sqlite3 dados/leads.db ".backup 'copia.db'"
```

Não copie só o arquivo `.db` com o serviço no ar, porque parte dos dados fica no arquivo `-wal`. Guarde a cópia com o mesmo cuidado do banco: ela tem dados pessoais.

Para restaurar, pare o serviço, substitua o arquivo, apague `leads.db-wal` e `leads.db-shm` e inicie de novo.
