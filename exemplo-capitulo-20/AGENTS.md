# AGENTS.md

Este repositório é o aplicativo de gestão de tarefas de uma equipe pequena. O trabalho é dividido em funcionalidades pequenas, com verificação independente. Uma sessão de agente deve começar lendo os documentos de trabalho e terminar com testes executados e progresso atualizado.

## Ordem de leitura

1. `docs/SPEC.md`, a fonte de verdade funcional.
2. `docs/PROGRESS.md`, o estado atual e o próximo passo.
3. `docs/FEATURES.json`, a lista verificável de funcionalidades.
4. `tests/`, os testes que definem o contrato em execução.
5. `.claude/agents/revisor.md`, a definição do subagente revisor.

Não edite `docs/SPEC.md`. Se uma mudança de escopo parecer necessária, registre a proposta no relatório final e peça decisão humana.

## Produto e dados de teste

O aplicativo atende duas equipes fictícias usadas nos testes. O projeto 1 pertence à equipe A e o projeto 2 à equipe B. `admin@equipe-a.test` é administrador do projeto 1; `admin@equipe-b.test` é administrador apenas do projeto 2. As duas contas são criadas por `pnpm db:seed:teste`, com a senha fictícia `senha-ficticia-de-teste`. Nunca rode esse comando fora de desenvolvimento ou teste.

Papéis:
- Administrador do projeto arquiva o projeto, convida pessoas e pode concluir qualquer tarefa.
- Editor cria, edita e move tarefas; conclui apenas tarefas das quais é responsável.
- Leitor apenas lê projetos, tarefas e histórico.

Regras que não podem regredir:
- A senha existe apenas como hash. O login errado não revela se o e-mail existe.
- Sessão ausente ou expirada recebe 401. Quem não é membro do projeto recebe 404, mesmo que o recurso exista, e a resposta não pode revelar a diferença.
- Membro sem o papel exigido recebe 403.
- A API usa `a_fazer`, `em_andamento` e `concluida`; a interface mostra A fazer, Em andamento e Concluída.
- A transição para `concluida` é permitida ao responsável ou ao administrador. A volta de `concluida` para `em_andamento` exige justificativa não vazia.
- O histórico é append-only. Não atualize nem apague eventos.

## Comandos

- `pnpm install`
- `pnpm db:migrate`
- `pnpm db:seed:teste`
- `pnpm dev`
- `pnpm start`
- `pnpm test`
- `pnpm lint`
- `pnpm build`
- `scripts/smoke.sh`

`pnpm db:seed:teste` é idempotente. `scripts/smoke.sh` precisa de uma porta livre, inicia o aplicativo, usa bash, curl e Node e encerra o processo que iniciou. Rode o teste de fumaça antes de declarar a versão pronta.

## Ciclo de trabalho

1. Leia `docs/PROGRESS.md` e escolha apenas a próxima funcionalidade ou o próximo critério pendente.
2. Escreva ou ajuste o teste que falha antes da implementação.
3. Implemente a menor mudança que faz o teste passar.
4. Rode `pnpm test` e os testes específicos da área alterada.
5. Atualize `docs/PROGRESS.md` com o que foi feito, o que foi verificado e o próximo passo exato.
6. Marque `passes` em `docs/FEATURES.json` apenas quando todos os critérios da funcionalidade tiverem sido verificados.
7. Antes de encerrar, rode `scripts/smoke.sh` quando o aplicativo estiver inicializável.

Não declare uma funcionalidade pronta sem a saída dos comandos. Se o ambiente impedir a verificação, pare, registre o bloqueio e deixe o próximo passo explícito.

## Arquitetura

- `src/api/`: rotas HTTP, autenticação, autorização, validação, regras de estado e acesso ao banco.
- `src/web/`: interface web; consome a API e não acessa o banco diretamente.
- `migrations/`: migrações versionadas. Nenhuma alteração de esquema fora daqui.
- `tests/`: testes de unidade e de integração dos fluxos críticos.
- `scripts/`: rotinas de ambiente e o teste de fumaça.

A API é a única camada que decide autorização, isolamento entre equipes e transições de estado. A interface pode esconder ações indisponíveis, mas nunca é a única barreira.

## Convenções

- TypeScript em modo estrito.
- Aspas simples, sem ponto e vírgula.
- Componentes em `src/web/`; regras de negócio em `src/api/`.

## Proteções e limites

`docs/SPEC.md`, `.env`, `.git`, `.claude` e `pnpm-lock.yaml` são protegidos pelo gancho de edição. Não tente contornar a proteção por comandos de shell. O gancho não cobre alterações feitas por comandos de terminal; essas dependem do sandbox e das regras de permissão configuradas para a ferramenta.

## Definição de pronto

- Todos os critérios da funcionalidade passam nos testes automatizados.
- O teste de fumaça percorre o caminho principal sem falhas.
- `docs/PROGRESS.md` está atualizado e `passes` foi alterado apenas com evidência.
- Mudanças em autenticação, autorização ou isolamento foram revisadas pelo subagente revisor.
- O relatório final informa comandos executados, resultados e riscos restantes.

## Delegação

Divida o trabalho por funcionalidade, não por arquivo. Evite refatorações amplas sem pedido. Para uma equipe pequena, a prioridade é manter o contrato da API estável e o caminho de teste curto. Quando o contexto estiver acabando, pare, atualize `docs/PROGRESS.md` e escreva a próxima ação em uma frase executável.
