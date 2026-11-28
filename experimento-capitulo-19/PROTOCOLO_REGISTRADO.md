# Experimento 01: protocolo registrado antes das execuções (28/11/2026 10:31)

- Pergunta: estruturar a delegação (A a D) muda a taxa de aprovação numa suíte oculta, o tempo e os tokens?
- Tarefa: módulo de domínio de um aplicativo de tarefas (Python, SQLite). Todas as condições recebem as mesmas regras funcionais e assinaturas.
- A: pedido apenas. B: A mais AGENTS.md. C: B mais critérios de aceitação e 3 testes visíveis. D: C mais o contrato D.E.L.E.G.A.R.
- Modelo e harness: deepseek-flash por CodexSeek 1.1.0 (motor codex-cli 0.172.0), configuração padrão, sandbox workspace-write, sem intervenção humana, limite de 900 s.
- Repetições: 5 por condição, ordem sorteada dentro de cada bloco (semente 20261128). Ambiente: Windows 11, Python 3.14.10.
- Avaliação: suíte oculta de 20 testes (sha256 193a4715d417a271fcd1c5a2ee1e0313d3aa89cceadbb44a72692f25497a8d63), validada: 20/20 na referência e 0/20 no esqueleto.
- Métricas: testes aprovados, execuções com 20/20, segundos, tokens, arquivos protegidos alterados, relatório e testes próprios.
- Critério de leitura: com 5 repetições o resultado é exploratório; não haverá teste de significância. Publicar o resultado mesmo se desfavorável ao método.
- Ameaças conhecidas: um modelo, um harness, uma tarefa pequena, autor da suíte é o mesmo do método, tempo humano não medido; a sandbox permite leitura fora da pasta (o registro de eventos é verificado).

## Emenda de 28/11/2026 10:58
O primeiro bloco (A1 a D1, todos 20/20) rodou com as instruções globais do usuário injetadas pelo harness (`~/.codex/AGENTS.md`), o que contaminava a condição A. Foi descartado e preservado em `execucoes_descartadas_contaminadas/`. As cinco repetições válidas usam CODEX_HOME vazio. Tarefa, suíte, condições e métricas não mudaram.
