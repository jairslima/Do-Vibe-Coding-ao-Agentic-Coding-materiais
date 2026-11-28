# AGENTS.md

## Visão geral
Aplicativo de gestão de tarefas para uma equipe pequena. Camada de domínio em Python, persistência em SQLite.

## Estrutura
- app/esquema.sql: tabelas (não alterar)
- app/erros.py: exceções do domínio (não alterar)
- app/tarefas.py: regras de negócio (é o que se implementa)
- tests/: testes do projeto

## Convenções
- Toda verificação de autorização acontece no domínio, nunca na interface.
- Consultas sempre parametrizadas.
- Cada operação de escrita roda dentro de uma transação (`with con:`).
- Comando de teste: `python -m unittest discover -s tests -v`
