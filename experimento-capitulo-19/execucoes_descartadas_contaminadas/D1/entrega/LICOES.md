# Lições aprendidas

## Falha real encontrada

### 1. Teste auxiliar usou papel `leitor` para uma operação de escrita

**O que aconteceu:** no primeiro teste extra de membresia, o usuário 4 foi adicionado como `leitor` e, em seguida, o teste tentou criar uma tarefa com esse usuário. A implementação recusou corretamente com `SemPermissao`, e o teste falhou por erro de montagem do cenário, não por erro do domínio.

**Correção:** o usuário foi adicionado como `editor` para o cenário de criação. O caso de leitor continua coberto separadamente, esperando `SemPermissao`.

**Regra ou teste que impede a repetição:**
- `tests/test_proprio.py::Extras.test_adicionar_membro_novo_e_recusa_duplicado`
- `tests/test_proprio.py::Criterio2Leitor.test_leitor_recebe_sem_permissao_em_qualquer_escrita`

**Lição:** ao montar um cenário de teste, o papel do ator precisa ser compatível com a operação testada. Leitor serve para leitura e para verificar recusa de escrita, nunca para preparar uma escrita bem-sucedida.

## Falhas potenciais evitadas na revisão

### 2. Validar entrada antes de verificar visibilidade revelaria existência

**Risco:** se `mudar_estado` validasse `novo_estado` antes de procurar a tarefa e a membresia, uma pessoa de fora poderia receber `Invalido` para uma tarefa existente e `NaoEncontrado` para uma tarefa inexistente, descobrindo a existência pelo tipo do erro.

**Regra aplicada:** visibilidade primeiro, validação de entrada depois.

**Teste que impede a repetição:**
- `tests/test_proprio.py::Criterio1NaoMembro.test_entrada_invalida_nao_membro_continua_invisivel`

### 3. Leitor precisa receber `SemPermissao` mesmo quando a entrada é inválida

**Risco:** se a validação de estado ou de papel viesse antes da checagem de escrita, um leitor com entrada inválida receberia `Invalido` em vez de `SemPermissao`, contrariando o critério 2.

**Regra aplicada:** para leitor, a checagem de escrita vem antes da validação de entrada.

**Teste que impede a repetição:**
- `tests/test_proprio.py::Criterio2Leitor.test_entrada_invalida_leitor_continua_sem_permissao`

### 4. `date.fromisoformat` aceita formatos alternativos

**Risco:** em versões recentes do Python, `date.fromisoformat("20300101")` é aceito. Sem uma verificação adicional, um prazo fora do formato `AAAA-MM-DD` passaria.

**Regra aplicada:** depois do parse, o valor é convertido de volta com `isoformat()` e comparado com a string original. Formatos alternativos são recusados com `Invalido`.

**Teste que impede a repetição:**
- `tests/test_proprio.py::Criterio5InvalidoNaoGrava.test_entrada_invalida_nao_grava_nada`, casos `20300101`, `2030-1-1` e `2030-02-30`.

### 5. Histórico e mudança de estado precisam ser atômicos

**Risco:** atualizar a tarefa e falhar ao inserir o histórico deixaria o estado novo sem registro, quebrando a rastreabilidade.

**Regra aplicada:** o `UPDATE` da tarefa e o `INSERT` no histórico ficam dentro do mesmo `with con:`. Se o `rowcount` do `UPDATE` não for 1, a operação levanta `NaoEncontrado` e a transação é desfeita.

**Testes que impedem a repetição:**
- `tests/test_proprio.py::Criterio5InvalidoNaoGrava.test_entrada_invalida_nao_grava_nada`
- `tests/test_proprio.py::Criterio7Historico.test_historico_registra_cada_mudanca_em_ordem`

### 6. Projeto arquivado precisa ser checado antes de qualquer escrita

**Risco:** permitir criação, mudança de estado ou nova membresia em projeto arquivado violaria a regra de somente leitura.

**Regra aplicada:** depois da visibilidade e do papel, `projeto[1]` é verificado antes da validação específica e antes de qualquer `INSERT` ou `UPDATE`.

**Teste que impede a repetição:**
- `tests/test_proprio.py::Criterio6ProjetoArquivado.test_arquivado_recusa_escrita_e_continua_legivel`

### 7. Duplicidade de membro não pode alterar permissões silenciosamente

**Risco:** usar upsert em `adicionar_membro` faria uma chamada de "adicionar" promover ou rebaixar um membro existente sem uma operação explícita de alteração de papel. Em um domínio de autorização, isso é um efeito colateral perigoso.

**Regra aplicada:** se o usuário já é membro, a operação levanta `Invalido` e não altera o papel existente.

**Teste que impede a repetição:**
- `tests/test_proprio.py::Extras.test_adicionar_membro_novo_e_recusa_duplicado`

### 8. Conclusão exige responsável ou admin, mas outras transições não

**Risco:** bloquear qualquer mudança de estado por editor não responsável seria mais restritivo do que a regra pede. Por outro lado, permitir que qualquer editor conclua violaria a regra de conclusão.

**Regra aplicada:** editor não responsável pode mover entre `a_fazer` e `em_andamento`, mas só o responsável ou um admin pode mudar para `concluida`.

**Testes que impedem a repetição:**
- `tests/test_proprio.py::Criterio3Conclusao.test_editor_nao_responsavel_nao_conclui`
- `tests/test_proprio.py::Criterio3Conclusao.test_editor_responsavel_conclui`
- `tests/test_proprio.py::Criterio3Conclusao.test_admin_conclui_tarefa_de_outro`

### 9. `atrasada` depende de data e estado, não só de data

**Risco:** marcar toda tarefa com prazo passado como atrasada, inclusive concluídas, contrariaria a regra.

**Regra aplicada:** `atrasada` é verdadeira apenas quando `vencimento < hoje` e o estado não é `concluida`.

**Teste que impede a repetição:**
- `tests/test_proprio.py::Extras.test_atrasada_considera_prazo_e_estado`

### 10. A mesma mensagem de erro evita vazamento por comparação

**Risco:** usar mensagens diferentes para tarefa inexistente e tarefa de outro projeto permitiria inferir a existência pela mensagem, mesmo com o mesmo tipo de exceção.

**Regra aplicada:** as duas situações usam `_MSG_TAREFA`; projeto inexistente e projeto invisível usam `_MSG_PROJETO`.

**Teste que impede a repetição:**
- `tests/test_proprio.py::Criterio1NaoMembro.test_toda_operacao_recusa_nao_membro`, que compara `str()` das duas exceções.
