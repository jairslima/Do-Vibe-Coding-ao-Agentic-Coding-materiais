# Modelos de arquivos de projeto

## O arquivo de contexto, parte convencionada

```markdown
# AGENTS.md

## Visão do projeto
Aplicativo de gestão de tarefas para equipes de até 10 pessoas.
Backend em Python, frontend em TypeScript, banco PostgreSQL.

## Comandos
- Instalar: make setup
- Testes: make test
- Lint e tipos: make check
- Subir local: make dev

## Convenções
- Nomes de tabela no plural, em inglês
- Nenhuma migração sem teste de reversão
- Datas em UTC no banco, convertidas na borda
- Funções públicas com docstring de uma linha

## O que não fazer
- Não commitar direto na branch main
- Não instalar dependência sem registrar no requirements
- Não alterar migração já aplicada em produção
```

## Especificação

```markdown
# Especificação: exportação de tarefas em CSV

## Objetivo observável
Um usuário autenticado baixa um arquivo CSV com as tarefas do seu
quadro, respeitando os filtros ativos na tela.

## Dentro do escopo
- Endpoint GET /boards/{id}/tasks.csv
- Colunas: título, responsável, prazo, status, criado_em
- UTF-8 com marca de ordem de bytes, para abrir no Excel

## Fora do escopo
- Outros formatos de exportação
- Envio por e-mail
- Histórico de exportações

## Restrições
- Nenhuma biblioteca nova
- Limite de 10 requisições por minuto por usuário
- Resposta abaixo de 2 segundos para quadros de até 5 mil tarefas

## Evidência de conclusão
- Teste de integração com quadro vazio e com quadro de 5 mil tarefas
- Arquivo aberto em planilha, com captura de tela
```

## Política operacional

```markdown
# Política operacional

## Autonomia
- Pode: ler o repositório, rodar testes, criar branch, abrir pull request
- Pode com registro: instalar dependência já travada no lockfile
- Requer aprovação humana: migração de banco, mudança em autenticação,
  alteração de dependência de produção, exclusão de arquivo

## Limites
- Não acessar dados de produção
- Não fazer push em main
- Não desativar teste para deixar a suíte verde
- Até 40 minutos de execução e 3 tentativas por falha

## Condições de parada
- Falha de teste alheia à tarefa
- Necessidade de credencial
- Conflito entre esta política e a especificação

## Escalonamento
Parar, descrever o bloqueio e listar opções com custo e risco.
Não escolher sozinho.
```

## Critérios de aceitação

```markdown
# Critérios de aceitação

1. Dado um quadro com 3 tarefas e filtro "responsável = ana",
   quando exporto, então o CSV tem 3 linhas, todas da Ana.
2. Dado um quadro vazio, quando exporto, então recebo 200 com cabeçalho
   e nenhuma linha de dados.
3. Dado que não estou autenticado, quando chamo o endpoint,
   então recebo 401 e nenhum dado.
4. Dado um quadro com 5 mil tarefas, quando exporto,
   então a resposta chega em menos de 2 segundos.
5. O arquivo abre no LibreOffice sem caractere corrompido.
```

## Relatório de execução

```markdown
# Relatório de execução

## Tarefa
Especificação: exportação de tarefas em CSV (v3)

## O que foi feito
- Endpoint GET /boards/{id}/tasks.csv
- Testes em tests/test_export.py
- Nenhuma dependência nova

## Evidência
- make test: 148 passaram, 0 falharam
- make check: sem avisos
- Tempo medido: 0,8 s com 5 mil tarefas

## Decisões tomadas
- Reaproveitei o serializador existente em vez de criar outro

## Pendências e riscos
- Sem teste de carga acima de 5 mil tarefas
- Revisar limite de taxa antes de produção

## O que não foi feito
- Exportação por e-mail, fora do escopo
```
