#!/usr/bin/env bash
# Verifica o gancho e o teste de fumaça do exemplo do capítulo 20.
cd "$(dirname "$0")/.." || exit 1
falhas=0
caso() {
  local esperado=$1 json=$2
  printf '%s' "$json" | bash .claude/hooks/protege-arquivos.sh 2>/dev/null
  local r=$?
  if [ "$r" = "$esperado" ]; then echo "ok   saída $r  $json"
  else echo "ERRO saída $r (esperado $esperado)  $json"; falhas=1; fi
}
for p in '.env' '/home/m/tarefas/.env' 'config/.env.local' '.git/config' '.GIT/hooks/x' \
         'docs/SPEC.md' 'docs/x/../SPEC.md' '.claude/settings.json' 'pnpm-lock.yaml'; do
  caso 2 "{\"tool_input\":{\"file_path\":\"$p\"}}"
done
windows=$(node -e 'const b=String.fromCharCode(92);process.stdout.write(JSON.stringify({tool_input:{file_path:["C:","proj","tarefas",".env"].join(b)}}))')
caso 2 "$windows"
for p in 'src/app.ts' 'docs/PROGRESS.md' 'src/environment.ts' '.github/workflows/ci.yml'; do
  caso 0 "{\"tool_input\":{\"file_path\":\"$p\"}}"
done
caso 2 'isto nao e json'
caso 2 '{"tool_input":{}}'
echo "--- fumaça contra o servidor de apoio"
SUBIR="node apoio/servidor_minimo.mjs" bash scripts/smoke.sh || falhas=1
sleep 1
echo "--- fumaça com isolamento quebrado (deve falhar)"
if FALHA=isolamento SUBIR="node apoio/servidor_minimo.mjs" bash scripts/smoke.sh; then
  echo "ERRO: a quebra não foi detectada"; falhas=1
else
  echo "ok: a quebra de isolamento foi detectada"
fi
echo "RESULTADO: falhas=$falhas"
