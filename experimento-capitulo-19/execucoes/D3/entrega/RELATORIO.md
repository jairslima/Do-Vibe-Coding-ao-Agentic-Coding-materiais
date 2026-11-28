# Relatório de implementação

## Objetivo
Implementar `app/tarefas.py` conforme as regras de domínio, usando apenas a biblioteca padrão e a conexão SQLite recebida.

## O que foi feito
- Implementadas as sete funções públicas: `adicionar_membro`, `criar_tarefa`, `obter_tarefa`, `mudar_estado`, `listar_tarefas`, `historico` e `arquivar_projeto`.
- Centralizada a verificação de vínculo com o projeto em consultas com `JOIN` entre projeto, membro e tarefa.
- Toda operação de escrita usa `with con:`. A mudança de estado e a inserção no histórico ocorrem na mesma transação.
- Todas as consultas são parametrizadas.
- Validações de título, prazo, papel, estado, responsável e justificativa são feitas antes de qualquer escrita.
- `tests/test_proprio.py` cobre os sete critérios de aceitação, além do fluxo feliz de inclusão de membro e do cálculo de atraso.

## Decisões para ambiguidades
1. **Precedência dos erros:** vínculo com o projeto é verificado primeiro (`NaoEncontrado`), depois a permissão do papel (`SemPermissao`), depois o estado arquivado (`Invalido`) e por fim os demais dados (`Invalido`). Assim, não membros não descobrem recursos e leitores recebem `SemPermissao` em qualquer escrita.
2. **Criação de tarefa:** não gera registro no histórico, pois o histórico representa mudanças entre estados e a tarefa já nasce em `a_fazer`.
3. **Adicionar membro:** o usuário de destino deve existir em `usuarios` e ainda não ser membro do projeto. Usuário inexistente ou vínculo duplicado produzem `Invalido`.
4. **Formato de data:** `prazo` deve ser uma string no formato exato `AAAA-MM-DD` e representar uma data real. `hoje` aceita a mesma representação textual ou um `datetime.date`.
5. **Histórico:** é ordenado por `historico.id`, que representa a ordem de inserção, já que o esquema não possui coluna de data/hora.
6. **Texto preservado:** título e justificativa são validados com `strip()` para rejeitar conteúdo vazio, mas o texto original é armazenado.

## Comando executado
```text
python -m unittest discover -s tests -v
```

## Resultado dos testes
- 12 testes executados.
- 12 testes aprovados (`OK`).
- 3 testes de exemplo e 9 testes próprios.
- Cobertura explícita dos critérios 1 a 7 em `tests/test_proprio.py`.

## Riscos
- A verificação de autorização e a escrita são separadas por consultas; não há bloqueio explícito para concorrência entre dois processos. Em um cenário concorrente, o estado lido poderia mudar antes da atualização.
- O esquema não declara chaves estrangeiras. A integridade referencial é garantida apenas pelas regras implementadas no domínio.
- A política para vínculo duplicado foi definida como `Invalido`; o contrato não detalha se deveria haver atualização de papel.
- `row_factory` personalizado que não aceite acesso por índice não foi contemplado.

## O que não foi verificado
- Integração com interface gráfica ou outra camada de apresentação.
- Uso com banco SQLite persistente e múltiplas conexões simultâneas.
- Concorrência, bloqueios e desempenho com grandes volumes de dados.
- Compatibilidade com conexões que usem `row_factory` exótico.
