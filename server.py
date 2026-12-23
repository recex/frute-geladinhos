#!/usr/bin/env python3
"""Servidor da Frutê Geladinhos. Usa só a biblioteca padrão do Python (3.9+)."""
import base64, binascii, getpass, json, os, re, secrets, sys, urllib.parse
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import auth, db

PUBLICO = db.BASE / "public"
STATUS = ("aguardando", "preparando", "saiu para entrega", "concluído", "cancelado")
PAGAMENTOS = ("Pix", "Dinheiro", "Cartão")
CONFIAR_PROXY = os.environ.get("FRUTE_PROXY") == "1"
limite_login = auth.Limite(5, 300)
limite_pedido = auth.Limite(10, 600)
TIPOS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


class Erro(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


# ---------- validação ----------
def texto(d, campo, rotulo, maximo, minimo=0):
    v = d.get(campo, "")
    if not isinstance(v, str):
        raise Erro(f"{rotulo}: valor inválido.")
    v = v.strip()
    if len(v) < minimo:
        raise Erro(f"Preencha o campo {rotulo}.")
    if len(v) > maximo:
        raise Erro(f"{rotulo}: máximo de {maximo} caracteres.")
    return v


def inteiro(v, rotulo, minimo, maximo):
    if type(v) is not int or not minimo <= v <= maximo:
        raise Erro(f"{rotulo}: valor inválido.")
    return v


# ---------- regras ----------
def agora_loja(cfg):
    return datetime.now(timezone(timedelta(hours=cfg["fuso"])))


def esta_aberta(cfg, quando=None):
    q = quando or agora_loja(cfg)
    hora, dia = q.strftime("%H:%M"), (q.weekday() + 1) % 7
    h, ontem = cfg["horarios"][dia], cfg["horarios"][(dia - 1) % 7]
    if h["aberto"]:
        if h["abre"] < h["fecha"] and h["abre"] <= hora < h["fecha"]:
            return True
        if h["abre"] > h["fecha"] and hora >= h["abre"]:  # fecha depois da meia-noite
            return True
    return ontem["aberto"] and ontem["abre"] > ontem["fecha"] and hora < ontem["fecha"]


def listar_sabores(con, so_ativos):
    sql = ("SELECT s.*, c.nome AS categoria FROM sabores s LEFT JOIN categorias c ON c.id=s.categoria_id "
           + ("WHERE s.ativo=1 " if so_ativos else "") + "ORDER BY s.esgotado, s.nome COLLATE NOCASE")
    return [dict(r) for r in con.execute(sql)]


def categorias(con):
    return [dict(r) for r in con.execute("SELECT * FROM categorias ORDER BY nome")]


def salvar_foto(data_url):
    m = re.fullmatch(r"data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)", data_url or "")
    if not m:
        raise Erro("Foto inválida. Envie JPG, PNG ou WEBP.")
    try:
        dados = base64.b64decode(m[2], validate=True)
    except binascii.Error:
        raise Erro("Foto corrompida. Escolha outro arquivo.")
    if len(dados) > 3_000_000:
        raise Erro("Foto muito grande (máximo 3 MB).")
    if dados.startswith(b"\xff\xd8\xff"):
        ext = ".jpg"
    elif dados.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = ".png"
    elif dados[:4] == b"RIFF" and dados[8:12] == b"WEBP":
        ext = ".webp"
    else:
        raise Erro("O arquivo não é uma imagem JPG, PNG ou WEBP.")
    nome = secrets.token_hex(12) + ext
    (db.UPLOADS / nome).write_bytes(dados)
    return nome


def apagar_foto(nome):
    if nome:
        (db.UPLOADS / nome).unlink(missing_ok=True)


def criar_pedido(con, d):
    cfg = db.ler_config(con)
    if not cfg["whatsapp"]:
        raise Erro("A loja ainda não configurou o WhatsApp para receber pedidos.", 409)
    if not cfg["aceitar_fechado"] and not esta_aberta(cfg):
        raise Erro("A loja está fechada agora. Volte no horário de funcionamento.", 409)
    cliente = texto(d, "cliente", "nome", 80, 2)
    telefone = re.sub(r"\D", "", texto(d, "telefone", "telefone", 25, 1))
    if not 10 <= len(telefone) <= 13:
        raise Erro("Informe o telefone com DDD.")
    tipo = d.get("tipo")
    if tipo not in ("entrega", "retirada") or not cfg[f"{tipo}_ativa"]:
        raise Erro("Escolha uma forma de recebimento disponível.")
    endereco = texto(d, "endereco", "endereço", 200, 8) if tipo == "entrega" else ""
    pagamento = d.get("pagamento")
    if pagamento not in PAGAMENTOS:
        raise Erro("Escolha a forma de pagamento.")
    obs = texto(d, "obs", "observações", 300)
    pedidos = d.get("itens")
    if not isinstance(pedidos, list) or not 1 <= len(pedidos) <= 50:
        raise Erro("Seu carrinho está vazio.")
    qtds = {}
    for i in pedidos:
        if not isinstance(i, dict):
            raise Erro("Item inválido.")
        sid = inteiro(i.get("id"), "Sabor", 1, 10**9)
        qtds[sid] = qtds.get(sid, 0) + inteiro(i.get("qtd"), "Quantidade", 1, 200)
    itens = []
    for sid, qtd in qtds.items():
        s = con.execute("SELECT * FROM sabores WHERE id=? AND ativo=1 AND esgotado=0", (sid,)).fetchone()
        if not s:
            raise Erro("Um sabor do carrinho acabou de ficar indisponível. Revise o pedido.", 409)
        itens.append((sid, s["nome"], s["preco"], qtd))  # preço sempre vem do banco
    subtotal = sum(p * q for _, _, p, q in itens)
    if subtotal < cfg["pedido_minimo"]:
        raise Erro(f"O pedido mínimo é {reais(cfg['pedido_minimo'])}.")
    taxa = cfg["taxa_entrega"] if tipo == "entrega" else 0
    total = subtotal + taxa
    pid = con.execute(
        "INSERT INTO pedidos(criado,cliente,telefone,tipo,endereco,pagamento,obs,subtotal,taxa,total) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (agora_loja(cfg).isoformat(timespec="seconds"), cliente, telefone, tipo, endereco, pagamento, obs,
         subtotal, taxa, total)).lastrowid
    con.executemany("INSERT INTO itens(pedido_id,sabor_id,nome,preco,qtd) VALUES(?,?,?,?,?)",
                    [(pid, *i) for i in itens])
    linhas = [f"Olá! Pedido nº {pid} - {cfg['nome']}", ""]
    linhas += [f"{q}x {n} - {reais(p * q)}" for _, n, p, q in itens]
    linhas += ["", f"Subtotal: {reais(subtotal)}"]
    if tipo == "entrega":
        linhas += [f"Entrega: {reais(taxa)}"]
    linhas += [f"Total: {reais(total)}", "", f"Nome: {cliente}", f"Telefone: {telefone}",
               f"Recebimento: {tipo}"]
    if endereco:
        linhas.append(f"Endereço: {endereco}")
    linhas.append(f"Pagamento: {pagamento}")
    if obs:
        linhas.append(f"Obs.: {obs}")
    link = f"https://wa.me/{cfg['whatsapp']}?text=" + urllib.parse.quote("\n".join(linhas))
    return {"id": pid, "total": total, "link": link}


def reais(c):
    return "R$ " + f"{c / 100:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def salvar_config(con, d):
    n = {
        "nome": texto(d, "nome", "nome da loja", 60, 2),
        "slogan": texto(d, "slogan", "frase principal", 120),
        "sobre": texto(d, "sobre", "sobre a loja", 500),
        "endereco": texto(d, "endereco", "endereço", 200),
        "instagram": texto(d, "instagram", "Instagram", 40).lstrip("@"),
        "info_entrega": texto(d, "info_entrega", "informações de entrega", 500),
    }
    if n["instagram"] and not re.fullmatch(r"[A-Za-z0-9._]+", n["instagram"]):
        raise Erro("Instagram: informe só o nome de usuário.")
    zap = re.sub(r"\D", "", texto(d, "whatsapp", "WhatsApp", 25))
    if zap and not 12 <= len(zap) <= 15:
        raise Erro("WhatsApp: use código do país + DDD + número (ex.: 55 11 91234-5678).")
    n["whatsapp"] = zap
    n["fuso"] = inteiro(d.get("fuso"), "Fuso horário", -12, 14)
    n["taxa_entrega"] = inteiro(d.get("taxa_entrega"), "Taxa de entrega", 0, 100_000)
    n["pedido_minimo"] = inteiro(d.get("pedido_minimo"), "Pedido mínimo", 0, 1_000_000)
    for k in ("aceitar_fechado", "entrega_ativa", "retirada_ativa"):
        n[k] = d.get(k) is True
    if not (n["entrega_ativa"] or n["retirada_ativa"]):
        raise Erro("Deixe ativa a entrega ou a retirada.")
    hs = d.get("horarios")
    if not isinstance(hs, list) or len(hs) != 7:
        raise Erro("Horários inválidos.")
    n["horarios"] = []
    for h in hs:
        if not isinstance(h, dict) or not all(
                re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(h.get(k, ""))) for k in ("abre", "fecha")):
            raise Erro("Preencha os horários no formato 00:00.")
        n["horarios"].append({"aberto": h.get("aberto") is True, "abre": h["abre"], "fecha": h["fecha"]})
    for k, v in n.items():
        con.execute("UPDATE config SET valor=? WHERE chave=?", (json.dumps(v), k))


def salvar_sabor(con, d, sid=None):
    antigo = None
    if sid:
        antigo = con.execute("SELECT * FROM sabores WHERE id=?", (sid,)).fetchone()
        if not antigo:
            raise Erro("Sabor não encontrado.", 404)
    nome = texto(d, "nome", "nome", 60, 2)
    desc = texto(d, "descricao", "descrição", 250, 1)
    preco = inteiro(d.get("preco"), "Preço", 1, 100_000)
    cat = inteiro(d.get("categoria_id"), "Categoria", 1, 10**9)
    if not con.execute("SELECT 1 FROM categorias WHERE id=?", (cat,)).fetchone():
        raise Erro("Categoria não encontrada.")
    cor = d.get("cor", "")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(cor)):
        raise Erro("Cor inválida.")
    foto = antigo["foto"] if antigo else ""
    nova = None
    if d.get("nova_foto"):
        nova = foto = salvar_foto(d["nova_foto"])
    elif d.get("remover_foto") is True:
        foto = ""
    valores = (nome, desc, preco, cat, foto, cor, int(d.get("ativo") is True), int(d.get("esgotado") is True))
    if antigo:
        con.execute("UPDATE sabores SET nome=?,descricao=?,preco=?,categoria_id=?,foto=?,cor=?,ativo=?,esgotado=? "
                    "WHERE id=?", (*valores, sid))
        if antigo["foto"] != foto:
            apagar_foto(antigo["foto"])
    else:
        con.execute("INSERT INTO sabores(nome,descricao,preco,categoria_id,foto,cor,ativo,esgotado) "
                    "VALUES(?,?,?,?,?,?,?,?)", valores)


def dashboard(con):
    um = lambda sql: con.execute(sql).fetchone()[0]
    hoje = agora_loja(db.ler_config(con)).date().isoformat()
    return {
        "pedidos": um("SELECT COUNT(*) FROM pedidos WHERE status<>'cancelado'"),
        "pedidos_hoje": con.execute("SELECT COUNT(*) FROM pedidos WHERE status<>'cancelado' AND criado LIKE ?",
                                    (hoje + "%",)).fetchone()[0],
        "vendas": um("SELECT COALESCE(SUM(total),0) FROM pedidos WHERE status='concluído'"),
        "em_aberto": um("SELECT COALESCE(SUM(total),0) FROM pedidos WHERE status NOT IN('concluído','cancelado')"),
        "produtos": um("SELECT COUNT(*) FROM sabores"),
        "mais_vendidos": [dict(r) for r in con.execute(
            "SELECT i.nome, SUM(i.qtd) AS qtd FROM itens i JOIN pedidos p ON p.id=i.pedido_id "
            "WHERE p.status='concluído' GROUP BY COALESCE(i.sabor_id,i.nome) ORDER BY qtd DESC LIMIT 5")],
    }


def listar_pedidos(con, status):
    if status and status not in STATUS:
        raise Erro("Status inválido.")
    filtro, args = ("WHERE status=?", (status,)) if status else ("", ())
    lista = [dict(r) for r in con.execute(f"SELECT * FROM pedidos {filtro} ORDER BY id DESC LIMIT 200", args)]
    for p in lista:
        p["itens"] = [dict(r) for r in con.execute("SELECT nome,preco,qtd FROM itens WHERE pedido_id=?", (p["id"],))]
    return lista


# ---------- HTTP ----------
class App(BaseHTTPRequestHandler):
    server_version, sys_version = "Frute", ""
    timeout = 30

    def ip(self):
        if CONFIAR_PROXY and self.headers.get("X-Forwarded-For"):
            return self.headers["X-Forwarded-For"].split(",")[-1].strip()
        return self.client_address[0]

    def responder(self, status, corpo, tipo, extra=()):
        self.send_response(status)
        for k, v in (("Content-Type", tipo), ("Content-Length", str(len(corpo))),
                     ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                     ("Referrer-Policy", "same-origin"),
                     ("Content-Security-Policy",
                      "default-src 'self'; img-src 'self' data: blob:; "
                      "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                      "font-src https://fonts.gstatic.com; frame-ancestors 'none'"), *extra):
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corpo)

    def json(self, obj, status=200, extra=()):
        self.responder(status, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8",
                       (("Cache-Control", "no-store"), *extra))

    def token(self):
        c = SimpleCookie(self.headers.get("Cookie", "")).get("frute_sessao")
        return c.value if c else None

    def cookie(self, valor, idade):
        seguro = "; Secure" if CONFIAR_PROXY and self.headers.get("X-Forwarded-Proto") == "https" else ""
        return ("Set-Cookie", f"frute_sessao={valor}; Path=/; HttpOnly; SameSite=Strict; Max-Age={idade}{seguro}")

    def corpo(self):
        # o cabeçalho próprio impede que outros sites enviem comandos (CSRF)
        if self.headers.get("X-Frute") != "1":
            raise Erro("Requisição não permitida.", 403)
        try:
            tam = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise Erro("Requisição inválida.")
        if not 0 <= tam <= 4_500_000:
            raise Erro("Envio grande demais.", 413)
        try:
            d = json.loads(self.rfile.read(tam) or b"{}")
        except (ValueError, RecursionError):
            raise Erro("Dados inválidos.")
        if not isinstance(d, dict):
            raise Erro("Dados inválidos.")
        return d

    def arquivo(self, caminho):
        if caminho == "/":
            alvo = PUBLICO / "loja/index.html"
        elif caminho in ("/admin", "/admin/"):
            alvo = PUBLICO / "admin/index.html"
        elif re.fullmatch(r"/fotos/[0-9a-f]{24}\.(jpg|png|webp)", caminho):
            alvo = db.UPLOADS / caminho.rsplit("/", 1)[1]
        elif re.fullmatch(r"/(loja|admin|comum)/[a-z-]+\.(css|js)", caminho):
            alvo = PUBLICO / caminho[1:]
        else:
            alvo = None
        if not alvo or not alvo.is_file():
            return self.responder(404, "Página não encontrada".encode(), "text/plain; charset=utf-8")
        self.responder(200, alvo.read_bytes(), TIPOS[alvo.suffix], (("Cache-Control", "no-cache"),))

    def tratar(self):
        url = urllib.parse.urlsplit(self.path)
        caminho, q = url.path, urllib.parse.parse_qs(url.query)
        metodo = "GET" if self.command == "HEAD" else self.command
        try:
            if not caminho.startswith("/api/"):
                if metodo != "GET":
                    raise Erro("Método não permitido.", 405)
                return self.arquivo(caminho)
            dados = self.corpo() if metodo != "GET" else {}
            self.api(metodo, caminho[5:], q, dados)
        except Erro as e:
            self.json({"erro": str(e)}, e.status)
        except Exception:
            self.log_error("Falha interna em %s", caminho)
            import traceback
            traceback.print_exc()
            self.json({"erro": "Não foi possível concluir. Tente de novo."}, 500)

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = tratar

    def api(self, metodo, rota, q, d):
        if rota == "admin/login" and metodo == "POST":
            if not limite_login.permitir(self.ip()):
                raise Erro("Muitas tentativas. Aguarde 5 minutos.", 429)
            usuario, senha = texto(d, "usuario", "usuário", 40, 1), texto(d, "senha", "senha", 200, 1)
            with db.conectar() as con:
                aid = auth.conferir(con, usuario, senha)
                if not aid:
                    raise Erro("Usuário ou senha incorretos.", 401)
                token = auth.criar_sessao(con, aid)
            return self.json({"ok": True}, extra=(self.cookie(token, auth.DURACAO),))
        if rota == "pedidos" and metodo == "POST":
            if not limite_pedido.permitir(self.ip()):
                raise Erro("Muitos pedidos seguidos. Aguarde alguns minutos.", 429)

        with db.conectar() as con:  # uma transação por requisição
            if rota == "loja" and metodo == "GET":
                cfg = db.ler_config(con)
                sabores = listar_sabores(con, True)
                usadas = {s["categoria_id"] for s in sabores}
                return self.json({"config": cfg, "aberta": esta_aberta(cfg), "sabores": sabores,
                                  "categorias": [c for c in categorias(con) if c["id"] in usadas]})
            if rota == "pedidos" and metodo == "POST":
                con.execute("BEGIN IMMEDIATE")
                return self.json(criar_pedido(con, d), 201)

            if not rota.startswith("admin/"):
                raise Erro("Rota não encontrada.", 404)
            admin = auth.admin_da_sessao(con, self.token())
            if not admin:
                raise Erro("Entre para continuar.", 401)
            resto = rota[6:]
            m = re.fullmatch(r"(sabores|categorias|pedidos)/(\d{1,12})", resto)
            rec, rid = (m[1], int(m[2])) if m else (resto, None)

            if (metodo, rec) == ("GET", "dados") and not rid:
                return self.json({"usuario": admin["usuario"], "resumo": dashboard(con),
                                  "sabores": listar_sabores(con, False), "categorias": categorias(con),
                                  "config": db.ler_config(con)})
            if (metodo, rec) == ("GET", "pedidos") and not rid:
                return self.json({"pedidos": listar_pedidos(con, q.get("status", [""])[0])})
            if (metodo, rec) == ("PUT", "pedidos") and rid:
                if d.get("status") not in STATUS:
                    raise Erro("Status inválido.")
                if not con.execute("UPDATE pedidos SET status=? WHERE id=?", (d["status"], rid)).rowcount:
                    raise Erro("Pedido não encontrado.", 404)
            elif (metodo, rec) == ("POST", "sabores") and not rid:
                salvar_sabor(con, d)
            elif (metodo, rec) == ("PUT", "sabores") and rid:
                salvar_sabor(con, d, rid)
            elif (metodo, rec) == ("DELETE", "sabores") and rid:
                s = con.execute("SELECT foto FROM sabores WHERE id=?", (rid,)).fetchone()
                if not s:
                    raise Erro("Sabor não encontrado.", 404)
                con.execute("DELETE FROM sabores WHERE id=?", (rid,))  # o histórico de pedidos fica
                apagar_foto(s["foto"])
            elif rec == "categorias" and metodo in ("POST", "PUT") and (rid is None) == (metodo == "POST"):
                nome = texto(d, "nome", "categoria", 30, 2)
                if con.execute("SELECT 1 FROM categorias WHERE nome=? AND id<>?", (nome, rid or 0)).fetchone():
                    raise Erro("Já existe uma categoria com esse nome.")
                if rid:
                    con.execute("UPDATE categorias SET nome=? WHERE id=?", (nome, rid))
                else:
                    con.execute("INSERT INTO categorias(nome) VALUES(?)", (nome,))
            elif (metodo, rec) == ("DELETE", "categorias") and rid:
                if con.execute("SELECT 1 FROM sabores WHERE categoria_id=?", (rid,)).fetchone():
                    raise Erro("Mova ou exclua os sabores dessa categoria antes.", 409)
                con.execute("DELETE FROM categorias WHERE id=?", (rid,))
            elif (metodo, rec) == ("POST", "precos"):
                preco = inteiro(d.get("preco"), "Preço", 1, 100_000)
                cat = inteiro(d.get("categoria_id"), "Categoria", 0, 10**9)  # 0 = todas
                con.execute("UPDATE sabores SET preco=? WHERE ?=0 OR categoria_id=?", (preco, cat, cat))
            elif (metodo, rec) == ("PUT", "config"):
                salvar_config(con, d)
            elif (metodo, rec) == ("POST", "senha"):
                atual, nova = texto(d, "atual", "senha atual", 200, 1), texto(d, "nova", "nova senha", 200, 8)
                if not limite_login.permitir("senha" + self.ip()):
                    raise Erro("Muitas tentativas. Aguarde 5 minutos.", 429)
                if not auth.conferir(con, admin["usuario"], atual):
                    raise Erro("A senha atual está incorreta.")
                auth.salvar_admin(con, admin["usuario"], nova)
                con.execute("DELETE FROM sessoes WHERE admin_id=?", (admin["id"],))
                token = auth.criar_sessao(con, admin["id"])
                con.commit()
                return self.json({"ok": True}, extra=(self.cookie(token, auth.DURACAO),))
            elif (metodo, rec) == ("POST", "sair"):
                auth.encerrar(con, self.token())
                con.commit()
                return self.json({"ok": True}, extra=(self.cookie("", 0),))
            else:
                raise Erro("Rota não encontrada.", 404)
            con.commit()  # grava antes de responder
            return self.json({"ok": True})


# ---------- início ----------
def pedir_senha():
    while True:
        s = getpass.getpass("Senha do administrador (mínimo 8 caracteres): ").strip()
        if len(s) >= 8 and s == getpass.getpass("Repita a senha: ").strip():
            return s
        print("Senha curta ou diferente. Tente de novo.")


def preparar_admin(redefinir=False):
    with db.conectar() as con:
        if not redefinir and con.execute("SELECT 1 FROM admins").fetchone():
            return
    senha = os.environ.get("FRUTE_SENHA", "")
    usuario = os.environ.get("FRUTE_USUARIO", "admin")
    if len(senha) < 8:
        if not sys.stdin.isatty():
            sys.exit("Defina FRUTE_SENHA (8+ caracteres) para criar o administrador.")
        usuario = input(f"Usuário do administrador [{usuario}]: ").strip() or usuario
        senha = pedir_senha()
    with db.conectar() as con:
        auth.salvar_admin(con, usuario, senha)
        con.execute("DELETE FROM sessoes")
    print(f"Administrador '{usuario}' salvo.")


if __name__ == "__main__":
    db.iniciar()
    if "--redefinir-senha" in sys.argv:
        os.environ.pop("FRUTE_SENHA", None)
        preparar_admin(True)
        sys.exit()
    preparar_admin()
    host, porta = os.environ.get("HOST", "0.0.0.0"), int(os.environ.get("PORT", 8000))
    print(f"Loja:   http://localhost:{porta}\nPainel: http://localhost:{porta}/admin")
    try:
        ThreadingHTTPServer((host, porta), App).serve_forever()
    except KeyboardInterrupt:
        print("\nServidor encerrado.")
