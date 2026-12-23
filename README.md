# Frutê Geladinhos

Loja (`/`) e painel administrativo (`/admin`). Precisa apenas do **Python 3.9 ou mais novo**, sem instalar pacotes.

## Rodar
    python server.py

Na primeira vez ele pede usuário e senha do administrador. Depois abra:
- Loja: http://localhost:8000
- Painel: http://localhost:8000/admin

Outros aparelhos na mesma rede Wi-Fi usam o IP do computador (ex.: http://192.168.0.10:8000).

## Primeiros passos no painel
1. **Configurações**: WhatsApp (55 + DDD + número), horários, taxa de entrega.
2. **Sabores**: os 6 sabores e preços iniciais são exemplos. Edite, exclua e envie suas fotos.

## Esqueci a senha
    python server.py --redefinir-senha

## Publicar na internet
- Use uma hospedagem que rode Python e tenha **disco persistente**. Sem isso o banco é apagado a cada reinício.
- Use sempre **HTTPS**. Atrás de um proxy (Nginx, Caddy ou o da hospedagem), defina `FRUTE_PROXY=1`.
- Variáveis: `PORT`, `HOST`, `FRUTE_DADOS` (pasta do banco), `FRUTE_USUARIO` e `FRUTE_SENHA` (criam o primeiro administrador sem perguntar).

## Backup
Pare o servidor e copie a pasta `dados/` (banco e fotos).

## Organização
    server.py   rotas e regras     db.py   banco de dados     auth.py   login
    public/     loja, admin e arquivos comuns
    tests/      python tests/test_api.py
