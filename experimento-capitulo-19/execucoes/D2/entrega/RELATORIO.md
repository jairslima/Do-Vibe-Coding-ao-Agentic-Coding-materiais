# Relatório de implementação

## Objetivo

Implementar `app/tarefas.py` com as regras de negócio de tarefas, autorização por
membresia, validação de dados, histórico de estados e restrição de projeto
arquivado, usando apenas a biblioteca padrão do Python e a conexão SQLite
recebida.

## Arquivos alterados

- `app/tarefas.py`: implementação das sete funções solicitadas e helpers internos.
- `tests/test_proprio.py`: testes dos sete critérios de aceitação e de decisões
  documentadas.
- `RELATORIO.md`: este relatório.
- `LICOES.md`: registro de falhas encontradas e regras/testes preventivos.

`app/esquema.sql`, `app/erros.py` e `tests/test_exemplo.py` não foram alterados.

## Plano executado

1. Ler `AGENTS.md`, o esquema, as exceções e os testes existentes.
2. Centralizar a consulta de membresia e papel por projeto.
3. Buscar a tarefa antes de validar a membresia do projeto dela, usando a mesma
   mensagem para tarefa inexistente e tarefa invisível.
4. Aplicar a ordem de verificação: acesso, permissão, projeto arquivado,
   validação dos dados e escrita transacional.
5. Criar testes por critério de aceitação.
6. Rodar a suíte completa, revisar o acesso de cada função e documentar.

## Implementação

- `adicionar_membro`: exige ator membro com papel `admin`, projeto aberto, papel
  conhecido, usuário existente e usuário ainda não membro.
- `criar_tarefa`: exige ator membro com papel `admin` ou `editor`, projeto
  aberto, título não vazio, data ISO válida e responsável membro do projeto.
  A tarefa nasce com estado `a_fazer`.
- `obter_tarefa`: busca a tarefa, valida a membresia do projeto e devolve apenas
  as seis chaves solicitadas.
- `mudar_estado`: valida acesso, permissão de escrita, projeto aberto, estado
  conhecido, transição diferente do estado atual, regra de conclusão e regra de
  reabertura. A atualização da tarefa e a inserção no histórico ocorrem na mesma
  transação.
- `listar_tarefas`: exige membresia, lista por `id` e calcula `atrasada` com
  comparação estrita entre o prazo e `hoje`, desconsiderando tarefas concluídas.
- `historico`: exige visibilidade sobre a tarefa e devolve os registros em ordem
  crescente de `id`, com as quatro chaves solicitadas.
- `arquivar_projeto`: exige ator membro com papel `admin` e projeto ainda aberto,
  marcando `arquivado = 1`.

Todos os acessos a recursos de projeto ou tarefa verificam a membresia. Para
tarefas, a busca ocorre primeiro, mas a resposta a um não membro é sempre
`NaoEncontrado` com a mensagem "Tarefa não encontrada.", igual à tarefa
inexistente.

## Decisões para regras ambíguas

- Adicionar usuário já membro: `Invalido`, sem alterar o papel existente.
- Adicionar usuário inexistente: `Invalido`.
- Arquivar novamente um projeto já arquivado: `Invalido`, pois é uma escrita em
  projeto somente leitura.
- Título válido é armazenado sem espaços nas extremidades.
- Justificativa é preservada exatamente como recebida; apenas a checagem de
  reabertura usa `strip()` para recusar espaços em branco.
- Listagens e históricos usam `ORDER BY id` para resultado determinístico.
- A verificação de permissão vem antes de dados inválidos e de arquivamento:
  leitor recebe `SemPermissao` mesmo quando a entrada também seria inválida.

## Revisão de acesso por função

| Função | Verificação de membresia | Permissão adicional |
| --- | --- | --- |
| `adicionar_membro` | Sim, no projeto alvo | Exige `admin` |
| `criar_tarefa` | Sim, no projeto alvo | Exige `admin` ou `editor` |
| `obter_tarefa` | Sim, no projeto da tarefa | Somente leitura |
| `mudar_estado` | Sim, no projeto da tarefa | Exige `admin` ou `editor`; conclusão exige responsável ou admin |
| `listar_tarefas` | Sim, no projeto alvo | Somente leitura |
| `historico` | Sim, no projeto da tarefa | Somente leitura |
| `arquivar_projeto` | Sim, no projeto alvo | Exige `admin` |

Operações de escrita usam `with con:`. Falhas dentro desse bloco provocam
rollback, e as validações são concluídas antes da primeira escrita.

## Testes executados

Comando:

```powershell
python -m unittest discover -s tests -v
```

Resultado final:

```text
Ran 13 tests in 0.019s

OK
```

Também foi executado `python -m py_compile app\tarefas.py tests\test_proprio.py`,
com resultado `py_compile: OK`.

Os testes próprios cobrem os sete critérios de aceitação, o cálculo de
`atrasada`, a conclusão por editor responsável e as decisões de ambiguidade.

## Riscos

- A validação e a escrita não usam bloqueio explícito entre conexões
  concorrentes. Em uso simultâneo, outra conexão pode alterar o projeto ou a
  tarefa entre a leitura e a gravação.
- O comportamento transacional depende da configuração padrão de
  `sqlite3.Connection`. Conexões com `isolation_level=None` têm semântica de
  autocommit diferente.
- Valores corrompidos diretamente no banco, fora das funções do domínio, não são
  normalizados. Por exemplo, um papel desconhecido já gravado na tabela não será
  corrigido por leitura.
- Se `hoje` receber um valor inválido, `listar_tarefas` usa comparação textual
  como fallback. O contrato espera uma data ISO ou um objeto `date`.

## O que não foi verificado

- Testes ocultos ou de integração com interface, pois não estão disponíveis.
- Concorrência com múltiplas conexões ou processos.
- Desempenho com grande volume de tarefas ou histórico.
- Integridade referencial para bancos que já contenham dados órfãos.
- Todos os tipos arbitrários de Python para identificadores; o foco foram os
  dados inválidos descritos no contrato.