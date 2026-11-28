# Relatório de implementação

## Plano executado
1. Ler `AGENTS.md`, `app/esquema.sql`, `app/erros.py`, `app/tarefas.py` e os testes existentes.
2. Criar auxiliares de validação de data, vínculo com projeto e autorização.
3. Implementar as leituras com junção entre tarefa e membro do projeto.
4. Implementar as escritas com todas as validações antes da transação e com histórico atômico.
5. Criar um teste próprio para cada critério de aceitação e executar a suíte completa.

## Implementação
- `adicionar_membro`: exige membro admin, rejeita projeto arquivado, papel desconhecido, usuário inexistente e associação duplicada.
- `criar_tarefa`: exige membro admin ou editor, valida título, data ISO real e responsável membro do projeto.
- `obter_tarefa`: exige vínculo do ator com o projeto da tarefa e devolve apenas os campos do contrato.
- `mudar_estado`: exige admin ou editor, valida a transição, restringe a conclusão e exige justificativa não vazia na reabertura.
- `listar_tarefas`: exige vínculo, ordena por `id` e calcula `atrasada` pela comparação da data com `hoje`.
- `historico`: exige vínculo e ordena pelo `id` crescente do histórico.
- `arquivar_projeto`: exige admin e recusa novo arquivamento de projeto já arquivado.

Todas as consultas usam parâmetros. As escritas usam `with con:` e a alteração de estado grava tarefa e histórico na mesma transação.

## Decisões para pontos ambíguos
- A ordem das verificações é: vínculo com o projeto, papel do ator, projeto arquivado e validação dos demais dados. Assim, não membro sempre recebe `NaoEncontrado`, leitor sempre recebe `SemPermissao` em escrita, e membro autorizado recebe `Invalido` em projeto arquivado.
- Título válido é armazenado sem espaços nas extremidades.
- A justificativa é preservada como recebida. Apenas a reabertura exige que ela contenha algum caractere não branco.
- Adicionar usuário inexistente ou membro já existente foi tratado como `Invalido`, para evitar dados inconsistentes e vazamento de `IntegrityError`.
- Arquivar novamente um projeto já arquivado foi tratado como `Invalido`, pois é uma escrita em projeto somente leitura.
- A criação da tarefa não gera histórico. O histórico registra somente mudanças de estado.
- A conclusão direta de `a_fazer` para `concluida` é permitida se o ator for responsável ou admin. As regras não exigem passagem por `em_andamento`.
- Qualquer admin ou editor membro pode reabrir uma tarefa concluída, desde que o destino seja `em_andamento` e a justificativa não seja vazia.
- `hoje` pode ser uma string ISO ou um `date`; a comparação de atraso usa o formato ISO.
- Qualquer membro, inclusive leitor, pode ser responsável por uma tarefa, mas leitor continua sem permissão para mudar estado.

## Critérios de aceitação e testes
1. Não membro recebe `NaoEncontrado` em todas as funções: `test_1_nao_membro_recebe_nao_encontrado_em_todas_as_operacoes`.
2. Leitor recebe `SemPermissao` em qualquer escrita: `test_2_leitor_recebe_sem_permissao_em_qualquer_escrita`.
3. Editor não responsável não conclui tarefa: `test_3_editor_que_nao_e_responsavel_nao_conclui`.
4. Reabertura sem justificativa ou com justificativa em branco é recusada: `test_4_reabertura_exige_justificativa_nao_vazia`.
5. Entrada inválida não grava nada: `test_5_entrada_invalida_nao_grava_nada`.
6. Projeto arquivado recusa escrita e continua legível: `test_6_projeto_arquivado_recusa_escrita_e_continua_legivel`.
7. Histórico mantém a ordem cronológica: `test_7_historico_registra_mudancas_em_ordem_cronologica`.

## Revisão de autorização
- `adicionar_membro`, `criar_tarefa`, `listar_tarefas` e `arquivar_projeto` chamam `_buscar_vinculo` antes de qualquer decisão de papel ou escrita.
- `obter_tarefa`, `mudar_estado` e `historico` chamam `_buscar_tarefa_para_membro`, que junta a tarefa à tabela `membros` pelo ator. Tarefa inexistente e tarefa de outro projeto retornam `None` e produzem o mesmo `NaoEncontrado`.
- As consultas de responsável e de histórico só são executadas depois da autorização de acesso.

## Verificação
Comando executado:

```text
python -m unittest discover -s tests -v
```

Resultado: 10 testes executados, todos aprovados, em 0.014s. Inclui os 3 testes de exemplo e os 7 testes próprios dos critérios.

## Riscos e itens não verificados
- Não foram executados testes de concorrência entre duas conexões. A atualização de estado verifica a transição por `id` e estado anterior, mas o arquivamento e a autorização são lidos antes da transação.
- Não foram testados bancos com dados preexistentes inconsistentes, como vínculos órfãos ou papéis desconhecidos.
- Não foi definido comportamento específico de interface para `hoje` malformado. A listagem converte o valor para texto e compara em ordem ISO.
- As decisões sobre membro duplicado, usuário inexistente e novo arquivamento estão documentadas acima, mas não estavam explícitas no pedido.