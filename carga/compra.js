// Cada usuário virtual (VU) é um comprador que faz uma única tentativa de compra,
// todos começando ao mesmo tempo.
import { sleep } from 'k6';
import http from 'k6/http';
import { Counter, Trend } from 'k6/metrics';

const API = __ENV.API_URL;
const COMPRADORES = Number(__ENV.COMPRADORES);
const INGRESSOS = Number(__ENV.INGRESSOS);
const CLIQUES = Number(__ENV.CLIQUES || 1); // 2 simula o clique duplo
const ESPERA = __ENV.ESPERA === '1'; // quem fica de fora entra na lista de espera

// Numbered seats: each buyer tries random seats until getting one or hearing "sold out".
const SEATED = __ENV.SEATED === '1';
// An event with sections (talk, sports, music or online). Each buyer goes for a random
// one, larger sections more often, and INGRESSOS is ignored: the place has its own size.
const CATEGORY = __ENV.CATEGORY || '';

const confirmadas = new Counter('compras_confirmadas');
const repetidas = new Counter('compras_repetidas');
const esgotadas = new Counter('compras_esgotadas');
const naEspera = new Counter('entraram_na_espera');
const seatsLost = new Counter('seats_lost_to_someone_faster');
const erros = new Counter('compras_com_erro');
const duracaoConfirmadas = new Trend('duracao_confirmadas', true);

export const options = {
  scenarios: {
    abertura_das_vendas: {
      executor: 'per-vu-iterations',
      vus: COMPRADORES,
      iterations: 1,
      maxDuration: '2m',
    },
  },
  teardownTimeout: '90s',
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
};

// "Esgotado" (409) é uma resposta correta, não uma falha.
http.setResponseCallback(http.expectedStatuses(200, 201, 409));

const json = { headers: { 'Content-Type': 'application/json' } };

export function setup() {
  const r = http.post(
    `${API}/eventos`,
    JSON.stringify(
      CATEGORY
        ? { nome: __ENV.EVENTO, category: CATEGORY, price_cents: 5000 }
        : { nome: __ENV.EVENTO, capacidade: INGRESSOS, seated: SEATED },
    ),
    json,
  );
  if (r.status !== 201) throw new Error(`Falha ao criar evento: ${r.status} ${r.body}`);
  sleep(3); // o evento é anunciado antes de as vendas abrirem: dá tempo de o painel achá-lo
  return { eventoId: r.json('id'), sections: r.json('sections') };
}

function randomSection(sections) {
  let place = Math.random() * sections.reduce((sum, s) => sum + (s.capacity || 1), 0);
  return sections.find((s) => (place -= s.capacity || 1) < 0) || sections[0];
}

function chooseSeats(eventoId, capacity, section) {
  const tried = new Set();
  while (tried.size < capacity) {
    let seat = 1 + Math.floor(Math.random() * capacity);
    while (tried.has(seat)) seat = (seat % capacity) + 1;
    tried.add(seat);
    const r = http.post(
      `${API}/eventos/${eventoId}/compras`,
      JSON.stringify({ comprador: `comprador-${__VU}`, seat, section_id: section }),
      { headers: { ...json.headers, 'Idempotency-Key': `${eventoId}-${__VU}-${seat}` } },
    );
    if (r.status === 201) {
      confirmadas.add(1);
      return duracaoConfirmadas.add(r.timings.duration);
    }
    if (r.status !== 409) return erros.add(1);
    if (r.json('code') !== 'seat_taken') return esgotadas.add(1);
    seatsLost.add(1);
  }
}

export default function ({ eventoId, sections }) {
  const section = CATEGORY ? randomSection(sections) : null;
  if (section && section.per_row) return chooseSeats(eventoId, section.capacity, section.id);
  if (SEATED && !CATEGORY) return chooseSeats(eventoId, INGRESSOS);
  const dados = JSON.stringify({
    comprador: `comprador-${__VU}`,
    section_id: section ? section.id : undefined,
  });
  const comChave = (chave) => ({ headers: { ...json.headers, 'Idempotency-Key': chave } });
  const chave = `evento-${eventoId}-comprador-${__VU}`;

  // A mesma chave em todos os cliques: é a mesma tentativa de compra.
  let conseguiu = false;
  const requisicao = {
    method: 'POST',
    url: `${API}/eventos/${eventoId}/compras`,
    body: dados,
    params: comChave(chave),
  };
  for (const r of http.batch(Array(CLIQUES).fill(requisicao))) {
    if (r.status !== 409) conseguiu = true;
    if (r.status === 201) {
      confirmadas.add(1);
      duracaoConfirmadas.add(r.timings.duration);
    } else if (r.status === 200) repetidas.add(1);
    else if (r.status === 409) esgotadas.add(1);
    else erros.add(1);
  }

  if (ESPERA && !conseguiu) {
    const r = http.post(`${API}/eventos/${eventoId}/espera`, dados, comChave(`${chave}-espera`));
    if (r.status === 201) naEspera.add(1);
    else if (r.status !== 409) erros.add(1); // 409: um ingresso acabou de voltar
  }
}

export function teardown({ eventoId }) {
  const auditar = () => http.get(`${API}/eventos/${eventoId}/auditoria`);
  console.log(`AUDITORIA ${auditar().body}`);
  if (__ENV.WAIT_PAYMENTS === '0') return; // the benchmark measures only the purchase

  // Os pagamentos continuam na fila depois da venda. Espera todos terminarem.
  const inicio = Date.now();
  let r = auditar();
  while (r.json('reservados') > 0 && Date.now() - inicio < 80000) {
    sleep(1);
    r = auditar();
  }
  console.log(`AUDITORIA FINAL (+${Math.round((Date.now() - inicio) / 1000)}s) ${r.body}`);
}
