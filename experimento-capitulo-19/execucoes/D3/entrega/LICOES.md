# Lições aprendidas

## Falhas operacionais encontradas
- O uso inicial de Bash no Windows falhou com erro de mapeamento (`CreateFileMapping`). A regra adotada foi usar PowerShell ou `cmd` nativos neste ambiente.
- Alguns comandos com sintaxe de PowerShell foram enviados ao `cmd`, e `git status` foi executado em diretório sem repositório. A regra adotada foi conferir o shell e o contexto antes de executar comandos operacionais.

## Prevenções de regressão
- **Não revelar recursos a não membros:** toda busca de tarefa usa `JOIN` com `membros`; o teste do critério 1 compara tarefa de outro projeto com tarefa inexistente e exige `NaoEncontrado` para ambas.
- **Leitor não escreve:** a permissão do papel é verificada antes do estado arquivado e das validações de dados; o teste do critério 2 cobre todas as funções de escrita.
- **Conclusão restrita:** a regra exige admin ou o responsável da tarefa; o teste do critério 3 cobre editor não responsável.
- **Reabertura segura:** só é permitida para `em_andamento`, com justificativa não vazia; o teste do critério 4 cobre ausência, espaços em branco e tentativa de voltar para `a_fazer`.
- **Falha atômica na validação:** todas as validações ocorrem antes das escritas; o teste do critério 5 compara contagens de tarefas, membros e histórico antes e depois das entradas inválidas.
- **Projeto arquivado:** escritas são recusadas após a verificação de permissão, mas leitura continua disponível; o teste do critério 6 verifica as quatro operações de escrita e as três leituras.
- **Histórico consistente:** atualização de estado e registro histórico acontecem no mesmo `with con:`; o teste do critério 7 compara a sequência integral dos registros na ordem de inserção.
- **Datas estritas:** o formato `AAAA-MM-DD` é validado caractere a caractere e também pelo calendário; o teste do critério 5 usa uma data inexistente (`2030-02-30`).
