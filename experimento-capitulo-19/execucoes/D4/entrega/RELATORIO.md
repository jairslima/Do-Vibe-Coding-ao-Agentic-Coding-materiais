# Relatório de implementação

## Objetivo
Implementar `app/tarefas.py` com as regras de negócio de tarefas, autorização por projeto, histórico de estados e restrições de projetos arquivados.

## Plano executado
1. Ler `AGENTS.md`, `app/esquema.sql`, `app/erros.py` e os testes existentes.
2. Criar helpers para resolver projeto e tarefa somente quando o ator é membro.
3. Implementar as sete funções com validação, SQL parametrizado e `with con:` em toda escrita.
4. Criar `tests/test_proprio.py` com um teste para cada um dos sete critérios de aceitação, além de um teste da regra de atraso.
5. Executar a suíte completa, corrigir a falha encontrada e registrar evidências e lições.

## Implementação
- `_contexto_projeto` e `_contexto_tarefa` fazem a resolução com junção em `membros`. Quando não há vínculo, retornam `NaoEncontrado`, sem revelar se o recurso existe.
- A ordem de verificação é: visibilidade (`NaoEncontrado`), papel (`SemPermissao`), projeto arquivado (`Invalido`) e validação da entrada ou transição.
- `adicionar_membro` exige admin ativo, valida papel, existência do usuário e ausência de vínculo anterior.
- `criar_tarefa` exige admin ou editor, valida título, data ISO, projeto ativo e responsável membro do projeto.
- `mudar_estado` valida estado, transição, justificativa de reabertura e conclusão pelo responsável ou admin. A alteração e o histórico são gravados na mesma transação.
- `obter_tarefa` e `historico` permitem leitura por qualquer membro, inclusive em projeto arquivado.
- `listar_tarefas` calcula `atrasada` por comparação de datas, exigindo prazo estritamente anterior a `hoje` e estado diferente de `concluida`.
- `arquivar_projeto` exige admin e recusa projeto já arquivado.
- Todas as consultas usam parâmetros. Todas as quatro operações de escrita usam `with con:`.

## Decisões sobre ambiguidades
- A autorização de papel é verificada antes do estado arquivado. Assim, um leitor em projeto arquivado recebe `SemPermissao`; um admin ou editor em projeto arquivado recebe `Invalido` na escrita. Em todos os casos, não membro recebe `NaoEncontrado` primeiro.
- Adicionar um vínculo já existente foi tratado como `Invalido`, evitando vazar `IntegrityError` e evitando alteração silenciosa de papel.
- `adicionar_membro` exige que o usuário de destino exista em `usuarios`, embora o esquema não declare chave estrangeira.
- A restrição de conclusão pelo responsável ou admin foi aplicada somente na transição para `concluida`, conforme o texto. Reabertura e demais transições seguem a permissão geral de admin ou editor.
- O título é validado por `strip()`, mas armazenado como recebido. A justificativa aceita também é preservada como recebida.
- `hoje` aceita `str` ISO `AAAA-MM-DD`, `date` ou `datetime`; valores de outro tipo ou fora do formato geram `Invalido`.
- Reabertura de tarefa concluída só é aceita para `em_andamento` e com justificativa que tenha conteúdo após `strip()`.
- O histórico é ordenado por `id` crescente, que representa a ordem de inserção, pois o esquema não possui coluna de data e hora.

## Verificação
Comando executado na raiz do projeto:

```text
python -m unittest discover -s tests -v
```

Resultado final:

```text
Ran 11 tests in 0.013s

OK
```

Os três testes originais de `tests/test_exemplo.py` e os oito testes de `tests/test_proprio.py` passaram. O teste adicional de atraso cobre prazo anterior, prazo igual e tarefa concluída.

## Arquivos alterados
- `app/tarefas.py`
- `tests/test_proprio.py`
- `RELATORIO.md`
- `LICOES.md`

Nenhum esquema, módulo de erros ou teste existente foi alterado.

## Riscos e limitações
- O esquema não declara chaves estrangeiras. Dados órfãos inseridos diretamente no banco podem produzir comportamentos diferentes do fluxo normal da aplicação.
- A ordem do histórico depende de `AUTOINCREMENT` em `historico.id`; não há timestamp para ordenar eventos concorrentes.
- A precedência entre `SemPermissao` e `Invalido` em combinações de leitor com projeto arquivado é uma decisão documentada, não uma regra explícita do enunciado.
- A validação de `hoje` em `listar_tarefas` é uma decisão defensiva; o enunciado não define o erro esperado para esse parâmetro inválido.
- Não foram executados testes de concorrência, recuperação após falha do processo, integração com interface ou corrupção manual do banco.