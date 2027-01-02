from pathlib import Path
import math
import random
import time

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QPainter, QPainterPath, QPixmap, QTransform
from PySide6.QtWidgets import QWidget


class Avatar2D(QWidget):
    # Boca: limites e suavizacao das transicoes entre visemas.
    TRANSICAO_VISEMA_MS = 40
    LIMIAR_ABERTURA_BOCA = 0.20
    LIMIAR_FECHAMENTO_BOCA = 0.10
    SUAVIZACAO_ATAQUE = 0.65
    SUAVIZACAO_LIBERACAO = 0.40

    # Atualizacao independente e parametros da respiracao do corpo.
    INTERVALO_ANIMACAO_MS = 33
    RESPIRACAO_INFLACAO_MINIMA = 0.005
    RESPIRACAO_INFLACAO_MAXIMA = 0.03
    INTERVALO_RESPIRACAO_MINIMO_S = 3.5
    INTERVALO_RESPIRACAO_MAXIMO_S = 5
    DURACAO_FASE_RESPIRACAO_S = 2

    # Franja: amplitude da malha, velocidade variavel e pontos do lado esquerdo.
    AMPLITUDE_ABERTURA_FRANJA = 0.02
    VELOCIDADE_FRANJA_MINIMA = 0.1
    VELOCIDADE_FRANJA_MAXIMA = 1
    VELOCIDADE_FRANJA2_MINIMA = 0.15
    VELOCIDADE_FRANJA2_MAXIMA = 0.35
    FRANJA_MALHA_COLUNAS = 5
    FRANJA_MALHA_LINHAS = 7
    PIVO_ABERTURA_FRANJA = (3, 2)
    PONTOS_ABERTURA_FRANJA_LADO_ESQUERDO = frozenset(
        {
            (1, 1),
            (1, 2),
            (2, 1),
            (1, 3),
            (3, 3),
            (2, 2),
        }
    )
    # Segundo movimento independente da franja: pivô, amplitude e pontos do lado esquerdo.
    AMPLITUDE_ABERTURA_FRANJA2 = 0.08
    PIVO_ABERTURA_FRANJA2 = (3, 3)
    PONTOS_ABERTURA_FRANJA2_LADO_ESQUERDO = frozenset(
        {
            (2, 3),
            (2, 4),
            (1, 4),
            (3, 4),
            (3, 5),
            (3, 6),
            (3, 7),
            (2, 5),
            (2, 6),
            (2, 7),
            (1, 5),
        }
    )
    # Balanço da mecha pendente: pivôs presos, pontos móveis e ângulo máximo.
    AMPLITUDE_BALANCO_MECHA_RAD_MINIMA = 0.0
    AMPLITUDE_BALANCO_MECHA_RAD_MAXIMA = 0.12
    LIMIAR_GIRO_CABECA_MECHA_GRAUS = 3
    VELOCIDADE_MECHA_MINIMA = 0.3
    VELOCIDADE_MECHA_MAXIMA = 0.9
    PIVOS_BALANCO_MECHA = ((1, 4), (2, 4))
    PONTOS_BALANCO_MECHA_LADO_ESQUERDO = frozenset(
        {(1, 5), (2, 5), (2, 6), (3, 6), (1, 7), (2, 7)}
    )

    # Giro lento da cabeça em torno da junção com o pescoço.
    CABECA_GIRO_MINIMO_GRAUS = 0
    CABECA_GIRO_MAXIMO_GRAUS = 5
    CABECA_PERIODO_GIRO_S = 20
    MECHA_RETORNO_ELASTICIDADE = 10
    MECHA_RETORNO_AMORTECIMENTO = 20

    NOMES_BOCA = frozenset(("M", "I", "A", "Ã", "L", "TH", "O", "E", "S", "F", "U"))
    # Ajuste o tamanho de cada componente aqui. O valor multiplica o tamanho do PNG.
    # Aparência e posicionamento dos componentes do avatar.
    ESCALAS_RELATIVAS = {
        "olhos": 0.55,
        "boca": 0.75,
        **{
            nome: 0.75
            for nome in ("A", "M", "E", "I", "O", "U", "F", "L", "S", "TH", "Ã")
        },
        "cabeca": 1,
        "cabelo_atras": 1,
        "franja": 1,
    }
    # Posição proporcional ao corpo: (x, y), com 0.0 no início e 1.0 no fim.
    POSICOES = {
        "olhos": (0.505, 0.17),
        "cabeca": (0.5, 0),
        "cabelo_atras": (0.5, -0.06),
        "franja": (0.5, -0.08),
        #
        "boca": (0.505, 0.325),
        "M": (0.505, 0.325),
        "I": (0.505, 0.325),
        "A": (0.505, 0.315),
        "Ã": (0.505, 0.315),
        "L": (0.505, 0.315),
        "TH": (0.505, 0.315),
        "O": (0.505, 0.315),
        "E": (0.505, 0.318),
        "S": (0.505, 0.322),
        "F": (0.505, 0.32),
        "U": (0.505, 0.32),
    }
    # Arquivos PNG usados por cada peça do avatar.
    COMPONENTES = {
        "corpo": ("upper.png", "corpo"),
        "cabeca": ("cabeça.png", "cabeca"),
        "olhos_abertos": ("ollhos abertos.png", "olhos_abertos"),
        "olhos_fechados": ("ollhos fechado.png", "olhos_fechados"),
        **{
            f"boca_{nome}": (f"boca/{nome}.png", nome)
            for nome in ("A", "M", "E", "I", "O", "U", "F", "L", "S", "TH", "\u00c3")
        },
        "boca_repouso": ("boca/repouso.png", "boca"),
        "cabelo_atras": ("cabelo/cabelo.png", "cabelo_atras"),
        "franja": ("cabelo/franja.png", "franja"),
    }

    def __init__(self, pai=None, diretorio=None, fundo="#0f0f0f", alinhamento="centro"):
        super().__init__(pai)
        self.alinhamento = alinhamento
        raiz = (
            Path(diretorio)
            if diretorio
            else Path(__file__).resolve().parent / "personagens" / "Casey" / "corpo"
        )
        self.setStyleSheet(f"background-color: {fundo};")
        self._pixmaps = self._carregar_componentes(raiz)
        self._olhos_fechados = False
        self._visema = "repouso"
        self._pixmap_boca_origem = self._pixmaps["boca_repouso"]
        self._pixmap_boca_alvo = self._pixmap_boca_origem
        self._posicao_boca_origem = self._posicao_componente("boca")
        self._posicao_boca_alvo = self._posicao_boca_origem
        self._inicio_transicao = 0.0
        self._timer_transicao = QTimer(self)
        self._timer_transicao.setInterval(16)
        self._timer_transicao.timeout.connect(self._avancar_transicao)
        self._intensidade_suavizada = 0.0
        self._timer_piscar = QTimer(self)
        self._timer_piscar.timeout.connect(self._piscar)
        self._timer_piscar.start(random.randint(2200, 4800))
        # O ciclo visual tem relógio próprio: não depende do estado do áudio.
        self._timer_animacao = QTimer(self)
        self._timer_animacao.setInterval(self.INTERVALO_ANIMACAO_MS)
        self._timer_animacao.timeout.connect(self._avancar_animacao)
        self._inicio_fase_respiracao = time.monotonic()
        self._inspirando = True
        self._pausa_respiracao = False
        self._progresso_fase_respiracao = 0.0
        self._amplitude_respiracao = self._sortear_amplitude_respiracao()
        agora = time.monotonic()
        self._ultimo_tempo_animacao = agora
        self._fase_cabeca = 0.0
        self._amplitude_giro_cabeca = self._sortear_amplitude_giro_cabeca()
        self._angulo_mecha_atrasado = 0.0
        self._velocidade_mecha_atrasada = 0.0
        self._fase_franja = random.uniform(0.0, math.tau)
        self._vento_franja = (1.0 + math.sin(self._fase_franja)) / 2.0
        self._velocidade_franja = random.uniform(
            self.VELOCIDADE_FRANJA_MINIMA,
            self.VELOCIDADE_FRANJA_MAXIMA,
        )
        self._velocidade_alvo_franja = self._velocidade_franja
        self._proxima_variacao_velocidade_franja = agora + random.uniform(1.5, 3.0)
        self._fase_franja2 = (self._fase_franja + math.pi) % math.tau
        self._vento_franja2 = (1.0 + math.sin(self._fase_franja2)) / 2.0
        self._velocidade_franja2 = random.uniform(
            self.VELOCIDADE_FRANJA2_MINIMA,
            self.VELOCIDADE_FRANJA2_MAXIMA,
        )
        self._velocidade_alvo_franja2 = self._velocidade_franja2
        self._proxima_variacao_velocidade_franja2 = agora + random.uniform(1.5, 3.0)
        self._fase_mecha = random.uniform(0.0, math.tau)
        self._vento_mecha = (1.0 + math.sin(self._fase_mecha)) / 2.0
        self._amplitude_balanco_mecha = self._sortear_amplitude_balanco_mecha()
        self._velocidade_mecha = random.uniform(
            self.VELOCIDADE_MECHA_MINIMA,
            self.VELOCIDADE_MECHA_MAXIMA,
        )
        self._velocidade_alvo_mecha = self._velocidade_mecha
        self._proxima_variacao_velocidade_mecha = agora + random.uniform(1.5, 3.0)
        self._timer_animacao.start()

    def _sortear_intervalo_respiracao(self):
        return random.uniform(
            self.INTERVALO_RESPIRACAO_MINIMO_S,
            self.INTERVALO_RESPIRACAO_MAXIMO_S,
        )

    def _sortear_amplitude_respiracao(self):
        return random.uniform(
            self.RESPIRACAO_INFLACAO_MINIMA,
            self.RESPIRACAO_INFLACAO_MAXIMA,
        )

    def _sortear_amplitude_balanco_mecha(self):
        return random.uniform(
            self.AMPLITUDE_BALANCO_MECHA_RAD_MINIMA,
            self.AMPLITUDE_BALANCO_MECHA_RAD_MAXIMA,
        )

    def _sortear_amplitude_giro_cabeca(self):
        return random.uniform(
            self.CABECA_GIRO_MINIMO_GRAUS,
            self.CABECA_GIRO_MAXIMO_GRAUS,
        )

    def _angulo_cabeca(self):
        return math.sin(self._fase_cabeca) * self._amplitude_giro_cabeca

    def _aplicar_giro_cabeca(self, painter, pivo_x, pivo_y):
        painter.save()
        painter.translate(pivo_x, pivo_y)
        painter.rotate(self._angulo_cabeca())
        painter.translate(-pivo_x, -pivo_y)

    def _avancar_movimento_franja(
        self,
        fase,
        velocidade,
        velocidade_alvo,
        proxima_variacao,
        agora,
        delta,
        velocidade_minima,
        velocidade_maxima,
    ):
        if agora >= proxima_variacao:
            velocidade_alvo = random.uniform(
                velocidade_minima,
                velocidade_maxima,
            )
            proxima_variacao = agora + random.uniform(1.5, 3.0)
        ajuste = min(1.0, delta * 0.8)
        velocidade += (velocidade_alvo - velocidade) * ajuste
        fase = (fase + velocidade * delta) % math.tau
        abertura = (1.0 + math.sin(fase)) / 2.0
        return fase, velocidade, velocidade_alvo, proxima_variacao, abertura

    def definir_animacao_constante(self, ativa):
        """Liga ou desliga o ciclo visual independente do áudio."""
        if ativa and not self._timer_animacao.isActive():
            self._inicio_fase_respiracao = time.monotonic()
            self._inspirando = True
            self._pausa_respiracao = False
            self._progresso_fase_respiracao = 0.0
            self._amplitude_respiracao = self._sortear_amplitude_respiracao()
            self._timer_animacao.start()
        elif not ativa and self._timer_animacao.isActive():
            self._timer_animacao.stop()

    def _avancar_animacao(self):
        """Avança os movimentos em repouso e solicita uma nova pintura."""
        agora = time.monotonic()
        delta = min(0.1, max(0.0, agora - self._ultimo_tempo_animacao))
        self._ultimo_tempo_animacao = agora
        fase_cabeca_anterior = self._fase_cabeca
        self._fase_cabeca = (
            self._fase_cabeca + math.tau * delta / self.CABECA_PERIODO_GIRO_S
        ) % math.tau
        if self._fase_cabeca < fase_cabeca_anterior:
            self._amplitude_giro_cabeca = self._sortear_amplitude_giro_cabeca()
        alvo_giro_mecha = math.radians(self._angulo_cabeca())
        aceleracao_mecha = (
            self.MECHA_RETORNO_ELASTICIDADE
            * (alvo_giro_mecha - self._angulo_mecha_atrasado)
            - self.MECHA_RETORNO_AMORTECIMENTO * self._velocidade_mecha_atrasada
        )
        self._velocidade_mecha_atrasada += aceleracao_mecha * delta
        self._angulo_mecha_atrasado += self._velocidade_mecha_atrasada * delta
        (
            self._fase_franja,
            self._velocidade_franja,
            self._velocidade_alvo_franja,
            self._proxima_variacao_velocidade_franja,
            self._vento_franja,
        ) = self._avancar_movimento_franja(
            self._fase_franja,
            self._velocidade_franja,
            self._velocidade_alvo_franja,
            self._proxima_variacao_velocidade_franja,
            agora,
            delta,
            self.VELOCIDADE_FRANJA_MINIMA,
            self.VELOCIDADE_FRANJA_MAXIMA,
        )
        (
            self._fase_franja2,
            self._velocidade_franja2,
            self._velocidade_alvo_franja2,
            self._proxima_variacao_velocidade_franja2,
            self._vento_franja2,
        ) = self._avancar_movimento_franja(
            self._fase_franja2,
            self._velocidade_franja2,
            self._velocidade_alvo_franja2,
            self._proxima_variacao_velocidade_franja2,
            agora,
            delta,
            self.VELOCIDADE_FRANJA2_MINIMA,
            self.VELOCIDADE_FRANJA2_MAXIMA,
        )
        fase_anterior_mecha = self._fase_mecha
        (
            self._fase_mecha,
            self._velocidade_mecha,
            self._velocidade_alvo_mecha,
            self._proxima_variacao_velocidade_mecha,
            self._vento_mecha,
        ) = self._avancar_movimento_franja(
            self._fase_mecha,
            self._velocidade_mecha,
            self._velocidade_alvo_mecha,
            self._proxima_variacao_velocidade_mecha,
            agora,
            delta,
            self.VELOCIDADE_MECHA_MINIMA,
            self.VELOCIDADE_MECHA_MAXIMA,
        )
        if self._fase_mecha < fase_anterior_mecha:
            self._amplitude_balanco_mecha = self._sortear_amplitude_balanco_mecha()

        if self._pausa_respiracao:
            if agora - self._inicio_fase_respiracao >= self._duracao_pausa_respiracao:
                self._pausa_respiracao = False
                self._inspirando = True
                self._inicio_fase_respiracao = agora
                self._progresso_fase_respiracao = 0.0
                self._amplitude_respiracao = self._sortear_amplitude_respiracao()
        else:
            self._progresso_fase_respiracao = min(
                1.0,
                (agora - self._inicio_fase_respiracao) / self.DURACAO_FASE_RESPIRACAO_S,
            )
            if self._progresso_fase_respiracao >= 1.0:
                self._progresso_fase_respiracao = 0.0
                self._inicio_fase_respiracao = agora
                if self._inspirando:
                    self._inspirando = False
                else:
                    self._pausa_respiracao = True
                    self._duracao_pausa_respiracao = (
                        self._sortear_intervalo_respiracao()
                    )
        self.update()

    def _pontos_malha_franja(self, imagem, abertura):
        colunas = self.FRANJA_MALHA_COLUNAS
        linhas = self.FRANJA_MALHA_LINHAS
        movimentos = (
            (
                self.PIVO_ABERTURA_FRANJA,
                self.PONTOS_ABERTURA_FRANJA_LADO_ESQUERDO,
                self.AMPLITUDE_ABERTURA_FRANJA,
                abertura,
            ),
            (
                self.PIVO_ABERTURA_FRANJA2,
                self.PONTOS_ABERTURA_FRANJA2_LADO_ESQUERDO,
                self.AMPLITUDE_ABERTURA_FRANJA2,
                self._vento_franja2,
            ),
        )
        pontos = []
        for linha in range(1, linhas + 1):
            faixa = []
            for coluna in range(1, colunas + 1):
                x = imagem.width() * (coluna - 1) / (colunas - 1)
                y = imagem.height() * (linha - 1) / (linhas - 1)
                origem_x, origem_y = x, y
                coluna_lado_esquerdo = min(coluna, colunas + 1 - coluna)
                for pivo, configurados, amplitude, fator_abertura in movimentos:
                    if (coluna_lado_esquerdo, linha) not in configurados:
                        continue
                    fator_abertura = min(1.0, max(0.0, fator_abertura))
                    vetor_x = coluna - pivo[0]
                    vetor_y = linha - pivo[1]
                    comprimento = math.hypot(vetor_x, vetor_y)
                    if comprimento:
                        x += (
                            imagem.width()
                            * amplitude
                            * fator_abertura
                            * vetor_x
                            / comprimento
                        )
                        y += (
                            imagem.height()
                            * amplitude
                            * fator_abertura
                            * vetor_y
                            / comprimento
                        )
                if (
                    coluna_lado_esquerdo,
                    linha,
                ) in self.PONTOS_BALANCO_MECHA_LADO_ESQUERDO:
                    if coluna < (colunas + 1) / 2:
                        pivo_x = sum(pivo[0] for pivo in self.PIVOS_BALANCO_MECHA) / 2
                    elif coluna > (colunas + 1) / 2:
                        pivo_x = (
                            colunas
                            + 1
                            - sum(pivo[0] for pivo in self.PIVOS_BALANCO_MECHA) / 2
                        )
                    else:
                        pivo_x = (colunas + 1) / 2
                    pivo_y = sum(pivo[1] for pivo in self.PIVOS_BALANCO_MECHA) / len(
                        self.PIVOS_BALANCO_MECHA
                    )
                    angulo_cabeca = math.radians(self._angulo_cabeca())
                    balanco_proprio = (
                        self._amplitude_balanco_mecha * (2.0 * self._vento_mecha - 1.0)
                        if abs(self._angulo_cabeca())
                        < self.LIMIAR_GIRO_CABECA_MECHA_GRAUS
                        else 0.0
                    )
                    retorno_atrasado = self._angulo_mecha_atrasado - angulo_cabeca
                    angulo = balanco_proprio + retorno_atrasado
                    vetor_x = origem_x / imagem.width() * (colunas - 1) - (pivo_x - 1)
                    vetor_y = origem_y / imagem.height() * (linhas - 1) - (pivo_y - 1)
                    cos_angulo = math.cos(angulo)
                    sin_angulo = math.sin(angulo)
                    deslocamento_x = (
                        (vetor_x * cos_angulo - vetor_y * sin_angulo - vetor_x)
                        * imagem.width()
                        / (colunas - 1)
                    )
                    deslocamento_y = (
                        (vetor_x * sin_angulo + vetor_y * cos_angulo - vetor_y)
                        * imagem.height()
                        / (linhas - 1)
                    )
                    x += deslocamento_x
                    y += deslocamento_y
                faixa.append((x, y))
            pontos.append(faixa)
        return pontos

    @staticmethod
    def _transformacao_triangular(origem, destino):
        (x0, y0), (x1, y1), (x2, y2) = origem
        (u0, v0), (u1, v1), (u2, v2) = destino
        dx1, dy1 = x1 - x0, y1 - y0
        dx2, dy2 = x2 - x0, y2 - y0
        determinante = dx1 * dy2 - dx2 * dy1
        a = ((u1 - u0) * dy2 - (u2 - u0) * dy1) / determinante
        b = ((v1 - v0) * dy2 - (v2 - v0) * dy1) / determinante
        c = (dx1 * (u2 - u0) - dx2 * (u1 - u0)) / determinante
        d = (dx1 * (v2 - v0) - dx2 * (v1 - v0)) / determinante
        return QTransform(a, b, c, d, u0 - a * x0 - c * y0, v0 - b * x0 - d * y0)

    def _pontos_malha_cabelo(self, imagem, pivo_x, pivo_y):
        pontos = []
        atraso_giro = self._angulo_mecha_atrasado - math.radians(self._angulo_cabeca())
        for linha in range(self.FRANJA_MALHA_LINHAS):
            faixa = []
            linha_numero = linha + 1
            peso_atraso = max(0.0, (linha_numero - 3) / (self.FRANJA_MALHA_LINHAS - 3))
            angulo = atraso_giro * peso_atraso
            cos_angulo = math.cos(angulo)
            sin_angulo = math.sin(angulo)
            for coluna in range(self.FRANJA_MALHA_COLUNAS):
                x = imagem.width() * coluna / (self.FRANJA_MALHA_COLUNAS - 1)
                y = imagem.height() * linha / (self.FRANJA_MALHA_LINHAS - 1)
                vetor_x = x - pivo_x
                vetor_y = y - pivo_y
                faixa.append(
                    (
                        pivo_x + vetor_x * cos_angulo - vetor_y * sin_angulo,
                        pivo_y + vetor_x * sin_angulo + vetor_y * cos_angulo,
                    )
                )
            pontos.append(faixa)
        return pontos

    def _desenhar_malha_deformada(self, painter, imagem, x, y, pontos):
        painter.save()
        painter.translate(x, y)
        for linha in range(self.FRANJA_MALHA_LINHAS - 1):
            for coluna in range(self.FRANJA_MALHA_COLUNAS - 1):
                superior_esquerdo = (coluna, linha)
                superior_direito = (coluna + 1, linha)
                inferior_esquerdo = (coluna, linha + 1)
                inferior_direito = (coluna + 1, linha + 1)
                triangulos = (
                    (superior_esquerdo, superior_direito, inferior_direito),
                    (superior_esquerdo, inferior_direito, inferior_esquerdo),
                )
                for indices in triangulos:
                    origem = tuple(
                        (
                            imagem.width()
                            * indice_coluna
                            / (self.FRANJA_MALHA_COLUNAS - 1),
                            imagem.height()
                            * indice_linha
                            / (self.FRANJA_MALHA_LINHAS - 1),
                        )
                        for indice_coluna, indice_linha in indices
                    )
                    destino = tuple(
                        pontos[indice_linha][indice_coluna]
                        for indice_coluna, indice_linha in indices
                    )
                    recorte = QPainterPath()
                    recorte.moveTo(*origem[0])
                    recorte.lineTo(*origem[1])
                    recorte.lineTo(*origem[2])
                    recorte.closeSubpath()
                    painter.save()
                    painter.setTransform(
                        self._transformacao_triangular(origem, destino), True
                    )
                    painter.setClipPath(recorte)
                    painter.drawPixmap(0, 0, imagem)
                    painter.restore()
        painter.restore()

    def _desenhar_franja_animada(self, painter, imagem, x, y):
        """Deforma a franja frontal usando sua malha de abertura."""
        abertura = min(1.0, max(0.0, self._vento_franja))
        pontos = self._pontos_malha_franja(imagem, abertura)
        self._desenhar_malha_deformada(painter, imagem, x, y, pontos)

    def _desenhar_cabelo_com_decaimento(
        self, painter, imagem, x, y, pivo_global_x, pivo_global_y
    ):
        """Mantém as linhas superiores presas e atrasa gradualmente o comprimento."""
        pontos = self._pontos_malha_cabelo(
            imagem,
            pivo_global_x - x,
            pivo_global_y - y,
        )
        self._aplicar_giro_cabeca(painter, pivo_global_x, pivo_global_y)
        self._desenhar_malha_deformada(painter, imagem, x, y, pontos)
        painter.restore()

    def _movimento_continuo(self):
        if self._pausa_respiracao:
            progresso_pausa = min(
                1.0,
                max(
                    0.0,
                    (time.monotonic() - self._inicio_fase_respiracao)
                    / self._duracao_pausa_respiracao,
                ),
            )
            transicao_suave = math.sin(math.pi * progresso_pausa)
            return self.RESPIRACAO_INFLACAO_MINIMA * transicao_suave
        progresso = min(1.0, max(0.0, self._progresso_fase_respiracao))
        suavizado = progresso * progresso * (3.0 - 2.0 * progresso)
        fase = suavizado if self._inspirando else 1.0 - suavizado
        return fase * self._amplitude_respiracao

    def _carregar_componentes(self, raiz):
        return {
            nome: self._aplicar_escala(
                QPixmap(str(raiz / arquivo)), self._escala_relativa(componente)
            )
            for nome, (arquivo, componente) in self.COMPONENTES.items()
        }

    @staticmethod
    def _categoria_configuracao(nome):
        nome = str(nome).lower()
        if nome.upper() in Avatar2D.NOMES_BOCA or nome.startswith("boca"):
            return "boca"
        if nome.startswith("olho"):
            return "olhos"
        return None

    def _configuracao_componente(self, nome, configuracoes, padrao):
        if nome in configuracoes:
            return configuracoes[nome]
        categoria = self._categoria_configuracao(nome)
        if categoria and categoria in configuracoes:
            return configuracoes[categoria]
        return padrao

    def _escala_relativa(self, nome):
        return self._configuracao_componente(nome, self.ESCALAS_RELATIVAS, 1.0)

    def _posicao_componente(self, nome):
        return self._configuracao_componente(nome, self.POSICOES, (0.5, 0.5))

    @staticmethod
    def _aplicar_escala(imagem, escala):
        if escala <= 0:
            raise ValueError("ESCALA deve ser maior que zero")
        if escala == 1:
            return imagem
        largura = max(1, round(imagem.width() * escala))
        altura = max(1, round(imagem.height() * escala))
        return imagem.scaled(
            largura,
            altura,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

    def _nome_componente_boca(self, visema):
        return f"boca_{visema}" if visema != "repouso" else "boca_repouso"

    def _progresso_transicao(self):
        if not self._inicio_transicao:
            return 1.0
        linear = min(
            1.0,
            max(
                0.0,
                (time.monotonic() - self._inicio_transicao)
                * 1000
                / self.TRANSICAO_VISEMA_MS,
            ),
        )
        return linear * linear * (3.0 - 2.0 * linear)

    def _geometria_boca_atual(self):
        progresso = self._progresso_transicao()
        largura = round(
            self._pixmap_boca_origem.width() * (1.0 - progresso)
            + self._pixmap_boca_alvo.width() * progresso
        )
        altura = round(
            self._pixmap_boca_origem.height() * (1.0 - progresso)
            + self._pixmap_boca_alvo.height() * progresso
        )
        posicao = tuple(
            origem + (alvo - origem) * progresso
            for origem, alvo in zip(self._posicao_boca_origem, self._posicao_boca_alvo)
        )
        return max(1, largura), max(1, altura), posicao

    def _pixmap_boca_atual(self):
        largura, altura, _ = self._geometria_boca_atual()
        fonte = (
            self._pixmap_boca_alvo
            if self._progresso_transicao() >= 1.0
            else self._pixmap_boca_origem
        )
        return fonte.scaled(
            largura,
            altura,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

    def definir_visema(self, visema):
        visema = visema if visema in self.NOMES_BOCA else "repouso"
        if visema == self._visema:
            return

        _, _, posicao = self._geometria_boca_atual()
        self._pixmap_boca_origem = self._pixmap_boca_atual()
        self._posicao_boca_origem = posicao
        self._visema = visema
        nome_boca = self._nome_componente_boca(visema)
        self._pixmap_boca_alvo = self._pixmaps[nome_boca]
        self._posicao_boca_alvo = self._posicao_componente(
            self.COMPONENTES[nome_boca][1]
        )
        self._inicio_transicao = time.monotonic()
        if not self._timer_transicao.isActive():
            self._timer_transicao.start()
        self.update()

    def _avancar_transicao(self):
        if self._progresso_transicao() >= 1.0:
            self._timer_transicao.stop()
        self.update()

    def definir_intensidade_fala(self, intensidade):
        """Compatibilidade com chamadas antigas baseadas apenas em RMS."""
        intensidade = max(0.0, min(1.0, float(intensidade)))
        fator = (
            self.SUAVIZACAO_ATAQUE
            if intensidade > self._intensidade_suavizada
            else self.SUAVIZACAO_LIBERACAO
        )
        self._intensidade_suavizada += fator * (
            intensidade - self._intensidade_suavizada
        )
        self.definir_visema(
            "A"
            if self._intensidade_suavizada >= self.LIMIAR_ABERTURA_BOCA
            else "repouso"
        )

    def _piscar(self):
        self._olhos_fechados = True
        self.update()
        QTimer.singleShot(150, self._abrir_olhos)
        self._timer_piscar.start(random.randint(2200, 4800))

    def _abrir_olhos(self):
        self._olhos_fechados = False
        self.update()

    def paintEvent(self, evento):
        from PySide6.QtGui import QPainter

        if self.width() < 2 or self.height() < 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        respiracao = self._movimento_continuo()

        corpo = self._pixmaps["corpo"]
        cabeca = self._pixmaps["cabeca"]
        cabelo_atras = self._pixmaps["cabelo_atras"]
        escala = (
            min(self.width() / corpo.width(), self.height() / corpo.height(), 1.0)
            * 0.90
        )
        corpo_exibido = corpo.scaled(
            max(1, round(corpo.width() * escala)),
            max(1, round(corpo.height() * escala)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        cabeca_exibida = cabeca.scaled(
            max(1, round(cabeca.width() * escala)),
            max(1, round(cabeca.height() * escala)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        cabelo_atras_exibido = cabelo_atras.scaled(
            max(1, round(cabelo_atras.width() * escala)),
            max(1, round(cabelo_atras.height() * escala)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = (
            0
            if self.alinhamento == "esquerda"
            else (self.width() - corpo_exibido.width()) // 2
        )
        y = self.height() - corpo_exibido.height()
        posicao_cabeca = self._posicao_componente("cabeca")
        cabeca_x = round(
            x + corpo_exibido.width() * posicao_cabeca[0] - cabeca_exibida.width() / 2
        )
        cabeca_y = y + round(corpo_exibido.height() * posicao_cabeca[1])
        pivo_cabeca_x = cabeca_x + cabeca_exibida.width() / 2
        pivo_cabeca_y = cabeca_y + cabeca_exibida.height() * 0.93

        olhos = self._pixmaps[
            "olhos_fechados" if self._olhos_fechados else "olhos_abertos"
        ]
        olhos_exibidos = olhos.scaled(
            max(1, round(olhos.width() * escala)),
            max(1, round(olhos.height() * escala)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        posicao_cabelo_atras = self._posicao_componente("cabelo_atras")
        cabelo_atras_x = round(
            x
            + corpo_exibido.width() * posicao_cabelo_atras[0]
            - cabelo_atras_exibido.width() / 2
        )
        cabelo_atras_y = y + round(corpo_exibido.height() * posicao_cabelo_atras[1])
        self._desenhar_cabelo_com_decaimento(
            painter,
            cabelo_atras_exibido,
            cabelo_atras_x,
            cabelo_atras_y,
            pivo_cabeca_x,
            pivo_cabeca_y,
        )

        painter.save()
        escala_respiracao = 1.0 + respiracao
        painter.translate(
            x + corpo_exibido.width() / 2,
            y + corpo_exibido.height(),
        )
        painter.scale(escala_respiracao, escala_respiracao)
        painter.translate(
            -corpo_exibido.width() / 2,
            -corpo_exibido.height(),
        )
        painter.drawPixmap(0, 0, corpo_exibido)
        painter.restore()

        self._aplicar_giro_cabeca(painter, pivo_cabeca_x, pivo_cabeca_y)
        painter.drawPixmap(cabeca_x, cabeca_y, cabeca_exibida)

        componente_olhos = self.COMPONENTES[
            "olhos_fechados" if self._olhos_fechados else "olhos_abertos"
        ][1]
        posicao_olhos = self._posicao_componente(componente_olhos)
        centro_x_olhos = x + corpo_exibido.width() * posicao_olhos[0]
        painter.drawPixmap(
            round(centro_x_olhos - olhos_exibidos.width() / 2),
            y + round(corpo_exibido.height() * posicao_olhos[1]),
            olhos_exibidos,
        )
        largura_boca, altura_boca, posicao_boca = self._geometria_boca_atual()
        boca_atual = self._pixmap_boca_atual()
        largura_exibida = max(1, round(largura_boca * escala))
        altura_exibida = max(1, round(altura_boca * escala))
        painter.drawPixmap(
            QRect(
                round(
                    x + corpo_exibido.width() * posicao_boca[0] - largura_exibida / 2
                ),
                y + round(corpo_exibido.height() * posicao_boca[1]),
                largura_exibida,
                altura_exibida,
            ),
            boca_atual,
        )

        franja = self._pixmaps["franja"]
        franja_exibida = franja.scaled(
            max(1, round(franja.width() * escala)),
            max(1, round(franja.height() * escala)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        posicao_franja = self._posicao_componente("franja")
        franja_x = round(
            x + corpo_exibido.width() * posicao_franja[0] - franja_exibida.width() / 2
        )
        franja_y = y + round(corpo_exibido.height() * posicao_franja[1])
        self._desenhar_franja_animada(painter, franja_exibida, franja_x, franja_y)
        painter.restore()
