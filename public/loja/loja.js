let loja = null, categoria = 0, carrinho = {};
try { carrinho = JSON.parse(localStorage.getItem('frute-carrinho')) || {}; } catch {}
const guardar = () => { try { localStorage.setItem('frute-carrinho', JSON.stringify(carrinho)); } catch {} };
const sabor = id => loja.sabores.find(s => s.id === +id);
const normal = t => String(t).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const dias = ['Domingo', 'Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado'];
let ultimo = '';

async function carregar() {
  try {
    const d = await api('loja'), novo = JSON.stringify(d);
    if (novo === ultimo) return;
    ultimo = novo; loja = d;
    // tira do carrinho o que foi excluído, desativado ou esgotou
    let saiu = false;
    for (const id in carrinho) if (!sabor(id) || sabor(id).esgotado) { delete carrinho[id]; saiu = true; }
    if (saiu) { guardar(); aviso('Um sabor ficou indisponível e saiu do carrinho.'); }
    pintarLoja(); pintarGrade(); pintarCarrinho();
  } catch (e) {
    if (!loja) $('#grade').innerHTML = `<p class="erro">${esc(e.message)}</p>`;
  }
}

function pintarLoja() {
  const c = loja.config;
  document.title = c.nome;
  $('#marca').textContent = c.nome;
  $('#slogan').textContent = c.slogan || c.nome;
  $('#sobre').textContent = c.sobre;
  $('#status').textContent = loja.aberta ? 'Aberto agora' : c.aceitar_fechado ? 'Fechado agora, mas pode deixar seu pedido' : 'Fechado agora';
  const cores = loja.sabores.map(s => s.cor).slice(0, 5);
  const varal = $('#varal'), chave = cores.join();
  if (varal.dataset.cores !== chave) { varal.dataset.cores = chave; varal.innerHTML = cores.map(geladinho).join(''); }
  $('#info').innerHTML = `
    <div><h3>Entrega e retirada</h3>
      <p>${c.entrega_ativa ? 'Entrega: ' + (c.taxa_entrega ? reais(c.taxa_entrega) : 'grátis') : 'Sem entrega no momento'}</p>
      <p>${c.retirada_ativa ? 'Retirada disponível' : ''}</p>
      ${c.pedido_minimo ? `<p>Pedido mínimo: ${reais(c.pedido_minimo)}</p>` : ''}<p>${esc(c.info_entrega)}</p></div>
    <div><h3>Horários</h3>${c.horarios.map((h, i) => `<p>${dias[i]}: ${h.aberto ? `${esc(h.abre)} às ${esc(h.fecha)}` : 'fechado'}</p>`).join('')}</div>
    <div><h3>${esc(c.nome)}</h3><p>${esc(c.endereco)}</p>
      ${c.whatsapp ? `<p><a href="https://wa.me/${esc(c.whatsapp)}" target="_blank" rel="noopener">Falar no WhatsApp</a></p>` : ''}
      ${c.instagram ? `<p><a href="https://instagram.com/${esc(c.instagram)}" target="_blank" rel="noopener">@${esc(c.instagram)}</a></p>` : ''}</div>`;
  const tipo = $('#tipo'), atual = tipo.value;
  tipo.innerHTML = (c.entrega_ativa ? '<option value="entrega">Entrega</option>' : '') +
                   (c.retirada_ativa ? '<option value="retirada">Retirar no local</option>' : '');
  if ([...tipo.options].some(o => o.value === atual)) tipo.value = atual;
  if (!loja.categorias.some(x => x.id === categoria)) categoria = 0;
  $('#categorias').innerHTML = [{id: 0, nome: 'Todos'}, ...loja.categorias].map(x =>
    `<button class="filtro" data-cat="${x.id}" aria-pressed="${x.id === categoria}">${esc(x.nome)}</button>`).join('');
}

function pintarGrade() {
  const termo = normal($('#busca').value.trim());
  const lista = loja.sabores.filter(s => (!categoria || s.categoria_id === categoria) && normal(s.nome + ' ' + s.descricao).includes(termo));
  $('#grade').innerHTML = lista.map(s => `
    <article class="sabor ${s.esgotado ? 'esgotado' : ''}">
      <div class="foto" style="--cor:${esc(s.cor)}">${imagem(s)}${s.esgotado ? '<span class="selo">Esgotado</span>' : ''}</div>
      <div class="corpo"><div><h3>${esc(s.nome)}</h3><p>${esc(s.descricao)}</p></div>
        <div class="preco"><span>${reais(s.preco)}</span>
        <button class="botao pequeno" data-add="${s.id}" ${s.esgotado ? 'disabled' : ''}>${s.esgotado ? 'Indisponível' : 'Adicionar'}</button></div>
      </div>
    </article>`).join('') || '<p>Nenhum sabor encontrado. Tente outro nome ou categoria.</p>';
}

function pintarCarrinho() {
  const ids = Object.keys(carrinho);
  $('#contador').textContent = ids.reduce((n, i) => n + carrinho[i], 0);
  if (!loja) return;
  $('#itens').innerHTML = ids.map(id => { const s = sabor(id); return `
    <div class="item"><div><b>${esc(s.nome)}</b><div class="qtd">
      <button data-menos="${id}" aria-label="Diminuir">−</button><span>${carrinho[id]}</span>
      <button data-add="${id}" aria-label="Aumentar">+</button>
      <button class="botao claro pequeno" style="width:auto;height:auto;border-radius:99px" data-tirar="${id}">Remover</button></div></div>
      <b>${reais(s.preco * carrinho[id])}</b></div>`; }).join('') || '<p>Seu carrinho está vazio. Escolha um sabor para começar.</p>';
  const c = loja.config, sub = ids.reduce((t, i) => t + sabor(i).preco * carrinho[i], 0);
  const entrega = $('#tipo').value === 'entrega', taxa = entrega && sub ? c.taxa_entrega : 0;
  $('#campo-endereco').hidden = !entrega;
  $('#totais').innerHTML = `<div class="tot"><span>Subtotal</span><span>${reais(sub)}</span></div>
    ${entrega ? `<div class="tot"><span>Taxa de entrega</span><span>${reais(taxa)}</span></div>` : ''}
    <div class="tot final"><span>Total</span><span>${reais(sub + taxa)}</span></div>`;
  const motivo = !c.whatsapp ? 'Os pedidos on-line ainda não foram ativados pela loja.'
    : !loja.aberta && !c.aceitar_fechado ? 'A loja está fechada agora.'
    : sub && sub < c.pedido_minimo ? `O pedido mínimo é ${reais(c.pedido_minimo)}.` : '';
  $('#finalizar').disabled = !ids.length || !!motivo;
  $('#erro').textContent = motivo;
}

document.addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b || !loja) return;
  const {add, menos, tirar, cat} = b.dataset;
  if (add) {
    carrinho[add] = Math.min((carrinho[add] || 0) + 1, 200);
    if (b.closest('#grade')) aviso(sabor(add).nome + ' foi para o carrinho.');
  } else if (menos) { if (--carrinho[menos] < 1) delete carrinho[menos]; }
  else if (tirar) delete carrinho[tirar];
  else if (cat !== undefined) { categoria = +cat; pintarLoja(); pintarGrade(); return; }
  else return;
  guardar(); pintarCarrinho();
});
$('#busca').addEventListener('input', () => loja && pintarGrade());
$('#tipo').addEventListener('change', pintarCarrinho);
$('#abrir-carrinho').onclick = () => { $('#sucesso').hidden = true; $('#pedido').hidden = false; $('#itens').hidden = false; pintarCarrinho(); $('#carrinho').showModal(); };
$('#fechar').onclick = () => $('#carrinho').close();

$('#pedido').addEventListener('submit', async e => {
  e.preventDefault();
  const botao = $('#finalizar'); botao.disabled = true; $('#erro').textContent = '';
  const dados = Object.fromEntries(new FormData(e.target));
  dados.itens = Object.entries(carrinho).map(([id, qtd]) => ({id: +id, qtd}));
  try {
    const r = await api('pedidos', 'POST', dados);
    carrinho = {}; guardar(); pintarCarrinho();
    $('#pedido').hidden = true; $('#itens').hidden = true;
    $('#sucesso').hidden = false;
    $('#sucesso').innerHTML = `<h3>Pedido nº ${r.id} registrado</h3><p>Total: <b>${reais(r.total)}</b>. Falta só enviar a mensagem para a loja confirmar.</p>
      <a class="botao" href="${esc(r.link)}" target="_blank" rel="noopener">Enviar pedido no WhatsApp</a>`;
  } catch (err) {
    await carregar(); pintarCarrinho(); $('#erro').textContent = err.message;
  }
});

carregar();
setInterval(() => document.hidden || carregar(), 15000);
document.addEventListener('visibilitychange', () => document.hidden || carregar());
