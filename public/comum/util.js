const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const reais = c => (c / 100).toLocaleString('pt-BR', {style: 'currency', currency: 'BRL'});

async function api(rota, metodo = 'GET', dados) {
  let r;
  try {
    r = await fetch('/api/' + rota, {method: metodo, headers: {'X-Frute': '1', 'Content-Type': 'application/json'},
      body: dados ? JSON.stringify(dados) : undefined});
  } catch { throw new Error('Sem conexão com o servidor. Verifique a internet e tente de novo.'); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(j.erro || 'Não foi possível concluir.'), {status: r.status});
  return j;
}

let tempoAviso;
function aviso(msg) {
  const a = $('#aviso');
  a.textContent = msg; a.classList.add('ver');
  clearTimeout(tempoAviso);
  tempoAviso = setTimeout(() => a.classList.remove('ver'), 3200);
}

/* Desenho do geladinho no saquinho, usado enquanto o sabor não tem foto */
const geladinho = cor => `<svg viewBox="0 0 80 160" aria-hidden="true">
<path d="M31 24 22 4q9 7 16 1 8 8 20 0l-9 19z" fill="${esc(cor)}" opacity=".45"/>
<path d="M32 22h16c0 10 14 12 14 28v86c0 26-44 26-44 0V50c0-16 14-18 14-28z" fill="${esc(cor)}"/>
<path d="M28 52v82" stroke="#fff" stroke-width="7" stroke-linecap="round" opacity=".45"/>
<rect x="30" y="20" width="20" height="7" rx="3.5" fill="${esc(cor)}"/></svg>`;
const imagem = s => s.foto ? `<img src="/fotos/${esc(s.foto)}" alt="Geladinho de ${esc(s.nome)}" loading="lazy">` : geladinho(s.cor);
