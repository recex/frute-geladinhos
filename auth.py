"""Senhas (PBKDF2), sessões no banco e limite de tentativas."""
import hashlib, hmac, secrets, threading, time

ITERACOES = 600_000
DURACAO = 60 * 60 * 8  # sessão de 8 horas


def gerar_hash(senha, sal):
    return hashlib.pbkdf2_hmac("sha256", senha.encode(), sal, ITERACOES)


def salvar_admin(con, usuario, senha):
    sal = secrets.token_bytes(16)
    con.execute("INSERT INTO admins(usuario,sal,hash) VALUES(?,?,?) ON CONFLICT(usuario) "
                "DO UPDATE SET sal=excluded.sal, hash=excluded.hash", (usuario, sal, gerar_hash(senha, sal)))


def conferir(con, usuario, senha):
    a = con.execute("SELECT * FROM admins WHERE usuario=?", (usuario,)).fetchone()
    calculado = gerar_hash(senha, a["sal"] if a else b"x" * 16)  # mesmo tempo com usuário errado
    return a["id"] if a and hmac.compare_digest(calculado, a["hash"]) else None


def _chave(token):
    return hashlib.sha256(token.encode()).hexdigest()


def criar_sessao(con, admin_id):
    token = secrets.token_urlsafe(32)
    con.execute("DELETE FROM sessoes WHERE expira<?", (int(time.time()),))
    con.execute("INSERT INTO sessoes VALUES(?,?,?)", (_chave(token), admin_id, int(time.time()) + DURACAO))
    return token


def admin_da_sessao(con, token):
    if not token:
        return None
    return con.execute("SELECT a.id, a.usuario FROM sessoes s JOIN admins a ON a.id=s.admin_id "
                       "WHERE s.token=? AND s.expira>?", (_chave(token), int(time.time()))).fetchone()


def encerrar(con, token):
    con.execute("DELETE FROM sessoes WHERE token=?", (_chave(token or ""),))


class Limite:
    """No máximo `maximo` eventos por chave dentro de `janela` segundos."""

    def __init__(self, maximo, janela):
        self.maximo, self.janela, self.eventos = maximo, janela, {}
        self.trava = threading.Lock()

    def permitir(self, chave):
        agora = time.time()
        with self.trava:
            lista = [t for t in self.eventos.get(chave, []) if agora - t < self.janela]
            ok = len(lista) < self.maximo
            if ok:
                lista.append(agora)
            self.eventos[chave] = lista
            return ok
