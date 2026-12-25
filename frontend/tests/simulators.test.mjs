// Tests de los simuladores (lib/contabilidad.js). Sin dependencias:
//   node --test frontend/tests/
import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import NR from '../../lib/contabilidad.js';

// El caso sencillo, el único que había antes de la 2.14.2: cuota o aportación
// mensual y capitalización mensual. Sus resultados no pueden cambiar.
function loanQuote(principal, rate, years) {
  const q = NR.loanPlan({ principal, rate, years });
  if (q.error) return null;
  return { monthly: q.payment, total: q.total, interest: q.interest,
    schedule: q.schedule.map(s => ({ year: s.year, capital: s.capital, interest: s.interest })) };
}
function yieldGrowth(initial, contribution, rate, years) {
  const g = NR.yieldPlan({ initial, contribution, rate, years });
  if (g.error) return null;
  if (g.tooBig) return g;
  return { invested: g.invested, final: g.final, gain: g.gain,
    yearly: g.yearly.map(y => ({ year: y.year, invested: y.invested, value: y.value })) };
}

describe('loanQuote', () => {
  it('cuota francesa conocida: 120.000 € al 3 % a 25 años ≈ 569,05 €', () => {
    const q = loanQuote(120000, 3, 25);
    assert.ok(Math.abs(q.monthly - 569.05) < 0.05, 'cuota=' + q.monthly);
    assert.equal(q.schedule.length, 25);
    const cap = q.schedule.reduce((s, y) => s + y.capital, 0);
    assert.ok(Math.abs(cap - 120000) < 1, 'capital amortizado=' + cap);
    assert.ok(Math.abs(q.total - (120000 + q.interest)) < 1);
  });
  it('sin intereses: cuota = principal / meses', () => {
    const q = loanQuote(12000, 0, 1);
    assert.equal(q.monthly, 1000);
    assert.equal(q.interest, 0);
  });
  it('rechaza entradas inválidas', () => {
    assert.equal(loanQuote(0, 3, 25), null);
    assert.equal(loanQuote(-5, 3, 25), null);
    assert.equal(loanQuote(1000, 101, 5), null);
    assert.equal(loanQuote(1000, 3, 0), null);
    assert.equal(loanQuote(1000, 3, 2.5), null);
    assert.equal(loanQuote(1000, 3, 51), null);
    assert.equal(loanQuote('hola', 3, 5), null);
  });
});

describe('yieldGrowth', () => {
  it('10.000 € + 200 €/mes al 5 % durante 10 años', () => {
    const g = yieldGrowth(10000, 200, 5, 10);
    assert.equal(g.invested, 34000);
    assert.ok(g.final > g.invested, 'hay ganancia');
    assert.equal(g.gain, NR.round2(g.final - g.invested));
    assert.equal(g.yearly.length, 10);
    // ≈47.500 € con capitalización mensual
    assert.ok(Math.abs(g.final - 47526) < 1500, 'final=' + g.final);
  });
  it('sin rentabilidad: final = aportado', () => {
    const g = yieldGrowth(5000, 100, 0, 3);
    assert.equal(g.final, 8600);
    assert.equal(g.gain, 0);
  });
  it('rechaza entradas inválidas', () => {
    assert.equal(yieldGrowth(-1, 100, 5, 10), null);
    assert.equal(yieldGrowth(1000, -100, 5, 10), null);
    assert.equal(yieldGrowth(1000, 100, 101, 10), null);
    assert.equal(yieldGrowth(1000, 100, 5, 0), null);
    assert.equal(yieldGrowth(1000, 100, 5, 51), null);
  });
});

describe('D-64: casos límite', () => {
  const cents = NR.toCents;
  it('el total menos el capital es igual a los intereses, también en el cuadro', () => {
    for (const [p, rate, years] of [[1000, 3, 3], [120000, 3, 25], [1000, 0, 3], [0.01, 5, 50], [999.99, 7.77, 13],
      [1e9, 100, 50], [1e9, 0.01, 50], [33333.33, 21.5, 30], [1, 100, 1]]) {
      const q = loanQuote(p, rate, years);
      const label = [p, rate, years].join('/');
      const sum = key => q.schedule.reduce((s, y) => s + cents(y[key]), 0);
      assert.equal(cents(q.total) - cents(p), cents(q.interest), label);
      assert.equal(sum('capital'), cents(p), label);
      assert.equal(sum('interest'), cents(q.interest), label);
      assert.ok(q.schedule.every(y => y.capital >= 0 && y.interest >= 0), label);
      assert.equal(q.schedule.length, years, label);
    }
    assert.equal(loanQuote(1000, 3, 3).interest, 46.92);
    assert.equal(loanQuote(1000, 3, 3).total, 1046.92);
  });
  it('un interés vacío no es un 0 %', () => {
    for (const blank of ['', '  ', null, undefined]) {
      assert.equal(loanQuote(1000, blank, 3), null);
      assert.equal(yieldGrowth(1000, 10, blank, 3), null);
    }
    assert.equal(loanQuote(1000, '0', 1).interest, 0);
    assert.equal(yieldGrowth(1000, '', '5', 1).invested, 1000);
  });
  it('un resultado desmedido se señala en vez de mostrar decenas de cifras', () => {
    assert.deepEqual(yieldGrowth(1e9, 1e7, 100, 50), { tooBig: true });
    assert.ok(yieldGrowth(1e9, 0, 5, 50).final > 1e9);
  });
});

describe('loanPlan: capitalización, periodicidad y extras', () => {
  const base = { principal: 120000, rate: 3, years: 25 };
  const L = o => NR.loanPlan({ ...base, ...o });
  const cents = NR.toCents;
  const consistent = (q, label) => {
    const sum = key => q.schedule.reduce((s, y) => s + cents(y[key]), 0);
    assert.equal(sum('capital'), cents(base.principal), label);
    assert.equal(cents(q.total), cents(base.principal) + cents(q.interest) + cents(q.fees), label);
    assert.equal(sum('interest'), cents(q.interest), label);
    assert.ok(q.schedule.every(y => y.capital >= 0 && y.interest >= 0 && y.balance >= 0), label);
    assert.equal(q.schedule.at(-1).balance, 0, label);
  };
  it('por defecto da lo mismo que loanQuote, con TAE', () => {
    const q = L({});
    assert.equal(q.payment, loanQuote(120000, 3, 25).monthly);
    assert.equal(q.tae, 3.04); // (1 + 0,03/12)^12 − 1
    assert.equal(q.savings, null);
    consistent(q, 'base');
  });
  it('cuota trimestral con capitalización trimestral: fórmula francesa con i = TIN/4', () => {
    const q = L({ pay: 4, comp: 4 });
    assert.equal(q.payment, NR.round2(120000 * 0.0075 / (1 - Math.pow(1.0075, -100))));
    assert.equal(q.periodsPerYear, 4);
    consistent(q, 'trimestral');
  });
  it('capitalización diaria con cuota mensual: tipo equivalente, algo más caro', () => {
    const i = Math.pow(1 + 0.03 / 365, 365 / 12) - 1;
    const q = L({ comp: 365 });
    assert.equal(q.payment, NR.round2(120000 * i / (1 - Math.pow(1 + i, -300))));
    assert.ok(q.interest > L({}).interest);
  });
  it('carencia: solo intereses y después la cuota del plazo que queda', () => {
    const q = L({ graceMonths: 12 });
    assert.equal(q.gracePayment, 300);
    assert.equal(q.payment, NR.round2(120000 * 0.0025 / (1 - Math.pow(1.0025, -288))));
    consistent(q, 'carencia');
    assert.match(L({ graceMonths: 5, pay: 4 }).error, /múltiplo de 3 meses/);
    assert.match(L({ graceMonths: 300 }).error, /menor que el plazo/);
  });
  it('la comisión de apertura cuenta en el total y en la TAE, no en los intereses', () => {
    const q = L({ openFeePct: 1 });
    assert.equal(q.openFee, 1200);
    assert.equal(q.interest, L({}).interest);
    assert.ok(q.tae > 3.04);
    consistent(q, 'apertura');
  });
  it('amortizar reduciendo plazo acorta el préstamo; reduciendo cuota la baja', () => {
    const plazo = L({ extras: [{ month: 24, amount: 20000, mode: 'plazo' }] });
    assert.ok(plazo.months < 300);
    assert.equal(plazo.lastPayment, plazo.payment);
    assert.equal(plazo.savings.months, 300 - plazo.months);
    consistent(plazo, 'plazo');
    const cuota = L({ extras: [{ month: 24, amount: 20000, mode: 'cuota' }], prepayFeePct: 1 });
    assert.equal(cuota.months, 300);
    assert.ok(cuota.lastPayment < cuota.payment);
    assert.equal(cuota.prepayFees, 200);
    assert.ok(cuota.savings.interest > 0 && cuota.savings.interest < plazo.savings.interest);
    consistent(cuota, 'cuota');
  });
  it('cancelación: paga el saldo tras la cuota del mes, con su comisión, y lo posterior no se aplica', () => {
    const q = L({ cancelMonth: 60, prepayFeePct: 0.5, extras: [{ month: 100, amount: 5 }] });
    const left = 120000 * (1 - Math.pow(1.0025, 60 - 300)) / (1 - Math.pow(1.0025, -300));
    assert.equal(q.cancel.balance, NR.round2(left));
    assert.equal(q.cancel.amount, NR.round2(left * 1.005));
    assert.equal(q.months, 60);
    assert.deepEqual(q.ignored, [1]);
    assert.equal(q.schedule.length, 5);
    consistent(q, 'cancelación');
  });
  it('una amortización mayor que la deuda la liquida', () => {
    const q = L({ extras: [{ month: 12, amount: 1e9 }] });
    assert.equal(q.months, 12);
    consistent(q, 'liquida');
  });
  it('filas vacías no cuentan; incompletas o fuera de plazo, error con su número', () => {
    assert.equal(L({ extras: [{ month: '', amount: '' }] }).payment, L({}).payment);
    assert.match(L({ extras: [{ month: '', amount: '' }, { month: 400, amount: 1 }] }).error, /Amortización 2: el mes va de 1 a 300/);
    assert.match(L({ extras: [{ month: 3, amount: '' }] }).error, /Amortización 1: el importe/);
    assert.match(L({ cancelMonth: 301 }).error, /cancelación va de 1 a 300/);
    assert.match(L({ comp: 52 }).error, /capitalización/);
    assert.match(L({ pay: 365 }).error, /periodicidad/);
    assert.match(L({ openFeePct: 100 }).error, /apertura/);
  });
});

describe('yieldPlan: capitalización, aportaciones y extras', () => {
  const Y = o => NR.yieldPlan({ initial: 1000, contribution: 0, rate: 10, years: 2, ...o });
  it('por defecto da lo mismo que yieldGrowth', () => {
    const a = NR.yieldPlan({ initial: 10000, contribution: 200, rate: 5, years: 10 });
    assert.equal(a.final, yieldGrowth(10000, 200, 5, 10).final);
  });
  it('capitalización anual, trimestral y diaria', () => {
    assert.equal(Y({ comp: 1 }).final, 1210);
    assert.equal(Y({ comp: 4, rate: 4, years: 1 }).final, 1040.6);
    assert.equal(Y({ comp: 365, rate: 5, years: 1 }).final, NR.round2(1000 * Math.pow(1 + 0.05 / 365, 365)));
    assert.equal(Y({ comp: 4, rate: 4, years: 1 }).tae, 4.06);
  });
  it('con capitalización trimestral, lo aportado a mitad de trimestre gana interés simple hasta su cierre', () => {
    // 100 € al final de cada mes al 12 %: el 1.er trimestre da 1 + 2 = 3 € y
    // queda en 303; calculado a mano, el año acaba en 1.267,638981.
    const g = Y({ initial: 0, contribution: 100, rate: 12, comp: 4, years: 1 });
    assert.equal(g.final, 1267.64);
    assert.notEqual(g.final, Y({ initial: 0, contribution: 100, rate: 12, years: 1 }).final);
  });
  it('aportar al inicio del periodo rinde más que al final', () => {
    const fin = Y({ initial: 0, contribution: 100, years: 1 }), ini = Y({ initial: 0, contribution: 100, timing: 'inicio', years: 1 });
    assert.equal(fin.invested, 1200);
    assert.equal(ini.invested, 1200);
    assert.ok(ini.final > fin.final);
  });
  it('aportación anual que sube un 10 % cada año', () => {
    const g = Y({ initial: 0, contribution: 1000, freq: 1, rate: 0, growthPct: 10, years: 3 });
    assert.equal(g.invested, 3310);
    assert.equal(g.final, 3310);
  });
  it('comisión, impuesto e inflación', () => {
    const g = Y({ feePct: 1, taxPct: 19, inflationPct: 2 });
    assert.ok(g.final < Y({}).final);
    assert.equal(NR.round2(1000 + g.interest - g.fees), g.final);
    assert.equal(g.tax, NR.round2(g.gain * 0.19));
    assert.equal(g.net, NR.round2(g.final - g.tax));
    assert.equal(g.real, NR.round2(g.net / 1.02 ** 2));
    assert.equal(Y({ rate: 0, taxPct: 50 }).tax, 0, 'sin ganancia no hay impuesto');
  });
  it('una retirada mayor que el saldo se limita a lo que hay y se avisa', () => {
    const g = Y({ withdrawals: [{ month: 12, amount: 5000 }] });
    assert.equal(g.final, 0);
    assert.deepEqual(g.capped, [1]);
    assert.equal(g.gain, NR.round2(g.withdrawn - 1000));
  });
  it('errores con su motivo', () => {
    assert.match(Y({ freq: 365 }).error, /frecuencia/);
    assert.match(Y({ feePct: 101 }).error, /comisión de gestión/);
    assert.match(Y({ withdrawals: [{ month: 25, amount: 1 }] }).error, /Retirada 1: el mes va de 1 a 24/);
    assert.match(Y({ rate: '' }).error, /rentabilidad/);
  });
});
