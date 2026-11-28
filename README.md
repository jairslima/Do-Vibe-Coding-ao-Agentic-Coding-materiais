# Do Vibe Coding ao Agentic Coding: materiais complementares

Materiais do livro *Do Vibe Coding ao Agentic Coding: A revolução da programação na era dos agentes de inteligência artificial*, de Jair Lima.

| Pasta | Conteúdo |
|---|---|
| `modelos/` | Modelos de prompts de delegação e de arquivos de projeto |
| `exemplo-capitulo-20/` | Especificação, configuração, gancho de proteção e teste de fumaça |
| `experimento-capitulo-19/` | Protocolo, pedidos por condição, suíte de testes, referência e resultados |
| `diagramas/` | Figuras do livro em PNG e Mermaid |

## Como verificar

```bash
cd experimento-capitulo-19 && python experimento.py validar
cd exemplo-capitulo-20 && bash apoio/testar.sh   # requer bash, curl e Node
```

O teste de fumaça foi verificado contra um servidor mínimo (`apoio/`), não contra um aplicativo completo.
O experimento é pequeno, de uma única tarefa, e não demonstra superioridade de método.

## Segurança

As pastas `entrega/` contêm código produzido por agentes durante o experimento. Leia antes de executar e use um ambiente descartável.

## Licença

MIT. Copyright (c) 2026 Jair Lima. O texto do livro não faz parte deste repositório.

## Créditos

**Autor:** Jair Lima. **Revisão:** Jair Lima.
