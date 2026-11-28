# PROGRESSO

Atualizado em: 28 de novembro de 2026.

## Estado

- F1 Base do projeto, banco relacional e migrações: concluída.
- F2 Contas, login e sessão: concluída.
- F3 Projetos, papéis e isolamento: concluída.
- F4 Tarefas, criação e edição: em andamento.
- F5 Transições de estado: pendente.
- F6 Prazo e destaque de vencidas: pendente.
- F7 Histórico: pendente.
- F8 Interface, testes de fluxo e contrato: pendente.

Concluída significa implementada, testada e marcada com `passes` verdadeiro em `docs/FEATURES.json`.

## Concluído

- Estrutura do projeto, scripts e migrações versionadas.
- Banco de teste isolado e seed idempotente com os dois administradores.
- Login com senha em hash, token com expiração e erro genérico.
- Projetos, papéis e verificação de membro antes de qualquer acesso, com 404 para não membro.
- Testes de unidade e de integração de F1 a F3.

## Em andamento

F4 tem o modelo de tarefa e as validações de campos iniciados. Faltam as rotas de criação e edição.

## Próximo passo

Implementar `POST /projetos/{id}/tarefas` na API: exigir administrador ou editor, validar `titulo`, `responsavel_id` e `prazo`, criar a tarefa em `a_fazer` e responder 201 com `id`. Cobrir com teste de integração os casos 201, 401 sem token, 403 para leitor e 404 para não membro. Em seguida, implementar `PATCH /tarefas/{id}` com os mesmos controles de acesso e testes para os campos alteráveis.

## Comandos de verificação

- `pnpm test`
- `pnpm db:seed:teste`
- `scripts/smoke.sh`

## Pendências para o fechamento

- F5, F6, F7 e F8.
- Teste de fumaça contra o aplicativo completo.
- Revisão do subagente revisor nos pontos de autenticação, autorização e isolamento.
