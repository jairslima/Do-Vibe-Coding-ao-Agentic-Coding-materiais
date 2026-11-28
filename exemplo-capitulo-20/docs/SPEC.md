# Especificação: versão 1

## 1. Objetivo

Aplicativo web de gestão de tarefas para uma equipe pequena. Cada projeto pertence a uma equipe. Pessoas com conta acessam apenas os projetos dos quais são membros. A interface web consome a API; nenhuma regra de autorização vive apenas na tela.

## 2. Contas e sessão

- Uma conta tem identificador, e-mail único, comparado sem diferenciar maiúsculas, e hash de senha.
- A senha nunca é armazenada em texto claro, registrada em log ou devolvida por qualquer resposta. O hash usa sal por conta.
- O login recebe e-mail e senha. Em caso de sucesso, devolve um token de sessão com validade de 8 horas.
- Token ausente ou expirado recebe 401.
- Credenciais inválidas recebem 401 com a mesma mensagem, exista ou não o e-mail informado.
- Não há cadastro público nem recuperação de senha nesta versão.

## 3. Projetos, papéis e isolamento

- Um projeto pertence a uma única equipe e tem membros com papéis.
- Administrador do projeto: único que arquiva o projeto e convida pessoas; pode criar, editar e mover tarefas e concluir qualquer tarefa.
- Editor: cria, edita e move tarefas; conclui apenas tarefas das quais é responsável.
- Leitor: lê o projeto, as tarefas e o histórico; não cria, edita, move, conclui, arquiva nem convida.
- O responsável por uma tarefa precisa ser membro do projeto com papel de editor ou administrador.
- Arquivar é uma operação lógica do administrador. Um projeto arquivado fica somente para leitura: tarefas e histórico continuam visíveis, mas não aceitam criação nem alteração.
- O convite é registrado pelo administrador com e-mail e papel inicial de leitor. Nesta versão não há envio de e-mail nem aceite de convite; o convite pendente não concede acesso.
- Toda operação em projeto ou tarefa verifica a associação antes do papel. Quem não é membro recebe 404, mesmo que o identificador exista, e a resposta não distingue recurso inexistente de recurso inacessível.
- Membro sem o papel exigido recebe 403.
- A interface oferece arquivar e convidar apenas ao administrador.

## 4. Tarefas, estados e histórico

- A tarefa tem identificador, projeto, título, descrição, responsável, prazo, estado e histórico. A descrição pode ser vazia na criação.
- O estado inicial é `a_fazer`. A API aceita exatamente `a_fazer`, `em_andamento` e `concluida`. A interface mostra A fazer, Em andamento e Concluída.
- Transições permitidas:
  - `a_fazer` para `em_andamento`, por administrador ou editor.
  - `a_fazer` para `concluida`, pelo responsável ou administrador.
  - `em_andamento` para `a_fazer`, por administrador ou editor.
  - `em_andamento` para `concluida`, pelo responsável ou administrador.
  - `concluida` para `em_andamento`, pelo responsável ou administrador, com justificativa não vazia.
- Qualquer outra transição, inclusive repetir o estado atual, recebe 422. A falta da justificativa obrigatória também recebe 422.
- Editar título, descrição, responsável ou prazo é permitido ao administrador e ao editor. O leitor não edita.
- A tarefa é vencida quando o prazo é anterior à data atual e o estado não é `concluida`. A API informa o campo derivado `vencida` e a interface faz o destaque visual.
- O histórico registra a criação e cada mudança de estado, com autor, data e hora, estado anterior, estado novo e justificativa quando houver. Eventos não podem ser alterados nem apagados.

## 5. Arquitetura e dados

- O banco é relacional. O esquema nasce e evolui apenas por migrações versionadas.
- A interface e a API são camadas separadas. A interface consome a API; a API concentra autenticação, autorização, validação, transições e acesso ao banco.
- O ambiente de teste usa banco descartável ou schema isolado, nunca o banco de produção.
- `pnpm db:seed:teste` é idempotente e cria os dados de teste descritos no contrato da API.
- `pnpm test` executa os testes automatizados dos fluxos críticos. `scripts/smoke.sh` percorre o caminho principal contra um servidor iniciado pelo próprio script.

## 6. Contrato da API

As rotas públicas da versão 1 são exatamente estas. Todas usam JSON, exceto `GET /saude`. As rotas protegidas exigem `Authorization: Bearer <token>`.

- `GET /saude`: 200, sem autenticação.
- `GET /projetos`: devolve 200 apenas com os projetos de que a pessoa é membro.
- `GET /projetos/{id}/tarefas`: devolve 200 com as tarefas do projeto, incluindo `vencida`.
- `POST /projetos/{id}/convites`: recebe `email`; devolve 201; exige administrador.
- `POST /projetos/{id}/arquivar`: devolve 200; exige administrador.
- `POST /login`: recebe `email` e `senha`; devolve 200 com `token`; devolve 401 se as credenciais estiverem erradas.
- `POST /projetos/{id}/tarefas`: recebe `titulo`, `responsavel_id` e `prazo`; devolve 201 com `id`; exige administrador ou editor do projeto.
- `PATCH /tarefas/{id}`: recebe qualquer subconjunto de `titulo`, `descricao`, `responsavel_id` e `prazo`; devolve 200; exige administrador ou editor.
- `POST /tarefas/{id}/estado`: recebe `estado` e, quando exigida, `justificativa`; devolve 200; devolve 422 se a transição for inválida.
- `GET /tarefas/{id}`: devolve 200 com a tarefa, incluindo `vencida`.
- `GET /tarefas/{id}/historico`: devolve 200 com os eventos em ordem cronológica.

Regras comuns:
- Sem token ou com token expirado, 401.
- Quem não é membro do projeto recebe 404 em todas as rotas de projeto e de tarefa, sem descobrir se o recurso existe.
- Membro sem o papel exigido recebe 403, exceto nos casos de não membro, que sempre recebem 404.
- A API usa os valores `a_fazer`, `em_andamento` e `concluida` no campo `estado`.
- Usuários de teste: `admin@equipe-a.test`, administrador do projeto 1; `admin@equipe-b.test`, administrador apenas do projeto 2. Ambos são criados por `pnpm db:seed:teste`, com a senha fictícia `senha-ficticia-de-teste`.
- O seed fixa ids estáveis: usuário 1, `admin@equipe-a.test`; usuário 2, `admin@equipe-b.test`; projeto 1 e projeto 2.

## 7. Fora de escopo

- cadastro público, recuperação de senha, login social e autenticação em dois fatores;
- envio real de e-mail, aceite de convite e notificações;
- anexos, comentários, subtarefas, etiquetas e menções;
- relatórios, exportação, busca avançada e integrações;
- aplicativo móvel, modo offline, lixeira e exclusão definitiva;
- projetos compartilhados por mais de uma equipe.

## 8. Critérios de aceitação

1. Em um banco vazio, `pnpm install`, `pnpm db:migrate`, `pnpm db:seed:teste` e `pnpm start` funcionam. O seed é idempotente e cria as duas contas de teste, os projetos 1 e 2 e as associações do contrato. Ele não roda contra banco de produção.
2. Não existe senha em texto claro em banco, log ou resposta. O login válido cria sessão com token que expira em 8 horas. Login com senha errada e login com e-mail inexistente devolvem o mesmo 401 e o mesmo corpo. Token ausente ou expirado devolve 401.
3. O administrador arquiva o projeto e registra convites; o editor cria, edita e move tarefas; o leitor apenas lê. A interface esconde ações indisponíveis e a API recusa a mesma ação com 403 quando o usuário é membro sem papel.
4. Quem não é membro recebe 404 em qualquer rota de projeto ou tarefa, mesmo quando o identificador existe. O corpo não permite distinguir recurso inexistente de recurso inacessível. Listagens e telas mostram apenas projetos dos quais a pessoa é membro.
5. `POST /projetos/{id}/tarefas` cria uma tarefa em `a_fazer`, com `titulo`, `responsavel_id` e `prazo`, e devolve 201 com `id`. O responsável é membro com papel de editor ou administrador. Campos obrigatórios ausentes ou inválidos recebem 422; leitor recebe 403; não membro recebe 404.
6. `PATCH /tarefas/{id}` altera qualquer subconjunto de `titulo`, `descricao`, `responsavel_id` e `prazo` e devolve 200. Administrador e editor podem editar; leitor recebe 403; não membro recebe 404. A troca de responsável só aceita membro com papel adequado.
7. As transições permitidas são as da seção 4. Só responsável ou administrador conclui. `concluida` só volta a `em_andamento` com justificativa não vazia. Transição inválida ou justificativa ausente recebe 422.
8. `GET /tarefas/{id}` devolve `vencida` verdadeiro quando o prazo é anterior à data atual e o estado não é `concluida`. A interface destaca a tarefa vencida. Tarefa concluída nunca aparece como vencida.
9. `GET /tarefas/{id}/historico` devolve 200 com os eventos em ordem cronológica. A criação e cada mudança de estado geram evento com autor, data e hora, estado anterior, estado novo e justificativa quando houver. Não existe rota de alteração ou exclusão de evento.
10. Só administrador arquiva projeto e registra convite. Projeto arquivado fica somente para leitura. Convite pendente não concede acesso e não envia e-mail. Editor e leitor recebem 403 ao tentar arquivar ou convidar.
11. O banco é relacional e o esquema é criado do zero pelas migrações versionadas. Nenhuma tabela é alterada fora de migração. O banco de teste é separado e o seed não depende de dados manuais.
12. A interface consome a API e não acessa o banco. A API concentra autenticação, autorização, validação e transições. Os testes de camada não precisam de navegador para validar autorização.
13. `pnpm test` cobre login, expiração de sessão, papéis, isolamento, criação, edição, transições, histórico e destaque de vencida. `scripts/smoke.sh` percorre o caminho principal e o teste de negação entre equipes.
14. O contrato da API é cumprido nas rotas e status listados, incluindo 401 sem token, 404 para não membro, 422 para transição inválida, 201 com `id`, 200 em edição, leitura e histórico, e os valores `a_fazer`, `em_andamento` e `concluida`. Os usuários de teste do contrato existem após `pnpm db:seed:teste`.
