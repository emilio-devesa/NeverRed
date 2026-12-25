"""Demo: una cuenta temporal por visitante y sus datos de muestra (S-48).

Hasta la 2.13 había una sola cuenta con contraseña pública que compartían
todos los visitantes: se expulsaban unos a otros y veían lo que escribía el
anterior. Ahora cada visitante tiene la suya, sin contraseña utilizable, y se
borra a las DEMO_TTL horas (accounts.sweep_accounts).
"""
import secrets

from validation import validate_data

# Cuenta compartida de 2.13 y anteriores: se borra al arrancar y ya no admite
# entrar con contraseña.
DEMO_EMAIL = "demo@neverred.local"
DEMO_NAME = "Demo"
# Dominio reservado (RFC 2606): nadie puede registrarse con él.
DEMO_DOMAIN = "demo.neverred.invalid"


def new_demo_email():
    return "demo-%s@%s" % (secrets.token_hex(8), DEMO_DOMAIN)


def is_demo_email(email):
    email = str(email or "").lower()
    return email == DEMO_EMAIL or email.endswith("@" + DEMO_DOMAIN)


def demo_data(t=str):
    """Genera 6 meses de contabilidad de muestra (dinámico, siempre actual). `t`
    traduce los nombres y las descripciones al idioma del visitante (U-48)."""
    import calendar
    import datetime
    import random
    random.seed(7)
    today = datetime.date.today()
    months = []
    y, m = today.year, today.month
    for _ in range(6):
        months.insert(0, (y, m, (y, m) == (today.year, today.month)))
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    acc = [
        ('a570', '570', 'Caja · Efectivo', 'Activo'),
        ('a572', '572', 'Banco cuenta principal', 'Activo'),
        ('a573', '573', 'Ahorros', 'Activo'),
        ('a520', '520', 'Tarjeta de crédito', 'Pasivo'),
        ('a101', '101', 'Capital inicial', 'Patrimonio'),
        ('a700', '700', 'Sueldos y salarios', 'Ingreso'),
        ('a701', '701', 'Ingresos extra', 'Ingreso'),
        ('a600', '600', 'Alquiler / Vivienda', 'Gasto'),
        ('a601', '601', 'Comida y supermercado', 'Gasto'),
        ('a602', '602', 'Transporte', 'Gasto'),
        ('a603', '603', 'Ocio y suscripciones', 'Gasto'),
        ('a604', '604', 'Salud', 'Gasto'),
        ('a605', '605', 'Suministros (luz, agua, internet)', 'Gasto'),
    ]
    accounts = [{'id': i, 'code': c, 'name': t(n), 'type': kind, 'archived': False}
                for i, c, n, kind in acc]
    entries, seq = [], [1]

    def add(date, desc, pairs):
        entries.append({'id': 'e%03d' % seq[0], 'n': seq[0], 'date': date, 'desc': desc,
                        'lines': [{'accountId': a, 'debit': db, 'credit': cr}
                                  for a, db, cr in pairs]})
        seq[0] += 1

    y0, m0, _ = months[0]
    add('%04d-%02d-01' % (y0, m0), t('Asiento de apertura'),
        [('a570', 800, 0), ('a572', 3500, 0), ('a101', 0, 4300)])
    supers = [t('Mercadona semanal'), t('Compra grande Carrefour'), t('Frutería del barrio')]
    ocios = [('Netflix + Spotify', 15.99), (t('Cena con amigos'), 42.5), (t('Cine'), 19.0),
             (t('Concierto'), 55.0), (t('Escapada fin de semana'), 120.0)]
    for idx, (y, m, current) in enumerate(months):
        last = calendar.monthrange(y, m)[1]
        top = min(last, today.day) if current else last
        P = lambda d: '%04d-%02d-%02d' % (y, m, min(d, top))
        mk = '%04d-%02d' % (y, m)
        add(P(1), t('Nómina del mes'), [('a572', 2450, 0), ('a700', 0, 2450)])
        add(P(5), t('Alquiler piso'), [('a600', 850, 0), ('a572', 0, 850)])
        add(P(3), t('Abono transporte'), [('a602', 40, 0), ('a572', 0, 40)])
        s = round(random.uniform(82, 112), 2)
        add(P(12), t('Suministros (luz, agua, internet)'), [('a605', s, 0), ('a572', 0, s)])
        for _ in range(3):
            g = round(random.uniform(45, 130), 2)
            add(P(random.randint(1, top)), random.choice(supers),
                [('a601', g, 0), ('a520', 0, g)])
        desc, imp = random.choice(ocios)
        add(P(random.randint(1, top)), desc, [('a603', imp, 0), ('a572', 0, imp)])
        add(P(20), t('Transferencia a ahorros'), [('a573', 200, 0), ('a572', 0, 200)])
        deuda = round(sum(l['credit'] - l['debit'] for e in entries
                          for l in e['lines'] if l['accountId'] == 'a520'
                          and e['date'].startswith(mk)), 2)
        if deuda > 0 and not current:
            add(P(last), t('Pago tarjeta de crédito'), [('a520', deuda, 0), ('a572', 0, deuda)])
    entries.sort(key=lambda e: (e['date'], e['n']))
    data = {'accounts': accounts, 'entries': entries, 'seq': seq[0], 'currency': 'EUR',
            'budgets': {'a601': 350, 'a603': 120},
            'recurring': [{'id': 'r001', 'desc': t('Alquiler piso'), 'day': 5,
                           'lastRun': '%04d-%02d' % (today.year, today.month),
                           'lines': [{'accountId': 'a600', 'debit': 850, 'credit': 0},
                                     {'accountId': 'a572', 'debit': 0, 'credit': 850}]}]}
    assert validate_data({**data}) is None
    return data
