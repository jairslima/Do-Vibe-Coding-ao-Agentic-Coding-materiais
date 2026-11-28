# Lições aprendidas

## 1. Isolamento do shell no ambiente

- Falha encontrada: comandos executados pelo shell `bash` falharam com
  `CreateFileMapping ... Win32 error 5`.
- Regra: usar PowerShell neste workspace para leitura, escrita e execução dos
  testes.

## 2. Não vazar a existência de tarefas

- Falha potencial: verificar a membresia antes da existência da tarefa poderia
  fazer uma tarefa inexistente e uma tarefa de outro projeto produzirem respostas
  diferentes.
- Regra: buscar a tarefa, depois validar a membresia do projeto dela e usar a
  mesma mensagem de `NaoEncontrado` nos dois casos.
- Teste: `test_criterio_1_nao_membro_recebe_nao_encontrado_em_todas_as_funcoes`.

## 3. Autorização antes de validação de dados

- Falha potencial: validar título, papel ou estado antes da permissão poderia
  retornar `Invalido` para um leitor, contrariando a regra de que leitor recebe
  `SemPermissao` em qualquer escrita.
- Regra: verificar acesso, depois permissão, depois projeto arquivado e somente
  então validar os dados.
- Testes: `test_criterio_2_leitor_recebe_sem_permissao_em_toda_escrita` e
  `test_criterio_3_editor_nao_responsavel_nao_conclui`.

## 4. Validação antes da primeira escrita

- Falha potencial: inserir ou atualizar antes de concluir todas as validações
  poderia deixar dados parciais quando uma regra posterior falhasse.
- Regra: concluir todas as validações antes de abrir o bloco `with con:` e manter
  atualização de tarefa e histórico na mesma transação.
- Teste: `test_criterio_5_entrada_invalida_nao_grava_nada`.

## 5. Reabertura com justificativa em branco

- Falha potencial: aceitar `None`, string vazia ou apenas espaços na reabertura
  de tarefa concluída.
- Regra: usar `justificativa.strip()` e aceitar apenas reabertura para
  `em_andamento`.
- Teste: `test_criterio_4_reabertura_exige_justificativa_nao_vazia`.

## 6. Projeto arquivado continua legível

- Falha potencial: bloquear leituras junto com as escritas ou permitir alteração
  após o arquivamento.
- Regra: verificar `arquivado` apenas nas operações de escrita e manter
  `obter_tarefa`, `listar_tarefas` e `historico` disponíveis para membros.
- Teste: `test_criterio_6_projeto_arquivado_recusa_escrita_e_continua_legivel`.

## 7. Ordem cronológica do histórico

- Falha potencial: consultar o histórico sem ordenação explícita.
- Regra: ordenar por `historico.id`, que representa a ordem de inserção.
- Teste: `test_criterio_7_historico_registra_mudancas_em_ordem`.

## 8. SQL montado por interpolação no teste auxiliar

- Falha encontrada na revisão: o helper de contagem dos testes usava f-string
  para inserir o nome da tabela na consulta.
- Regra: usar um mapa de consultas constantes, evitando interpolação, conforme a
  convenção de consultas parametrizadas.
- Teste: toda a suíte exercita o helper corrigido.

## 9. Ambiguidades sem teste viram regressões silenciosas

- Falha potencial: decisões sobre membro duplicado, usuário inexistente e título
  com espaços poderiam ser alteradas sem intenção.
- Regra: registrar as decisões em `RELATORIO.md` e fixá-las em teste.
- Teste: `test_decisoes_de_ambiguidade_ficam_explicitas`.

## 10. Verificação Git indisponível

- Falha encontrada: o comando `git status` informou que o diretório não é um
  repositório Git nesta sessão.
- Regra: validar as alterações com `py_compile`, revisão manual e execução da
  suíte completa em vez de depender de `git diff`.