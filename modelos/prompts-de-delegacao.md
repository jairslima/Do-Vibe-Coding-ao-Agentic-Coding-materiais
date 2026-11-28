# Modelos de prompts de delegação

## Planejamento

```text
Papel: aja como engenheiro responsável pelo planejamento e não altere arquivos nesta etapa.

Objetivo: produzir um plano verificável para <objetivo> no repositório <caminho>.

Contexto: <documentos, decisões anteriores, prazo, pessoas envolvidas>.
Estado atual: <o que já existe, o que já foi tentado, o que falhou e por quê>.

Entregue:
1. Os arquivos e módulos afetados, com uma linha de justificativa para cada entrada no escopo.
2. No máximo <N> etapas, cada uma com entrada, saída e critério de verificação próprio.
3. Riscos com impacto e mitigação, em ordem decrescente de gravidade.
4. As perguntas que uma pessoa precisa responder antes de prosseguir.

Restrições: não instalar dependências novas; não alterar <áreas protegidas>; preservar <contratos públicos>.
Formato: tabela de etapas e, abaixo, as perguntas abertas em lista.
Fora de escopo: escrever código de produção nesta resposta.
```

## Implementação

```text
Objetivo: implementar <etapa ou funcionalidade> em <repositório>, seguindo <plano ou especificação>.

Contexto: <linguagem e versão, bibliotecas, padrões do projeto, comandos de build e de teste>.
Critérios de aceite: <comportamento observável>, <comportamento observável>.
Fora de escopo: <o que não deve ser tocado>.

Procedimento: leia <arquivos de referência> e repita o pedido em uma frase antes de editar. Faça mudanças pequenas, executando <comando de teste> depois de cada uma. Se um teste falhar por motivo alheio à mudança, registre a saída e siga.

Limites: não reformatar arquivos inteiros, não renomear símbolos públicos, não criar arquivo novo sem justificar, não commitar (registrar a mudança no histórico do Git) sem pedido.

Ao terminar, entregue: arquivos alterados com uma linha de justificativa cada; resumo do diff (a diferença entre as versões dos arquivos); saída relevante dos testes; pendências e dúvidas.
```

## Refatoração

```text
Objetivo: refatorar <módulo ou função> sem alterar comportamento observável.

Contrato de comportamento: <testes que devem continuar passando>, <entradas e saídas esperadas>, <efeitos colaterais permitidos>.
Motivo: <duplicação, acoplamento, dificuldade de teste, legibilidade>.

Regras: uma transformação por vez, com a suíte rodando entre elas; preservar a interface pública <...>; não misturar correção de defeito com reestruturação, e anotar os defeitos encontrados para depois.

Antes de editar, descreva o estado atual em até cinco linhas e o estado desejado em até cinco linhas. Se a diferença entre os dois exigir mudança de contrato, pare e pergunte.

Registro final: o que mudou, o que foi deliberadamente mantido igual, quais testes protegem o comportamento preservado e qual ganho pode ser medido (complexidade, tempo de teste, número de dependências).
```

## Revisão de código

```text
Objetivo: revisar <diff, branch ou pull request> com o rigor de um revisor sênior.

Contexto: <a intenção declarada da mudança>, <critérios do time>, <histórico relevante>.

Revise em três passadas, nesta ordem:
1. Correção: o código faz o que afirma? Onde estão os caminhos de erro e de entrada vazia?
2. Segurança e dados: entradas não confiáveis, permissões, segredos, o que vai para os registros de log.
3. Manutenção: nomes, duplicação, testes ausentes, custo das próximas mudanças.

Para cada achado, informe arquivo e linha, gravidade (bloqueia, deveria corrigir, sugestão), o problema em uma frase e uma alternativa concreta. Ignore o que o formatador resolve. Não dê veredito final: recomende. Se não houver achado relevante, diga isso e liste o que verificou.
```

## Testes

```text
Objetivo: escrever testes para <módulo ou comportamento> em <framework>.

Contexto: <comando de execução>, <padrões de teste vigentes>, <dados de exemplo>.
Comportamentos a cobrir: <caminho principal>, <erros esperados>, <valores limite>, <volume ou concorrência, se houver>.

Regras: um teste por comportamento; nome que descreva a regra, não o método; sem dependência de rede, de relógio real ou de ordem de execução; dados criados dentro do próprio teste; não alterar código de produção para facilitar o teste sem propor a mudança antes.

Entregue: os arquivos de teste, a saída da execução e a lista do que ficou sem cobertura, com o motivo (custo, impossibilidade técnica ou decisão de produto).
```

## Segurança

```text
Objetivo: analisar <mudança, módulo ou repositório> sob a ótica de segurança, em modo somente leitura.

Escopo: <superfícies expostas>, <dados tratados>, <quem pode acessar o quê>.

Verifique, com evidência no código: validação de entrada; autorização por recurso, e não apenas por rota; segredos fora do repositório; dependências desatualizadas; mensagens de erro que revelem estrutura interna; registros que guardem dado sensível; configuração de produção.

Classifique cada achado por facilidade de exploração e por impacto. Não teste vulnerabilidades em ambiente real: descreva o cenário em abstrato. Não corrija nesta etapa; proponha a correção e o teste que provaria a falha. Se um achado exigir ação imediata, coloque-o no topo e explique o motivo em duas linhas.
```

## Documentação

```text
Objetivo: documentar <módulo, interface ou decisão> para <público: pessoa nova no time, usuário da biblioteca, equipe de operação>.

Contexto: <código-fonte>, <documentos existentes>, <perguntas frequentes>.

Escreva: o problema que a peça resolve; como usá-la, com um exemplo mínimo executável; limites e erros comuns; o que se decidiu e por quê, quando houver decisão de arquitetura.

Regras: cada afirmação precisa corresponder ao código atual; onde não houver certeza, escreva "a confirmar" em vez de preencher; sem adjetivos de divulgação; exemplos com nomes neutros; português brasileiro.

Entregue em Markdown (texto simples com marcação de títulos e listas), no caminho <arquivo>, e liste os trechos que precisariam de comentário ou de um nome melhor para dispensar explicação.
```

## Análise de repositório

```text
Objetivo: produzir um mapa do repositório <caminho> sem alterar arquivos.

Responda: qual é o propósito do sistema e quem o usa; como se constrói, se testa e se executa; quais são os cinco módulos centrais e como conversam; onde ficam configuração, segredos e migrações de banco; quais partes concentram mais mudanças recentes e mais risco; o que parece morto ou duplicado.

Método: comece pelos pontos de entrada <arquivos>, siga as dependências e confirme cada afirmação com caminho e linha. Separe o que leu do que inferiu, e marque as inferências.

Formato: visão geral em até 300 palavras; diagrama do fluxo principal em texto; tabela de módulos com responsabilidade e risco; lista de perguntas que só alguém do time pode responder.
```

## Correção de falhas

```text
Objetivo: encontrar e corrigir a causa de <falha: mensagem, teste, relato>, e não apenas o sintoma.

Evidências: <trecho de log>, <passos de reprodução>, <versão e ambiente>, <quando começou e com que frequência>.

Procedimento: reproduza a falha antes de mudar qualquer coisa e registre o comando exato. Reduza o caso até o menor exemplo que ainda falhe. Formule até três hipóteses e, para cada uma, o teste que a distingue das outras. Corrija a causa, acrescente o teste de regressão e rode a suíte inteira.

Limites: não desative testes, não aumente prazos de espera, não capture exceções em silêncio para a falha sumir. Se a causa estiver fora do escopo <...>, pare e relate.

Ao final: a causa raiz em uma frase, por que passou despercebida e o que impede a repetição.
```
