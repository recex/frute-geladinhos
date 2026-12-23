const STATUS = ['aguardando', 'preparando', 'saiu para entrega', 'concluído', 'cancelado'];
const DIAS = ['Domingo', 'Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado'];
const TELAS = {inicio: 'Dashboard', pedidos: 'Pedidos', sabores: 'Sabores', categorias: 'Categorias', config: 'Configurações'};
let dados, tela = 'inicio', filtro = '', fotoNova = null, ultimoPintado = '';

const centavos = v => {
  let t = String(v).trim().replace(/[R$\s]/g, '');
  if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.');
  if (!/^\d+(\.\d{1,2})?$/.test(t)) throw new Error('Informe o valor como 3,50.');
  return Math.round(parseFloat(t) * 100);
};
const dinheiro = c => (c / 100).toFixed(2).replace('.', ',');
const marcado = v => v ? 'checked' : '';
const opcoesCat = sel => dados.categorias.map(c => `<option value="${c.id}" ${c.id === sel ? 'selected' : ''}>${esc(c.nome)}</option>`).join('');

async function carregar() {
  dados = await api('admin/dados');
  $('#login').hidden = true; $('#painel').hidden = false;
  await pintar();
}
function mostrarLogin() { $('#painel').hidden = true; $('#editor').close(); $('#login').hidden = false; }
function falha(e) { if (e.status === 401) mostrarLogin(); aviso(e.message); }

async function pintar(silencioso) {
  const alvo = tela;
  $('#menu').innerHTML = Object.entries(TELAS).map(([k, n]) => `<button data-tela="${k}" ${k === tela ? 'aria-current="page"' : ''}>${n}</button>`).join('');
  let html = '';
  if (tela === 'inicio') {
    const r = dados.resumo, max = r.mais_vendidos[0]?.qtd || 1;
    html = `<h1>Dashboard</h1>
    ${dados.config.whatsapp ? '' : '<div class="cartao erro">Cadastre o WhatsApp em Configurações. Sem ele a loja não recebe pedidos.</div>'}
    <div class="numeros">
      <div class="cartao">Pedidos<b>${r.pedidos}</b>${r.pedidos_hoje} hoje</div>
      <div class="cartao">Total de vendas<b>${reais(r.vendas)}</b>pedidos concluídos</div>
      <div class="cartao">Em andamento<b>${reais(r.em_aberto)}</b>ainda não concluído</div>
      <div class="cartao">Produtos cadastrados<b>${r.produtos}</b></div></div>
    <div class="cartao"><h2>Sabores mais vendidos</h2>${r.mais_vendidos.map(s => `<div class="barra"><span>${esc(s.nome)}</span><i style="width:${s.qtd / max * 100}%"></i><b>${s.qtd}</b></div>`).join('') || '<p>Aparecem aqui quando você concluir o primeiro pedido.</p>'}</div>`;
  } else if (tela === 'pedidos') {
    const {pedidos} = await api('admin/pedidos' + (filtro ? '?status=' + encodeURIComponent(filtro) : ''));
    html = `<div class="cab"><h1>Pedidos</h1><select id="filtro" aria-label="Filtrar por status" style="width:auto"><option value="">Todos os status</option>${STATUS.map(s => `<option ${s === filtro ? 'selected' : ''}>${s}</option>`).join('')}</select></div>
    <div class="lista">${pedidos.map(p => `<article class="cartao pedido ${p.status === 'aguardando' ? 'aguardando' : ''}">
      <div class="cab"><h3>Nº ${p.id}: ${esc(p.cliente)}</h3><b>${reais(p.total)}</b></div>
      <div>${new Date(p.criado).toLocaleString('pt-BR')}</div>
      <div>${p.itens.map(i => `<div>${i.qtd}x ${esc(i.nome)} (${reais(i.preco * i.qtd)})</div>`).join('')}</div>
      <div>${p.tipo === 'entrega' ? 'Entrega em ' + esc(p.endereco) + ', taxa ' + reais(p.taxa) : 'Retirada no local'}. Pagamento: ${esc(p.pagamento)}.</div>
      ${p.obs ? `<div>Obs.: ${esc(p.obs)}</div>` : ''}
      <div class="cab"><a href="https://wa.me/${p.telefone.length <= 11 ? '55' : ''}${esc(p.telefone)}" target="_blank" rel="noopener">WhatsApp ${esc(p.telefone)}</a>
      <label class="linha">Status<select data-status="${p.id}">${STATUS.map(s => `<option ${s === p.status ? 'selected' : ''}>${s}</option>`).join('')}</select></label></div></article>`).join('') || '<p>Nenhum pedido aqui ainda.</p>'}</div>`;
  } else if (tela === 'sabores') {
    html = `<div class="cab"><h1>Sabores</h1><button class="botao" data-editar="0">Cadastrar sabor</button></div>
    <div class="lista">${dados.sabores.map(s => `<div class="cartao sab"><div class="mini">${imagem(s)}</div>
      <div><b>${esc(s.nome)}</b><div>${reais(s.preco)}, ${esc(s.categoria || 'sem categoria')}</div><div>${s.ativo ? 'Visível na loja' : 'Oculto'}${s.esgotado ? ', esgotado' : ''}</div></div>
      <div class="fila"><button class="botao claro pequeno" data-alternar="ativo" data-id="${s.id}">${s.ativo ? 'Desativar' : 'Ativar'}</button>
      <button class="botao claro pequeno" data-alternar="esgotado" data-id="${s.id}">${s.esgotado ? 'Repor estoque' : 'Marcar esgotado'}</button>
      <button class="botao claro pequeno" data-editar="${s.id}">Editar</button>
      <button class="botao pequeno" data-excluir="${s.id}">Excluir</button></div></div>`).join('') || '<p>Cadastre o primeiro sabor.</p>'}</div>
    <form id="precos" class="cartao pilha" novalidate><h2>Mudar preços em lote</h2><div class="colunas">
      <label>Categoria<select name="categoria_id"><option value="0">Todas</option>${opcoesCat()}</select></label>
      <label>Novo preço (R$)<input name="preco" inputmode="decimal" placeholder="3,50"></label></div>
      <button class="botao">Aplicar preço</button></form>`;
  } else if (tela === 'categorias') {
    html = `<h1>Categorias</h1><form id="nova-cat" class="fila" novalidate><input name="nome" placeholder="Nome da categoria" maxlength="30" style="max-width:280px" aria-label="Nome da categoria"><button class="botao">Criar categoria</button></form>
    <div class="lista">${dados.categorias.map(c => `<form class="cartao fila" data-cat="${c.id}"><input name="nome" value="${esc(c.nome)}" maxlength="30" style="max-width:280px" aria-label="Nome">
      <button class="botao claro pequeno">Salvar nome</button><button type="button" class="botao pequeno" data-excluir-cat="${c.id}">Excluir</button></form>`).join('')}</div>`;
  } else {
    const c = dados.config;
    const campo = (nome, rotulo, valor, extra = '') => `<label>${rotulo}<input name="${nome}" value="${esc(valor)}" ${extra}></label>`;
    const chave = (nome, rotulo) => `<label class="linha"><input type="checkbox" name="${nome}" ${marcado(c[nome])}>${rotulo}</label>`;
    html = `<h1>Configurações</h1>
    <form id="config" class="pilha" novalidate>
      <div class="cartao pilha"><h2>Loja</h2>${campo('nome', 'Nome da loja', c.nome)}${campo('slogan', 'Frase principal', c.slogan)}
        <label>Sobre a loja<textarea name="sobre" rows="3">${esc(c.sobre)}</textarea></label>
        <div class="colunas">${campo('whatsapp', 'WhatsApp (55 + DDD + número)', c.whatsapp, 'inputmode="tel"')}${campo('instagram', 'Instagram', c.instagram)}</div>
        ${campo('endereco', 'Endereço', c.endereco)}</div>
      <div class="cartao pilha"><h2>Entrega</h2>${chave('entrega_ativa', 'Fazemos entrega')}${chave('retirada_ativa', 'Cliente pode retirar')}
        <div class="colunas">${campo('taxa_entrega', 'Taxa de entrega (R$)', dinheiro(c.taxa_entrega), 'inputmode="decimal"')}${campo('pedido_minimo', 'Pedido mínimo (R$)', dinheiro(c.pedido_minimo), 'inputmode="decimal"')}</div>
        <label>Informações de entrega<textarea name="info_entrega" rows="3">${esc(c.info_entrega)}</textarea></label></div>
      <div class="cartao pilha"><h2>Funcionamento</h2>${c.horarios.map((h, i) => `<div class="dia"><label class="linha"><input type="checkbox" name="d${i}" ${marcado(h.aberto)}>${DIAS[i]}</label>
        <input type="time" name="a${i}" value="${h.abre}" aria-label="Abre ${DIAS[i]}"><input type="time" name="f${i}" value="${h.fecha}" aria-label="Fecha ${DIAS[i]}"></div>`).join('')}
        ${chave('aceitar_fechado', 'Aceitar pedidos fora do horário')}${campo('fuso', 'Fuso horário (Brasília: -3)', c.fuso, 'type="number" min="-12" max="14"')}</div>
      <button class="botao">Salvar configurações</button></form>
    <form id="senha" class="cartao pilha" novalidate><h2>Trocar senha</h2><div class="colunas">
      <label>Senha atual<input type="password" name="atual" autocomplete="current-password"></label>
      <label>Nova senha (mínimo 8)<input type="password" name="nova" autocomplete="new-password"></label></div>
      <button class="botao">Trocar senha</button></form>`;
  }
  if (alvo !== tela) return;
  if (silencioso && html === ultimoPintado) return;
  ultimoPintado = html; $('#tela').innerHTML = html;
}

function editar(id) {
  const s = dados.sabores.find(x => x.id === id) || {nome: '', descricao: '', preco: 0, categoria_id: dados.categorias[0]?.id, cor: '#E8385A', ativo: 1, esgotado: 0, foto: ''};
  if (!dados.categorias.length) return aviso('Crie uma categoria antes de cadastrar sabores.');
  fotoNova = null;
  $('#editor').innerHTML = `<form id="sabor" data-id="${id}" class="pilha" novalidate><h2>${id ? 'Editar sabor' : 'Cadastrar sabor'}</h2>
    <label>Nome<input name="nome" value="${esc(s.nome)}" maxlength="60"></label>
    <label>Descrição<textarea name="descricao" rows="3" maxlength="250">${esc(s.descricao)}</textarea></label>
    <div class="colunas"><label>Preço (R$)<input name="preco" inputmode="decimal" value="${s.preco ? dinheiro(s.preco) : ''}"></label>
    <label>Categoria<select name="categoria_id">${opcoesCat(s.categoria_id)}</select></label></div>
    <label>Foto<input type="file" id="foto" accept="image/*"></label>
    <img id="previa" alt="Prévia da foto" ${s.foto ? `src="/fotos/${esc(s.foto)}"` : 'hidden'}>
    ${s.foto ? '<label class="linha"><input type="checkbox" name="remover_foto">Remover foto atual</label>' : ''}
    <label>Cor do sabor (usada sem foto)<input type="color" name="cor" value="${esc(s.cor)}"></label>
    <label class="linha"><input type="checkbox" name="ativo" ${marcado(s.ativo)}>Mostrar na loja</label>
    <label class="linha"><input type="checkbox" name="esgotado" ${marcado(s.esgotado)}>Esgotado</label>
    <p class="erro" role="alert"></p>
    <div class="fila"><button class="botao">Salvar sabor</button><button type="button" class="botao claro" data-fechar>Cancelar</button></div></form>`;
  $('#editor').showModal();
}

/* reduz a foto no próprio celular antes de enviar */
function reduzir(arquivo) {
  return new Promise((ok, erro) => {
    const img = new Image(), url = URL.createObjectURL(arquivo);
    img.onload = () => {
      const f = Math.min(1, 1000 / Math.max(img.width, img.height));
      const c = Object.assign(document.createElement('canvas'), {width: Math.round(img.width * f), height: Math.round(img.height * f)});
      const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url); ok(c.toDataURL('image/jpeg', .85));
    };
    img.onerror = () => erro(new Error('Não consegui abrir essa imagem. Use JPG, PNG ou WEBP.'));
    img.src = url;
  });
}

async function salvar(rota, metodo, corpo, msg = 'Salvo.') {
  await api('admin/' + rota, metodo, corpo);
  aviso(msg); await carregar();
}

document.addEventListener('change', async e => {
  const t = e.target;
  try {
    if (t.id === 'foto' && t.files[0]) { fotoNova = await reduzir(t.files[0]); $('#previa').src = fotoNova; $('#previa').hidden = false; }
    if (t.id === 'filtro') { filtro = t.value; await pintar(); }
    if (t.dataset.status) await salvar('pedidos/' + t.dataset.status, 'PUT', {status: t.value}, 'Status atualizado.');
  } catch (err) { falha(err); }
});

document.addEventListener('click', async e => {
  const b = e.target.closest('button'); if (!b) return;
  const d = b.dataset;
  try {
    if (d.tela) { tela = d.tela; await carregar(); }
    else if (d.editar !== undefined) editar(+d.editar);
    else if (d.fechar !== undefined) $('#editor').close();
    else if (d.alternar) {
      const s = dados.sabores.find(x => x.id === +d.id);
      const corpo = {...s, ativo: !!s.ativo, esgotado: !!s.esgotado};
      corpo[d.alternar] = !s[d.alternar];
      await salvar('sabores/' + s.id, 'PUT', corpo);
    } else if (d.excluir) {
      if (confirm('Excluir este sabor? Os pedidos antigos continuam no histórico.')) await salvar('sabores/' + d.excluir, 'DELETE', {}, 'Sabor excluído.');
    } else if (d.excluirCat) {
      if (confirm('Excluir esta categoria?')) await salvar('categorias/' + d.excluirCat, 'DELETE', {}, 'Categoria excluída.');
    } else if (b.id === 'sair') { await api('admin/sair', 'POST', {}); mostrarLogin(); }
  } catch (err) { falha(err); }
});

document.addEventListener('submit', async e => {
  e.preventDefault();
  const f = e.target, botao = e.submitter || $('button', f), d = Object.fromEntries(new FormData(f));
  botao.disabled = true;
  try {
    if (f.id === 'login') { await api('admin/login', 'POST', d); f.reset(); $('.erro', f).textContent = ''; await carregar(); }
    else if (f.id === 'sabor') {
      const id = +f.dataset.id;
      await salvar(id ? 'sabores/' + id : 'sabores', id ? 'PUT' : 'POST', {...d, preco: centavos(d.preco), categoria_id: +d.categoria_id,
        ativo: !!d.ativo, esgotado: !!d.esgotado, remover_foto: !!d.remover_foto, nova_foto: fotoNova});
      $('#editor').close();
    } else if (f.id === 'precos') {
      if (confirm('Aplicar este preço a todos os sabores escolhidos?')) await salvar('precos', 'POST', {categoria_id: +d.categoria_id, preco: centavos(d.preco)}, 'Preços atualizados.');
    } else if (f.id === 'nova-cat') await salvar('categorias', 'POST', d, 'Categoria criada.');
    else if (f.dataset.cat) await salvar('categorias/' + f.dataset.cat, 'PUT', d);
    else if (f.id === 'config') {
      const corpo = {...d, fuso: Number(d.fuso), taxa_entrega: centavos(d.taxa_entrega), pedido_minimo: centavos(d.pedido_minimo),
        horarios: DIAS.map((_, i) => ({aberto: !!d['d' + i], abre: d['a' + i], fecha: d['f' + i]}))};
      for (const k of ['aceitar_fechado', 'entrega_ativa', 'retirada_ativa']) corpo[k] = !!d[k];
      await salvar('config', 'PUT', corpo, 'Configurações salvas.');
    } else if (f.id === 'senha') await salvar('senha', 'POST', d, 'Senha trocada.');
  } catch (err) {
    const p = $('.erro', f);
    if (p && (f.id === 'login' || err.status !== 401)) p.textContent = err.message; else falha(err);
  } finally { botao.disabled = false; }
});

carregar().catch(e => { mostrarLogin(); if (e.status !== 401) aviso(e.message); });
/* novos pedidos aparecem sozinhos, sem atrapalhar quem está digitando */
setInterval(async () => {
  if (document.hidden || $('#painel').hidden || $('#editor').open || !['inicio', 'pedidos'].includes(tela)) return;
  if (document.activeElement?.matches('select,input')) return;
  try { dados = await api('admin/dados'); await pintar(true); } catch (e) { if (e.status === 401) mostrarLogin(); }
}, 15000);
