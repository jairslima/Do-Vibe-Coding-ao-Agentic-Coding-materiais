# Relatório de implementação

## Objetivo

Implementar `app/tarefas.py` com as regras de negócio, autorização e persistência descritas no pedido, usando apenas a biblioteca padrão do Python e o `sqlite3.Connection` recebido.

## Plano executado

1. Leitura de `AGENTS.md`, `app/esquema.sql`, `app/erros.py` e `tests/test_exemplo.py`.
2. Centralização da verificação de membro em consultas parametrizadas que não distinguem projeto inexistente de projeto invisível.
3. Implementação das sete funções, com validação antes das escritas e histórico na mesma transação da mudança de estado.
4. Criação de testes em `tests/test_proprio.py`, um por critério de aceitação, mais um teste de listagem e atraso.
5. Execução da suíte completa e revisão final de autorização e transações.

## Implementação

- `adicionar_membro`: exige admin, recusa projeto arquivado, valida papel, existência do usuário e duplicidade.
- `criar_tarefa`: exige admin ou editor, valida título, data ISO estrita e responsável membro do projeto. Sempre grava `a_fazer`.
- `obter_tarefa`: retorna somente tarefas de projetos em que o ator é membro.
- `mudar_estado`: exige admin ou editor, valida estado e transições, restringe conclusão ao responsável ou admin, exige justificativa na reabertura e grava estado e histórico atomicamente.
- `listar_tarefas`: retorna o contrato solicitado e calcula `atrasada` com comparação ISO.
- `historico`: retorna os registros em ordem de `id`, que representa a ordem de ocorrência.
- `arquivar_projeto`: exige admin e marca o projeto como arquivado.

Todas as escritas usam `with con:`. Todas as consultas usam parâmetros `?`.

## Decisões para regras ambíguas

- Membro duplicado ou usuário inexistente ao adicionar membro produz `Invalido`.
- O título é armazenado após `strip`, mas a validação aceita somente texto não vazio.
- Transições não proibidas explicitamente são aceitas. A restrição de conclusão é aplicada literalmente: responsável ou admin. Reabertura pode ser feita por admin ou editor, desde que o destino seja `em_andamento` e exista justificativa não vazia.
- `hoje` aceita `datetime.date` ou string estrita `AAAA-MM-DD`.
- Em caso de conflito entre um projeto arquivado e um ator sem permissão, a autorização é verificada primeiro. Não membro recebe `NaoEncontrado`; membro leitor recebe `SemPermissao`; membro autorizado recebe `Invalido` pela arquivamento.

## Testes

Comando executado:

```text
python -m unittest discover -s tests -v
```

Resultado final:

```text
Ran 11 tests in 0.014s

OK
```

Os três testes de exemplo e os oito testes próprios passaram. Os testes próprios cobrem os sete critérios de aceitação, listagem com atraso e contrato das chaves retornadas.

## Critérios de aceitação

1. Coberto por `test_1_nao_membro_recebe_nao_encontrado_em_todas_as_funcoes`.
2. Coberto por `test_2_leitor_recebe_sem_permissao_em_qualquer_escrita`.
3. Coberto por `test_3_editor_nao_responsavel_nao_conclui`.
4. Coberto por `test_4_reabertura_exige_justificativa_nao_vazia`.
5. Coberto por `test_5_entrada_invalida_nao_grava_nada`.
6. Coberto por `test_6_projeto_arquivado_recusa_escrita_e_continua_legivel`.
7. Coberto por `test_7_historico_registra_mudancas_na_ordem`.

## Riscos e itens não verificados

- Não foram executados testes de concorrência. Consultas de contexto e escritas são feitas em sequência; uma alteração concorrente entre a leitura e a transação de escrita não foi exercitada.
- O esquema não declara chaves estrangeiras nem `CHECK` para papéis e estados. A consistência depende desta camada de domínio.
- Não foram verificados volumes grandes de dados nem desempenho dos índices, pois o esquema não pode ser alterado.
- A decisão de permitir transições não proibidas, como qualquer estado diferente para outro estado válido, não está detalhada além das restrições explícitas do enunciado.
- A suíte foi executada localmente com SQLite em memória e com o Python disponível no ambiente.

## Arquivos alterados

- `app/tarefas.py`
- `tests/test_proprio.py`
- `RELATORIO.md`
- `LICOES.md`
