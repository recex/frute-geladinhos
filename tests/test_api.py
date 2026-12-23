"""Teste de ponta a ponta. Rode: python tests/test_api.py (usa um banco temporário)."""
import base64, json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request
from pathlib import Path

os.environ["FRUTE_DADOS"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).parent.parent))
import auth, db, server

server.App.log_message = lambda *a: None
db.iniciar()
with db.conectar() as c:
    auth.salvar_admin(c, "admin", "senha-de-teste")
srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.App)
threading.Thread(target=srv.serve_forever, daemon=True).start()
cookie = ""


def req(rota, metodo="GET", dados=None, cab=True):
    global cookie
    h = {"Cookie": cookie, **({"X-Frute": "1"} if cab else {})}
    r = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}/api/{rota}", method=metodo, headers=h,
                               data=None if dados is None else json.dumps(dados).encode())
    try:
        with urllib.request.urlopen(r) as resp:
            if resp.headers.get("Set-Cookie"):
                cookie = resp.headers["Set-Cookie"].split(";")[0]
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


class Fluxo(unittest.TestCase):
    def test_fluxo(self):
        self.assertEqual(req("admin/dados")[0], 401)
        self.assertEqual(req("admin/login", "POST", {"usuario": "admin", "senha": "errada"})[0], 401)
        self.assertEqual(req("admin/login", "POST", {"usuario": "admin", "senha": "senha-de-teste"}, cab=False)[0], 403)
        self.assertEqual(req("admin/login", "POST", {"usuario": "admin", "senha": "senha-de-teste"})[0], 200)

        _, d = req("admin/dados")
        cfg = {**d["config"], "whatsapp": "5511912345678"}
        self.assertEqual(req("admin/config", "PUT", cfg)[0], 200)

        png = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n123").decode()
        novo = {"nome": "Caju", "descricao": "Caju da estação", "preco": 450, "cor": "#ff8800",
                "categoria_id": d["categorias"][0]["id"], "ativo": True, "esgotado": False, "nova_foto": png}
        self.assertEqual(req("admin/sabores", "POST", novo)[0], 200)
        caju = next(s for s in req("loja")[1]["sabores"] if s["nome"] == "Caju")
        self.assertTrue((db.UPLOADS / caju["foto"]).exists())

        pedido = {"cliente": "Ana", "telefone": "(11) 98888-7777", "tipo": "entrega", "pagamento": "Pix",
                  "endereco": "Rua das Frutas, 10", "itens": [{"id": caju["id"], "qtd": 3, "preco": 1}]}
        st, p = req("pedidos", "POST", pedido)
        self.assertEqual((st, p["total"]), (201, 3 * 450 + 500))
        self.assertTrue(p["link"].startswith("https://wa.me/5511912345678?text="))
        self.assertEqual(req("pedidos", "POST", {**pedido, "itens": [{"id": caju["id"], "qtd": -1}]})[0], 400)

        self.assertEqual(req(f"admin/pedidos/{p['id']}", "PUT", {"status": "concluído"})[0], 200)
        resumo = req("admin/dados")[1]["resumo"]
        self.assertEqual((resumo["pedidos"], resumo["vendas"]), (1, 1850))
        self.assertEqual(resumo["mais_vendidos"], [{"nome": "Caju", "qtd": 3}])

        novo.pop("nova_foto")
        self.assertEqual(req(f"admin/sabores/{caju['id']}", "PUT", {**novo, "esgotado": True})[0], 200)
        self.assertEqual(req("pedidos", "POST", pedido)[0], 409)
        self.assertEqual(req(f"admin/categorias/{novo['categoria_id']}", "DELETE", {})[0], 409)
        self.assertEqual(req("admin/precos", "POST", {"categoria_id": 0, "preco": 500})[0], 200)
        self.assertEqual({s["preco"] for s in req("loja")[1]["sabores"]}, {500})
        self.assertEqual(req(f"admin/sabores/{caju['id']}", "DELETE", {})[0], 200)
        self.assertEqual(len(req("admin/pedidos")[1]["pedidos"]), 1)

        self.assertEqual(req("admin/senha", "POST", {"atual": "senha-de-teste", "nova": "outra-senha-9"})[0], 200)
        self.assertEqual(req("admin/dados")[0], 200)
        self.assertEqual(req("admin/sair", "POST", {})[0], 200)
        self.assertEqual(req("admin/dados")[0], 401)


if __name__ == "__main__":
    unittest.main()
