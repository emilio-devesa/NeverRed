/// Tipo de una cuenta contable.
///
/// Los valores forman parte del formato de datos que comparte con la 2.9.1:
/// no se traducen ni se cambian. Para mostrarlos se localizan aparte.
public enum AccountType: String, CaseIterable, Codable, Sendable {
    case asset = "Activo"
    case liability = "Pasivo"
    case equity = "Patrimonio"
    case income = "Ingreso"
    case expense = "Gasto"
}
