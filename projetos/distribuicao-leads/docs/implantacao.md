# Implantação

## 1. Levante os dados reais

Faça isto antes de configurar. A documentação das ferramentas nem sempre mostra o formato exato.

- [ ] Capture o JSON de uma conversão de teste do formulário e anote os campos de porte e motivo.
- [ ] Consulte no CRM um contato conhecido e veja se o dono vem na empresa, na pessoa ou nos dois.
- [ ] Veja o JSON de uma oportunidade criada pela sua integração e anote onde está a data de criação.
- [ ] Meça, em pelo menos 10 conversões, quanto tempo a oportunidade leva para aparecer. Se passar de 30 minutos, aumente `oportunidade.espera_min`.
- [ ] Confirme que a sua chave de API pode trocar o responsável e criar tarefas.

## 2. Revise a carteira

A regra principal usa o dono que está no CRM. Se a carteira estiver errada, a entrega também estará.

- [ ] Peça a cada executivo que confirme a própria lista de empresas.
- [ ] Preencha o domínio das empresas no CRM.
- [ ] Crie os campos de decisão, motivo, resumo da IA e pesquisa da empresa.
- [ ] Defina com o time quem está em cada fila e o que libera uma empresa da carteira.

## 3. Configure

- [ ] Preencha `.env`, `regras.local.json`, `entradas.local.json` e `crm.local.json`.
- [ ] Rode `verificar`.
- [ ] Rode `auditar` e corrija as divergências da carteira. É a primeira chamada real ao CRM e só faz leitura.
- [ ] Rode `pesquisar` com 5 empresas conhecidas e confira os achados com quem as atende.

## 4. Teste sem afetar o time

- [ ] Use o ambiente de testes do CRM, se houver. O serviço grava no CRM de verdade.
- [ ] Troque os e-mails dos executivos pelo seu em `regras.local.json`.
- [ ] Percorra os [8 cenários](cenarios-de-teste.md) com leads de teste.
- [ ] Abra um aviso no celular e aceite o lead.

## 5. Coloque no ar

O serviço fala HTTP e precisa de um proxy com HTTPS na frente, como Nginx, Caddy ou o da sua hospedagem.

Com Docker:

```bash
docker build -t distribuicao-leads .
docker run -d --name leads --restart unless-stopped \
  --env-file .env -p 127.0.0.1:8080:8080 -v leads-dados:/app/dados \
  distribuicao-leads
```

- Os arquivos `.local.json` entram na imagem durante o `build`. Não publique essa imagem em um registro aberto.
- No arquivo usado por `--env-file`, escreva os valores sem aspas.
- Rode uma única cópia.
- Limite a quantidade de pedidos por minuto no proxy.

Sem Docker, use o gerenciador de serviços do seu sistema para executar `python -m distribuicao_leads servir`.

## 6. Acompanhe a primeira semana

- [ ] Mantenha o processo anterior em paralelo por alguns dias e compare as entregas.
- [ ] Leia a auditoria diária.
- [ ] Revise os pedidos classificados como atendimento, para ver se algum era venda.
- [ ] Pergunte aos executivos se a pesquisa ajudou e ajuste os critérios.

## Como voltar atrás

Desligue o webhook na ferramenta de formulário e retome a distribuição manual. O que já foi entregue continua no CRM. Use `relatorio --csv` para ver o que estava em andamento.
