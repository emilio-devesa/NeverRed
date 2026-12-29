/* NeverRed — constantes compartidas del frontal (A-04.1). */

/** Clave local histórica (datos de la versión anterior a las cuentas). */
export const STORAGE_KEY = 'neverred_v1';

/** Quién tiene la sesión abierta en este navegador y cuándo lo confirmó el
 *  servidor. Solo con «Recuérdame»: con ella se puede abrir su copia sin
 *  conexión durante OFFLINE_DAYS, lo que dura una sesión (U-39). */
export const LAST_KEY = STORAGE_KEY + ':last';
export const OFFLINE_DAYS = 30;
/** Se salió sin conexión: la sesión se cierra en cuanto vuelva (D-132). */
export const LEAVING_KEY = STORAGE_KEY + ':leaving';

/** Divisas en uso (ISO 4217) con dos decimales o ninguno, que es lo que guarda el
 *  libro. Faltan las de tres: BHD, IQD, JOD, KWD, LYD, OMR y TND (U-42). */
export const CURRENCIES = ('AED AFN ALL AMD AOA ARS AUD AWG AZN BAM BBD BDT BIF BMD BND BOB BRL BSD BTN BWP BYN BZD '
  + 'CAD CDF CHF CLP CNY COP CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD '
  + 'HKD HNL HTG HUF IDR ILS INR IRR ISK JMD JPY KES KGS KHR KMF KPW KRW KYD KZT LAK LBP LKR LRD LSL MAD MDL MGA MKD '
  + 'MMK MNT MOP MRU MUR MVR MWK MXN MYR MZN NAD NGN NIO NOK NPR NZD PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF '
  + 'SAR SBD SCR SDG SEK SGD SHP SLE SOS SRD SSP STN SVC SYP SZL THB TJS TMT TOP TRY TTD TWD TZS UAH UGX USD UYU UZS '
  + 'VES VND VUV WST XAF XCD XCG XOF XPF YER ZAR ZMW ZWG').split(' ');

/** Lo que se lee como mucho de un archivo que se importa (D-108). El servidor
 *  admite 10 MB, pero una copia exportada va con sangrías y ocupa el triple. */
export const MAX_FILE_MB = 50;

/** Colores de los gráficos. Se distinguen entre sí con los tipos habituales de
 *  daltonismo y sobre los dos temas (U-09): `usability.test.mjs` lo comprueba.
 *  Las muestras de la leyenda (`.legend-chip`, styles.css) son las mismas. */
export const SERIES_COLORS = ['#3987e5', '#d95926', '#008877', '#8822ff', '#cc66aa'];
export const [INCOME_COLOR, EXPENSE_COLOR, GAIN_COLOR] = SERIES_COLORS;

/** Plan de cuentas base con el que empieza cada usuario. */
export const BASE_ACCOUNTS = [
  { code: '570', name: 'Caja · Efectivo', type: 'Activo' },
  { code: '572', name: 'Banco cuenta principal', type: 'Activo' },
  { code: '573', name: 'Ahorros', type: 'Activo' },
  { code: '520', name: 'Tarjeta de crédito', type: 'Pasivo' },
  { code: '521', name: 'Préstamos por pagar', type: 'Pasivo' },
  { code: '101', name: 'Capital inicial', type: 'Patrimonio' },
  { code: '700', name: 'Sueldos y salarios', type: 'Ingreso' },
  { code: '701', name: 'Ingresos extra', type: 'Ingreso' },
  { code: '600', name: 'Alquiler / Vivienda', type: 'Gasto' },
  { code: '601', name: 'Comida y supermercado', type: 'Gasto' },
  { code: '602', name: 'Transporte', type: 'Gasto' },
  { code: '603', name: 'Ocio y suscripciones', type: 'Gasto' },
  { code: '604', name: 'Salud', type: 'Gasto' },
];

/** Cómo se llamó la cuenta 101 en japonés y en chino hasta la 2.20.0: como el capital de una
 *  inversión (U-53). Quien la tiene así la conserva: «Restablecer plan base» no la repite. */
export const OLD_CAPITAL_NAMES = ['初期元本', '初始本金'];

/** Primer código de cada tipo en el plan base: las cuentas nuevas sin código
 *  toman el siguiente libre (U-43). */
export const FIRST_CODE = { Activo: 570, Pasivo: 520, Patrimonio: 101, Ingreso: 700, Gasto: 600 };

/** Cuentas del plan base que buscan el asistente y los accesos rápidos: código,
 *  tipo y palabra del nombre. Manda el código, porque el nombre cambia con el
 *  idioma (U-30, U-31); la palabra sirve a quien lleva sus propios códigos. */
export const ACCOUNT_ROLES = {
  cash: ['570', 'Activo', 'efectivo'],
  bank: ['572', 'Activo', 'banco'],
  savings: ['573', 'Activo', 'ahorro'],
  card: ['520', 'Pasivo', 'tarjeta'],
  capital: ['101', 'Patrimonio', 'capital'],
  salary: ['700', 'Ingreso', 'sueldo'],
  food: ['601', 'Gasto', 'comida'],
};

/** Demo: desde la 2.14 cada visitante tiene una cuenta temporal propia en
 *  este dominio reservado (S-48). `demo@neverred.local` era la cuenta
 *  compartida de versiones anteriores. */
export const DEMO_EMAIL = 'demo@neverred.local';
export const DEMO_DOMAIN = 'demo.neverred.invalid';
export function isDemoUser(user) {
  if (!user) return false;
  const email = String(user.email || '').toLowerCase();
  return user.demo === true || email === DEMO_EMAIL || email.endsWith('@' + DEMO_DOMAIN);
}

/** Usuarios recordados en este navegador (estilo login de macOS). */
export const KNOWN_KEY = 'neverred_known_users';

/** Valores iniciales de los simuladores (nunca se persisten). */
export const SIM_DEFAULTS = {
  loanAmount: '120000', loanRate: '3', loanYears: '25', loanComp: '12', loanPay: '12',
  loanGrace: '0', loanOpenFee: '0', loanPrepayFee: '0', loanCancel: '',
  yldInitial: '10000', yldContrib: '200', yldFreq: '12', yldTiming: 'fin', yldRate: '5', yldComp: '12',
  yldYears: '10', yldGrowth: '0', yldFee: '0', yldTax: '0', yldInflation: '0',
};
