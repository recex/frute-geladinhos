"""Banco de dados SQLite: esquema, dados iniciais e configurações."""
import json, os, sqlite3
from contextlib import contextmanager
from pathlib import Path

BASE = Path(__file__).parent
DADOS = Path(os.environ.get("FRUTE_DADOS", BASE / "dados"))
UPLOADS = DADOS / "fotos"
BANCO = DADOS / "frute.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS categorias(id INTEGER PRIMARY KEY, nome TEXT NOT NULL UNIQUE COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS sabores(
  id INTEGER PRIMARY KEY, nome TEXT NOT NULL, descricao TEXT NOT NULL DEFAULT '',
  preco INTEGER NOT NULL CHECK(preco>0), categoria_id INTEGER REFERENCES categorias(id),
  foto TEXT NOT NULL DEFAULT '', cor TEXT NOT NULL DEFAULT '#E8385A',
  ativo INTEGER NOT NULL DEFAULT 1, esgotado INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS pedidos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, criado TEXT NOT NULL, cliente TEXT NOT NULL, telefone TEXT NOT NULL,
  tipo TEXT NOT NULL, endereco TEXT NOT NULL DEFAULT '', pagamento TEXT NOT NULL, obs TEXT NOT NULL DEFAULT '',
  subtotal INTEGER NOT NULL, taxa INTEGER NOT NULL, total INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'aguardando');
CREATE TABLE IF NOT EXISTS itens(
  id INTEGER PRIMARY KEY, pedido_id INTEGER NOT NULL REFERENCES pedidos(id),
  sabor_id INTEGER, nome TEXT NOT NULL, preco INTEGER NOT NULL, qtd INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS config(chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS admins(id INTEGER PRIMARY KEY, usuario TEXT UNIQUE NOT NULL, sal BLOB NOT NULL, hash BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS sessoes(token TEXT PRIMARY KEY, admin_id INTEGER NOT NULL, expira INTEGER NOT NULL);
"""

CONFIG_PADRAO = {
    "nome": "Frutê Geladinhos",
    "slogan": "Fruta de verdade, geladinha até o último gole.",
    "sobre": "Geladinhos artesanais de frutas, feitos em pequenos lotes.",
    "endereco": "",
    "instagram": "",
    "whatsapp": "",
    "fuso": -3,
    "horarios": [{"aberto": d != 0, "abre": "10:00", "fecha": "19:00"} for d in range(7)],  # 0 = domingo
    "aceitar_fechado": True,
    "entrega_ativa": True,
    "retirada_ativa": True,
    "taxa_entrega": 500,
    "pedido_minimo": 0,
    "info_entrega": "Combine o prazo de entrega pelo WhatsApp.",
}


@contextmanager
def conectar():
    con = sqlite3.connect(BANCO, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        with con:  # commit se der certo, rollback se der erro
            yield con
    finally:
        con.close()


def iniciar():
    UPLOADS.mkdir(parents=True, exist_ok=True)
    with conectar() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(ESQUEMA)
        novo = not con.execute("SELECT 1 FROM config LIMIT 1").fetchone()
        for k, v in CONFIG_PADRAO.items():
            con.execute("INSERT OR IGNORE INTO config VALUES(?,?)", (k, json.dumps(v)))
        if novo:
            _exemplos(con)


def _exemplos(con):
    """Sabores de exemplo, criados só na primeira execução. Edite ou exclua no painel."""
    cats = {n: con.execute("INSERT INTO categorias(nome) VALUES(?)", (n,)).lastrowid
            for n in ("Frutas", "Cremosos", "Cítricos")}
    for nome, desc, preco, cat, cor in (
        ("Morango", "Morango batido, docinho na medida.", 350, "Frutas", "#E8385A"),
        ("Manga", "Manga madura, encorpado e perfumado.", 350, "Frutas", "#FF9F1C"),
        ("Uva", "Suco de uva concentrado, sabor intenso.", 300, "Frutas", "#6B2D86"),
        ("Coco cremoso", "Coco ralado com leite, bem cremoso.", 400, "Cremosos", "#D9C7A7"),
        ("Maracujá", "Azedinho e refrescante, com a polpa da fruta.", 350, "Cítricos", "#FFC531"),
        ("Limão", "Limão espremido, gelado e cítrico.", 300, "Cítricos", "#5BAE3C"),
    ):
        con.execute("INSERT INTO sabores(nome,descricao,preco,categoria_id,cor) VALUES(?,?,?,?,?)",
                    (nome, desc, preco, cats[cat], cor))


def ler_config(con):
    return {r["chave"]: json.loads(r["valor"]) for r in con.execute("SELECT * FROM config")}
