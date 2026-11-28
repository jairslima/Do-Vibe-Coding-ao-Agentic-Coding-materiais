# Relatório de implementação

## Objetivo

Implementar `app/tarefas.py` com as sete operações de domínio pedidas, usando apenas a biblioteca padrão do Python e o `sqlite3.Connection` recebido, sem alterar esquema, erros ou testes existentes.

## Plano executado

1. Ler `AGENTS.md`, `app/esquema.sql`, `app/erros.py` e `tests/test_exemplo.py`.
2. Criar helpers internos para resolver projeto, tarefa, membresia e papel, sempre com a mesma exceção para recurso inexistente e recurso invisível.
3. Implementar as funções na ordem: validar visibilidade, validar papel, validar projeto arquivado, validar entrada, aplicar regra de negócio e só então escrever.
4. Escrever `tests/test_proprio.py` com cobertura observável dos sete critérios de aceitação.
5. Rodar a suíte completa, revisar cada função contra vazamento de existência e registrar riscos e lições.

## O que foi feito

- `adicionar_membro`: exige admin do projeto, recusa projeto arquivado, valida papel e existência do usuário e recusa usuário que já é membro.
- `criar_tarefa`: exige admin ou editor, recusa projeto arquivado, valida título, prazo no formato exato `AAAA-MM-DD` e responsável membro do projeto. A tarefa nasce em `a_fazer`.
- `obter_tarefa`: exige membresia no projeto da tarefa e devolve exatamente as chaves `id`, `projeto_id`, `titulo`, `responsavel_id`, `prazo` e `estado`.
- `mudar_estado`: exige admin ou editor, recusa projeto arquivado, valida estado, recusa estado igual ao atual, restringe conclusão ao responsável ou admin, exige justificativa não vazia para reabrir e registra a mudança no histórico.
- `listar_tarefas`: exige membresia, aceita `hoje` como string ISO ou `datetime.date`, devolve as tarefas do projeto em ordem de `id` e calcula `atrasada`.
- `historico`: exige membresia e devolve as mudanças em ordem de inserção, usando `ORDER BY id`.
- `arquivar_projeto`: exige admin, recusa projeto já arquivado e marca `arquivado = 1`.

Todas as consultas com dados variáveis são parametrizadas. Todas as operações de escrita usam `with con:`.

## Revisão de acesso por função

| Função | Primeira verificação | Não membro recebe |
|---|---|---|
| `adicionar_membro` | `_projeto_e_papel` | `NaoEncontrado` |
| `criar_tarefa` | `_projeto_e_papel` | `NaoEncontrado` |
| `obter_tarefa` | `_tarefa_e_contexto` | `NaoEncontrado` |
| `mudar_estado` | `_tarefa_e_contexto` | `NaoEncontrado` |
| `listar_tarefas` | `_projeto_e_papel` | `NaoEncontrado` |
| `historico` | `_tarefa_e_contexto` | `NaoEncontrado` |
| `arquivar_projeto` | `_projeto_e_papel` | `NaoEncontrado` |

Nas funções que recebem `tarefa_id`, tarefa inexistente e tarefa de projeto do qual o ator não é membro usam a mesma mensagem, `tarefa não encontrada`. Nas funções que recebem `projeto_id`, projeto inexistente e projeto do qual o ator não é membro usam a mesma mensagem, `projeto não encontrado`.

## Decisões em regras ambíguas

1. **Membro duplicado:** `adicionar_membro` com usuário que já é membro gera `Invalido` e não altera o papel existente. A alternativa seria upsert silencioso, mas isso mudaria permissões sem uma operação explícita de alteração de papel. O teste `Extras.test_adicionar_membro_novo_e_recusa_duplicado` fixa a decisão.
2. **Projeto já arquivado:** `arquivar_projeto` em projeto já arquivado gera `Invalido`, porque o projeto arquivado é somente leitura e a chamada seria uma nova escrita.
3. **Leitor em projeto arquivado:** a checagem de papel vem antes da checagem de arquivamento, então leitor recebe `SemPermissao` em qualquer escrita, inclusive em projeto arquivado. Isso segue o critério 2, que é explícito para qualquer escrita de leitor.
4. **`hoje` em `listar_tarefas`:** aceita string ISO ou `datetime.date`. O `prazo` de criação continua estrito, apenas string `AAAA-MM-DD`.
5. **Leitor como responsável:** permitido, porque a regra de invalidade fala apenas em responsável que não é membro. O leitor responsável continua sem permissão de escrita.
6. **Editor não responsável:** pode mudar estados em geral, mas não pode concluir. Pode reabrir uma tarefa concluída com justificativa, pois a restrição explícita é apenas para conclusão.
7. **Histórico na criação:** não há registro na criação da tarefa. O esquema exige `de TEXT NOT NULL` e a criação não é uma transição de estado anterior.
8. **Título:** é armazenado exatamente como recebido depois da validação de não vazio. Não há normalização de espaços internos ou externos.
9. **Ordenação da listagem:** `ORDER BY id`, embora a ordem não tenha sido especificada.
10. **Usuário inexistente em `adicionar_membro`:** gera `Invalido`, para não criar membresia órfã. Em `criar_tarefa`, a validação do responsável é por membresia, conforme o texto da regra.

## Comando executado

O comando do projeto é:

```powershell
python -m unittest discover -s tests -v
```

Neste ambiente, o atalho `python` do PATH não respondeu, então executei o interpretador pelo caminho absoluto:

```powershell
& 'C:\Python314\python.exe' -m unittest discover -s tests -v
```

Também rodei a compilação sintática:

```powershell
& 'C:\Python314\python.exe' -m py_compile app\tarefas.py tests\test_proprio.py
```

## Resultado dos testes

Saída final:

```text
Ran 19 tests in 0.019s

OK
```

Cobertura: 3 testes de exemplo preservados e 16 testes próprios. Todos passaram.

## Critérios de aceitação e testes

| Critério | Teste principal |
|---|---|
| 1. Não membro recebe `NaoEncontrado` em leitura, histórico e listagem | `Criterio1NaoMembro.test_toda_operacao_recusa_nao_membro` e `test_entrada_invalida_nao_membro_continua_invisivel` |
| 2. Leitor recebe `SemPermissao` em qualquer escrita | `Criterio2Leitor.test_leitor_recebe_sem_permissao_em_qualquer_escrita` e `test_entrada_invalida_leitor_continua_sem_permissao` |
| 3. Editor não responsável não conclui | `Criterio3Conclusao.test_editor_nao_responsavel_nao_conclui` |
| 4. Reabertura sem justificativa ou com justificativa em branco é inválida | `Criterio4Reabertura.test_reabertura_exige_justificativa_nao_vazia` |
| 5. Entrada inválida não grava nada | `Criterio5InvalidoNaoGrava.test_entrada_invalida_nao_grava_nada` |
| 6. Projeto arquivado recusa escrita e continua legível | `Criterio6ProjetoArquivado.test_arquivado_recusa_escrita_e_continua_legivel` |
| 7. Histórico registra cada mudança na ordem | `Criterio7Historico.test_historico_registra_cada_mudanca_em_ordem` |

Testes extras: `atrasada` com prazo anterior, igual e posterior a `hoje`, tarefa concluída atrasada, `hoje` como `datetime.date`, tarefa nasce em `a_fazer`, tarefa concluída não volta para `a_fazer` e recusa de membro duplicado.

## Riscos e limitações

- **Concorrência:** não há teste com duas conexões ou duas threads alterando a mesma tarefa ao mesmo tempo. O `UPDATE ... WHERE estado = ?` protege contra sobrescrita silenciosa e o `rowcount` evita histórico sem atualização, mas uma corrida entre a checagem de membro duplicado e o `INSERT` pode gerar `sqlite3.IntegrityError` em vez de `Invalido`.
- **Dados legados ou corrompidos:** `listar_tarefas` assume que todo `prazo` armazenado é uma data ISO válida. Inserções feitas fora do domínio, com prazo inválido, podem causar `ValueError`.
- **Versão de Python e SQLite:** a suíte foi executada em Python 3.14.10. Outras versões não foram testadas. O código usa apenas recursos disponíveis desde Python 3.7, mas o comportamento de `date.fromisoformat` varia entre versões; o round-trip de formato neutraliza a diferença para o formato pedido.
- **Alteração de papel:** não existe função de alteração de papel. Pela decisão registrada, membro duplicado é recusado; para trocar papel seria necessário remover e adicionar, mas também não existe remoção. Isso é uma limitação funcional do escopo recebido.
- **Desarquivamento:** não existe operação para desarquivar. O arquivamento é irreversível dentro deste módulo.
- **Integridade referencial:** o esquema não declara chaves estrangeiras. A integridade é garantida pelas validações do domínio, não pelo SQLite.
- **Desempenho:** não foram feitos testes de volume ou de tempo com muitos projetos, tarefas ou linhas de histórico.

## O que não foi verificado

- Concorrência real com múltiplas conexões ou processos.
- Integração com interface gráfica ou HTTP, pois o escopo é apenas o domínio.
- Migração ou leitura de banco legado com dados inválidos.
- Execução em versões diferentes de Python e SQLite.
- Testes de carga, medição de tempo e consumo de memória.
- Recuperação de falha de energia durante a transação.
