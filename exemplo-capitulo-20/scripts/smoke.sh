#!/usr/bin/env bash
# Teste de fumaça: sobe o aplicativo e percorre o caminho principal com dados fictícios.
# Requer os usuários de teste criados por "pnpm db:seed:teste".
set -euo pipefail
SUBIR="${SUBIR:-pnpm start}"
BASE="${BASE:-http://127.0.0.1:3000}"
SENHA="${SMOKE_SENHA:-senha-ficticia-de-teste}"

if curl -s -o /dev/null "$BASE/saude"; then
  echo "FALHA: já existe um servidor respondendo em $BASE" >&2
  exit 1
fi
corpo=$(mktemp)
registro=$(mktemp)
$SUBIR > "$registro" 2>&1 &
servidor=$!
trap 'kill "$servidor" 2>/dev/null || true; rm -f "$corpo" "$registro"' EXIT

for _ in $(seq 1 60); do
  curl -sf -o /dev/null "$BASE/saude" && break
  sleep 0.5
done

# pede <código esperado> <método> <rota> [token] [json]
pede() {
  local esperado=$1 metodo=$2 rota=$3 token=${4:-} dados=${5:-}
  local args=(-s -o "$corpo" -w '%{http_code}' -X "$metodo" "$BASE$rota"
    -H 'Content-Type: application/json')
  [ -n "$token" ] && args+=(-H "Authorization: Bearer $token")
  [ -n "$dados" ] && args+=(--data "$dados")
  local codigo
  codigo=$(curl "${args[@]}") || codigo="sem resposta"
  if [ "$codigo" != "$esperado" ]; then
    echo "FALHA: $metodo $rota devolveu $codigo, esperado $esperado" >&2
    exit 1
  fi
  echo "ok $codigo $metodo $rota"
}
campo() {
  node -e 'const o = JSON.parse(require("fs").readFileSync(0, "utf8"));
    process.stdout.write(String(o[process.argv[1]]))' "$1" < "$corpo"
}
entrar() {
  pede 200 POST /login "" "{\"email\":\"$1\",\"senha\":\"$SENHA\"}" >&2
  campo token
}

pede 200 GET /saude
admin=$(entrar admin@equipe-a.test)
fora=$(entrar admin@equipe-b.test)
pede 401 POST /login "" '{"email":"admin@equipe-a.test","senha":"errada"}'
pede 201 POST /projetos/1/tarefas "$admin" \
  '{"titulo":"Fumaça","responsavel_id":1,"prazo":"2030-01-10"}'
id=$(campo id)
pede 200 PATCH "/tarefas/$id" "$admin" '{"titulo":"Fumaça editada"}'
pede 200 POST "/tarefas/$id/estado" "$admin" '{"estado":"concluida"}'
pede 422 POST "/tarefas/$id/estado" "$admin" '{"estado":"em_andamento"}'
pede 200 GET "/tarefas/$id/historico" "$admin"
pede 404 GET "/tarefas/$id" "$fora"
pede 401 GET "/tarefas/$id"
echo "FUMAÇA: tudo certo"
