"""
Cache das séries de mercado, com último valor conhecido.

Existe porque st.cache_data sozinho não resolve o que o projeto pede:
quando o TTL vence, ele DESCARTA o valor. Se a API estiver fora do ar
nesse exato momento, a tela fica sem nada — o oposto do comportamento
desejado para um painel de informação.

Aqui o valor guardado nunca é descartado por tempo. O tempo decide
apenas se ele ainda está fresco; quem decide o que fazer com uma série
vencida é a tela: tenta atualizar e, se a fonte falhar, mostra a antiga
com aviso.

Objeto comum, sem Streamlit: o st.cache_resource só segura a instância
única no processo. Isso o torna testável sem interface.

Limitação assumida: o cache vive na memória do processo. Reinício do app
esvazia, e aí o primeiro acesso depende da fonte estar no ar. Gravar em
disco não ajudaria (o disco do Streamlit Cloud também é recriado), e
gravar no banco contraria a decisão de não persistir série de mercado
nesta fase.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from src.analises.mercado.series import Serie


@dataclass(frozen=True)
class EntradaDeCache:
    """Uma série guardada e o instante em que foi guardada."""

    serie: Serie
    guardada_em: datetime

    def idade(self, agora: datetime | None = None) -> timedelta:
        return (agora or datetime.now(UTC)) - self.guardada_em


class CacheDeSeries:
    """
    Guarda a última série obtida de cada indicador.

    Não expira nada sozinho: expirar é jogar fora justamente o que
    serviria de rede de segurança. A validade é consultada, não imposta.
    """

    def __init__(self) -> None:
        self._entradas: dict[str, EntradaDeCache] = {}

    def guardar(
        self,
        codigo: str,
        serie: Serie,
        agora: datetime | None = None,
    ) -> None:
        self._entradas[codigo] = EntradaDeCache(
            serie=serie,
            guardada_em=agora or datetime.now(UTC),
        )

    def obter(self, codigo: str) -> EntradaDeCache | None:
        """A entrada guardada, fresca ou não, ou None se nunca houve."""
        return self._entradas.get(codigo)

    def esta_fresca(
        self,
        codigo: str,
        horas: int,
        agora: datetime | None = None,
    ) -> bool:
        """
        Diz se a entrada ainda vale sem nova consulta.

        Ausente conta como não fresca, e não como erro: a tela trata os
        dois casos do mesmo jeito — vai buscar.
        """
        entrada = self._entradas.get(codigo)
        if entrada is None:
            return False

        return entrada.idade(agora) < timedelta(hours=horas)

    def limpar(self) -> None:
        """Esvazia. Serve ao teste e a um botão de atualizar na tela."""
        self._entradas.clear()