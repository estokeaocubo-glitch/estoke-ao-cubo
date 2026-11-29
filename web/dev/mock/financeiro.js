// Mock da Frente B — financeiro/relatórios (Marco 4; somente desenvolvimento, fora do build).
// Só a frente dona edita este arquivo. Cada método espelha o contrato e as validações da ponte real
// e devolve o envelope { ok, data, error } pelos helpers recebidos em `ctx`.

/** @param {{ ok: Function, fail: Function, previewCfg: object, emitMock: Function, guardarSimulado: Function }} ctx */
export function criarMockFinanceiro(ctx) {
  void ctx;
  return {};
}
