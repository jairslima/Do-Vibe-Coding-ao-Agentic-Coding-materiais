# Lições aprendidas

## Falhas operacionais

- O primeiro comando de leitura usou `bash.exe` no ambiente Windows e terminou com erro de mapeamento do processo. Regra adotada: usar `powershell` explicitamente nas chamadas e repetir a leitura no shell correto.
- A política do ambiente bloqueou remoção recursiva de `__pycache__`. Regra adotada: validar caminhos dentro do workspace e remover somente arquivos e diretórios vazios explicitamente conhecidos.
- O diretório não possui repositório Git, portanto `git status` não pôde ser usado para revisar alterações. Regra adotada: conferir a árvore e os arquivos diretamente antes da entrega.

## Falhas funcionais

- Nenhuma falha funcional foi observada na execução final da suíte.

## Regras que previnem regressões

- Toda função deve verificar vínculo com o projeto antes de validar dados de entrada, evitando revelar existência de recursos.
- Não membro deve receber sempre `NaoEncontrado`; membro leitor deve receber `SemPermissao` em escritas.
- Toda validação deve ocorrer antes de qualquer `INSERT` ou `UPDATE`, e toda escrita composta deve permanecer dentro de `with con:`.
- Estado e histórico devem ser gravados na mesma transação.
- Projeto arquivado deve ser verificado depois da autorização e antes da escrita.
- A suíte `tests/test_proprio.py` fixa um teste por critério de aceitação, além da listagem com atraso.
