"""Previsão simples da despesa do próximo mês, com a métrica de erro explicada.

Três métodos, todos fáceis de explicar:
  media_3m   média dos 3 últimos meses fechados
  ponderada  média dos 3 últimos meses com pesos 3, 2 e 1 (o mais recente pesa mais)
  sazonal    o mesmo mês do ano anterior, corrigido pela tendência dos últimos 3 meses
             (despesa recente / despesa dos mesmos 3 meses no ano anterior)

Cada método é testado "como se fosse no passado" (backtest): para cada um dos últimos
6 meses fechados, prevê usando só os meses anteriores e compara com o que aconteceu.
O erro é o MAE (erro absoluto médio, em reais) e o MAPE (erro percentual médio).
Vence o método com menor MAE, e ele faz a previsão do próximo mês.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

METODOS = ("media_3m", "ponderada", "sazonal")
EXPLICACAO = {
    "media_3m": "média dos 3 últimos meses",
    "ponderada": "média dos 3 últimos meses, com mais peso para o mais recente",
    "sazonal": "mesmo mês do ano passado, corrigido pela tendência recente",
}


@dataclass
class Resultado:
    mes: str                 # AAAA-MM previsto
    valor: float             # previsão em reais
    metodo: str
    mae: float               # erro absoluto médio no backtest, em reais
    mape: float              # erro percentual médio no backtest
    meses_testados: int
    comparacao: pd.DataFrame  # MAE e MAPE de cada método

    @property
    def explicacao(self) -> str:
        pct = f"{self.mape:.1f}".replace(".", ",")
        return (f"Previsão para {self.mes}: {reais(self.valor)} ({EXPLICACAO[self.metodo]}). "
                f"Nos últimos {self.meses_testados} meses fechados, este método errou em média {reais(self.mae)} ({pct}%).")

def reais(valor: float) -> str:
    """1234.5 -> 'R$ 1.234,50'"""
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def serie_mensal(tabelas: dict[str, pd.DataFrame]) -> pd.Series:
    """Despesa total (em reais) de cada mês fechado, sem buracos; o mês da última transação fica de fora."""
    f, t, tp = tabelas["fato_transacao"], tabelas["dim_tempo"], tabelas["dim_tipo"]
    despesa = tp.loc[tp["tipo"] == "expense", "tipo_id"].iloc[0]
    meses = t.loc[t["data_id"] <= f["data_id"].max(), "ano_mes"].drop_duplicates().sort_values()
    soma = (f[f["tipo_id"] == despesa].merge(t[["data_id", "ano_mes"]], on="data_id")
            .groupby("ano_mes")["valor_centavos"].sum())
    serie = soma.reindex(meses, fill_value=0) / 100
    return serie.iloc[:-1]  # o mês corrente ainda não terminou


def prever(historico: pd.Series, metodo: str) -> float | None:
    """Prevê o mês seguinte ao último da série. None quando não há histórico suficiente."""
    v = historico.to_numpy(dtype=float)
    if len(v) < 3:
        return None
    if metodo == "media_3m":
        return float(v[-3:].mean())
    if metodo == "ponderada":
        return float((v[-3:] * [1, 2, 3]).sum() / 6)
    if metodo == "sazonal":
        if len(v) < 15:  # precisa do mesmo mês do ano anterior e dos 3 meses antes dele
            return None
        # a série termina no mês M e a previsão é de M+1: o mesmo mês do ano passado (M-11) está na posição -12,
        # e os 3 meses recentes (M-2..M) se comparam com os mesmos 3 do ano anterior (M-14..M-12)
        ano_passado, recente, antes = v[-12], v[-3:].sum(), v[-15:-12].sum()
        return float(ano_passado * (recente / antes)) if antes else float(ano_passado)
    raise ValueError(f"método desconhecido: {metodo}")


def backtest(serie: pd.Series, meses: int = 6) -> pd.DataFrame:
    linhas = []
    for metodo in METODOS:
        erros, percentuais = [], []
        for i in range(len(serie) - meses, len(serie)):
            previsto = prever(serie.iloc[:i], metodo) if i > 0 else None
            if previsto is None:
                continue
            real = float(serie.iloc[i])
            erros.append(abs(previsto - real))
            if real:
                percentuais.append(abs(previsto - real) / real * 100)
        if len(erros) == meses:
            linhas.append({"metodo": metodo, "mae": round(sum(erros) / meses, 2),
                           "mape": round(sum(percentuais) / len(percentuais), 1) if percentuais else None})
    return pd.DataFrame(linhas, columns=["metodo", "mae", "mape"])


def proximo_mes(ano_mes: str) -> str:
    return (pd.Period(ano_mes, freq="M") + 1).strftime("%Y-%m")


def previsao(tabelas: dict[str, pd.DataFrame], meses_teste: int = 6) -> Resultado | None:
    """Escolhe o melhor método no backtest e prevê o mês corrente (o primeiro ainda não fechado)."""
    serie = serie_mensal(tabelas)
    if len(serie) < meses_teste + 3:
        return None
    comparacao = backtest(serie, meses_teste).sort_values(["mae", "metodo"]).reset_index(drop=True)
    if comparacao.empty:
        return None
    melhor = comparacao.iloc[0]
    return Resultado(mes=proximo_mes(serie.index[-1]), valor=round(prever(serie, melhor["metodo"]), 2),
                     metodo=melhor["metodo"], mae=float(melhor["mae"]), mape=float(melhor["mape"]),
                     meses_testados=meses_teste, comparacao=comparacao)
