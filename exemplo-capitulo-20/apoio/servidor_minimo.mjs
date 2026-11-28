// Servidor em memória usado só para verificar o smoke.sh (Do Vibe Coding ao Agentic Coding by Jair Lima).
import http from "node:http";

const SENHA = "senha-ficticia-de-teste";
const usuarios = {
  "admin@equipe-a.test": { id: 1, projetos: [1] },
  "admin@equipe-b.test": { id: 2, projetos: [2] },
};
const sessoes = new Map();
const tarefas = new Map();
const FALHA = process.env.FALHA === "isolamento";

http.createServer((req, res) => {
  let d = "";
  req.on("data", c => (d += c)).on("end", () => {
    const fim = (c, o = {}) => {
      res.writeHead(c, { "Content-Type": "application/json" });
      res.end(JSON.stringify(o));
    };
    const j = d ? JSON.parse(d) : {};
    if (req.url === "/saude") return fim(200);
    if (req.url === "/login") {
      const u = usuarios[j.email];
      if (!u || j.senha !== SENHA) return fim(401);
      const t = `t${sessoes.size + 1}`;
      sessoes.set(t, u);
      return fim(200, { token: t });
    }
    const u = sessoes.get((req.headers.authorization || "").slice(7));
    if (!u) return fim(401);
    if (req.url === "/projetos/1/tarefas") {
      if (!u.projetos.includes(1)) return fim(404);
      const id = tarefas.size + 1;
      tarefas.set(id, { ...j, id, projeto: 1, estado: "a_fazer", hist: [] });
      return fim(201, { id });
    }
    const m = req.url.match(/^\/tarefas\/(\d+)(\/estado|\/historico)?$/);
    const t = m && tarefas.get(Number(m[1]));
    if (!t || (!FALHA && !u.projetos.includes(t.projeto))) return fim(404);
    if (m[2] === "/estado") {
      if (t.estado === "concluida" && !j.justificativa) return fim(422);
      t.hist.push([t.estado, j.estado]);
      t.estado = j.estado;
      return fim(200);
    }
    if (m[2] === "/historico") return fim(200, { itens: t.hist });
    if (req.method === "PATCH") t.titulo = j.titulo;
    return fim(200, t);
  });
}).listen(3000, "127.0.0.1");
