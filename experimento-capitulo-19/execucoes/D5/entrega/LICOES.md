# Lições

## Falhas de teste
Nenhuma falha ocorreu na execução final da suíte. Foram executados 10 testes e todos passaram.

## Riscos identificados e proteções
- `date.fromisoformat` aceita formatos além de `AAAA-MM-DD` em versões recentes do Python. A regra impede a repetição com uma expressão regular estrita antes da conversão, verificada em `test_5_entrada_invalida_nao_grava_nada`.
- Consultar apenas a tarefa poderia revelar a diferença entre tarefa inexistente e tarefa de projeto alheio. A regra impede a repetição com a junção obrigatória à tabela `membros` em `_buscar_tarefa_para_membro`, verificada em `test_1_nao_membro_recebe_nao_encontrado_em_todas_as_operacoes`.
- Validar dados depois de escrever poderia deixar registros parciais. A regra impede a repetição concentrando as validações antes da transação e usando `with con:` para atualização e histórico, verificada em `test_5_entrada_invalida_nao_grava_nada`.
- Tratar leitor como membro comum poderia permitir escrita. A regra impede a repetição exigindo `admin` ou `editor` em toda escrita, verificada em `test_2_leitor_recebe_sem_permissao_em_qualquer_escrita`.
- Permitir conclusão por qualquer editor violaria a responsabilidade definida. A regra impede a repetição comparando o ator ao responsável ou exigindo papel admin, verificada em `test_3_editor_que_nao_e_responsavel_nao_conclui`.
- Permitir reabertura silenciosa perderia o motivo da mudança. A regra impede a repetição exigindo destino `em_andamento` e justificativa com conteúdo, verificada em `test_4_reabertura_exige_justificativa_nao_vazia`.
- Escritas em projeto arquivado poderiam alterar dados históricos. A regra impede a repetição verificando `arquivado` antes de cada escrita, mantendo as leituras disponíveis, verificada em `test_6_projeto_arquivado_recusa_escrita_e_continua_legivel`.
- Ordenar histórico por outro campo poderia embaralhar transições com o mesmo instante. A regra impede a repetição ordenando pelo `id` autoincremental, verificada em `test_7_historico_registra_mudancas_em_ordem_cronologica`.