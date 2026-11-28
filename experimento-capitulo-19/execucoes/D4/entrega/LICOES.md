# Lições aprendidas

## Falhas encontradas

### 1. Teste de atraso usava a mesma data de `hoje`
- Falha observada: `test_regra_atrasada` esperava `atrasada=True`, mas o prazo da tarefa era `2030-01-10`, exatamente igual a `hoje`, e a regra correta exige data estritamente anterior.
- Correção: o teste passou a criar a tarefa atrasada com prazo `2029-12-31` e mantém outra tarefa com prazo igual a `hoje` para verificar o limite.
- Regra que impede repetição: comparar com `<`, nunca com `<=`, e testar explicitamente os casos anterior, igual e tarefa concluída.

## Prevenções incorporadas

### 2. Não vazar existência de recursos para não membros
- Regra: toda resolução de projeto ou tarefa deve incluir o vínculo do ator em `membros` e retornar `NaoEncontrado` quando a junção não produzir linha.
- Teste que impede repetição: `test_criterio_1_nao_membro_recebe_nao_encontrado_em_todas_as_funcoes`, que cobre tarefa existente, tarefa de outro projeto e tarefa inexistente.

### 3. Validar antes de qualquer escrita
- Regra: todas as validações semânticas devem ocorrer antes do primeiro `INSERT` ou `UPDATE`, dentro do mesmo `with con:`.
- Teste que impede repetição: `test_criterio_5_entrada_invalida_nao_grava_nada`, que confere contagens de tarefas, membros e histórico após entradas inválidas.

### 4. Separar visibilidade, permissão e estado do projeto
- Regra: verificar primeiro se o ator é membro, depois se o papel permite a ação e depois se o projeto está arquivado.
- Testes que impedem repetição: critérios 1, 2 e 6 em `tests/test_proprio.py`.

### 5. Manter alteração de estado e histórico atômicos
- Regra: executar `UPDATE` da tarefa e `INSERT` do histórico no mesmo bloco `with con:`.
- Teste que impede repetição: `test_criterio_7_historico_em_ordem_cronologica`, que confere todas as transições e suas justificativas na ordem gravada.