#!/usr/bin/env bash
# Impede a edição de arquivos protegidos. Saída 2 bloqueia a ferramenta.
# Se o caminho não puder ser lido, bloqueia também (falha fechada).
set -u
caminho=$(node -e '
let d = "";
process.stdin.on("data", c => d += c).on("end", () => {
  try {
    const p = JSON.parse(d).tool_input.file_path;
    if (typeof p !== "string" || !p) process.exit(1);
    const barra = String.fromCharCode(92);
    process.stdout.write(require("path").posix.normalize(p.split(barra).join("/")));
  } catch { process.exit(1); }
});') || { echo "Bloqueado: não foi possível ler o caminho do arquivo." >&2; exit 2; }

minusculo=$(printf '%s' "$caminho" | tr '[:upper:]' '[:lower:]')
case "/$minusculo" in
  */.env|*/.env.*|*/.git/*|*/.claude/*|*/pnpm-lock.yaml|*/docs/spec.md)
    echo "Bloqueado: $caminho é protegido. Peça a mudança a uma pessoa." >&2
    exit 2 ;;
esac
exit 0
