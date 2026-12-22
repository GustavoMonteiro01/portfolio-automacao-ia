# Configuração

Rode `python -m distribuicao_leads verificar` depois de qualquer mudança. O serviço lê os arquivos ao iniciar, então reinicie para aplicar.

## regras.json

| Campo | Exemplo | Efeito |
|---|---|---|
| `fuso` | `America/Sao_Paulo` | Expediente, rotina diária e horários dos avisos |
| `ddi_padrao` | `55` | Completa telefones de 10 ou 11 dígitos sem DDI |
| `gestor` | nome e e-mail | Recebe conflitos, alertas, falhas e auditoria |
| `executivos[].id` | `exec-a` | Identificador interno. Não mude depois de usar |
| `executivos[].crm_id` | `101` | Id do usuário no CRM |
| `executivos[].ativo` | `true` | `false` tira das filas e da carteira |
| `filas` | lista de ids | Ordem do rodízio |
| `porte.limite` | `500` | Acima deste número, usa `fila_acima` |
| `porte.faixas` | `"De 150 a 499": 499` | Texto do formulário convertido em número |
| `rodizio.modo` | `fila` ou `volume` | Veja [Regras de entrega](regras-de-entrega.md#rodízio) |
| `carteira.status_livres` | `["livre"]` | Status do CRM que liberam a empresa |
| `posse_provisoria_dias` | `90` | `0` desliga |
| `identificacao.nome_exato` | `confirmar` ou `ignorar` | O que fazer quando só o nome coincide |
| `identificacao.dominios_genericos` | lista | Domínios que não identificam empresa |
| `oportunidade.espera_min` | `30` | Tempo máximo de espera |
| `oportunidade.intervalo_min` | `5` | Intervalo entre consultas |
| `oportunidade.tolerancia_min` | `10` | Aceita oportunidade criada um pouco antes do webhook |
| `sla.lembrete_min`, `sla.alerta_min` | `90`, `120` | Minutos úteis |
| `expediente.dias` | `[0, 1, 2, 3, 4]` | 0 é segunda e 6 é domingo |
| `expediente.feriados` | `["2030-01-01"]` | Atualize todo ano |
| `analise.confianca_minima` | `0.7` | Abaixo disso, atendimento segue como pedido novo |
| `pesquisa.ativa` | `true` | Liga o agente de pesquisa |
| `pesquisa.paginas` | `["/", "/sobre"]` | Páginas lidas no site |
| `pesquisa.criterios` | lista | Veja [Agentes de IA](agentes-de-ia.md#critérios) |
| `avisos.canais` | `["email"]` | `email`, `webhook` ou `console` |
| `diario.hora` | `07:00` | Rotina diária |
| `retencao_dias` | `180` | Depois disso, remove dados pessoais. `0` desliga |

Mantenha no cadastro, com `"ativo": false`, quem já recebeu leads. Assim o histórico continua com o nome certo.

## Variáveis de ambiente

| Variável | Quando é necessária |
|---|---|
| `URL_PUBLICA` | Sempre. Endereço `https://` usado nos links |
| `SEGREDO_LINKS` | Sempre. Pelo menos 32 caracteres |
| `WEBHOOK_TOKEN` | Sempre. Sem ele, os webhooks são recusados |
| `BANCO` | Opcional. Padrão: `dados/leads.db` |
| `CRM_URL`, `CRM_TOKEN` | Sempre, no `crm.json` de exemplo |
| `LLM_URL`, `LLM_CHAVE`, `LLM_MODELO` | Para ligar a IA |
| `SMTP_HOST`, `EMAIL_REMETENTE` | Canal `email` |
| `SMTP_PORTA`, `SMTP_USUARIO`, `SMTP_SENHA` | Conforme o servidor de e-mail |
| `AVISO_WEBHOOK_URL` | Canal `webhook` |
| `EVENTO_SAIDA_URL` | Evento `lead.distribuido` |
| `SAIDA_SEGREDO` | Canal `webhook` ou evento de saída |

Para gerar um segredo:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Trocar `SEGREDO_LINKS` invalida os links já enviados.
