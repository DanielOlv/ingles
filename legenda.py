from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QWidget


class Legenda(QWidget):
    MARGEM = 500
    FONTE_MINIMA = 1
    FONTE_MAXIMA = 24
    FATOR_FONTE_JANELA = 0.022
    ATRASO_EXIBICAO_SEGUNDOS = 0

    def __init__(self, pai=None, fundo="#0f0f0f"):
        super().__init__(pai)
        self.setStyleSheet("background-color: transparent;")
        self.legendas = []
        self.tempo = 0.0
        self._cache = {}

    def atualizar(self, tempo, legendas):
        self.tempo = max(0.0, tempo - self.ATRASO_EXIBICAO_SEGUNDOS)
        self.legendas = legendas
        self.update()

    def paintEvent(self, evento):
        if not self.legendas:
            return
        atual = next(
            (
                indice
                for indice, legenda in enumerate(self.legendas)
                if legenda["tempo"] <= self.tempo < legenda["fim"]
            ),
            None,
        )
        if atual is None:
            atual = next(
                (
                    indice
                    for indice, legenda in enumerate(self.legendas)
                    if legenda["tempo"] > self.tempo
                ),
                None,
            )
            if atual == 0:
                atual = None
            progresso = 0.0
        else:
            item = self.legendas[atual]
            progresso = (self.tempo - item["tempo"]) / max(
                0.001, item["fim"] - item["tempo"]
            )
        if atual is None:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        largura_texto = max(1, self.width() - self.MARGEM)
        tamanho_fonte = max(
            self.FONTE_MINIMA,
            min(
                self.FONTE_MAXIMA,
                round(self.window().height() * self.FATOR_FONTE_JANELA),
            ),
        )
        fonte = QFont("Arial", tamanho_fonte, QFont.Weight.Bold)
        painter.setFont(fonte)
        alturas = []
        altura_caixa = tamanho_fonte * 4
        for legenda in self.legendas:
            chave = (legenda["texto"], largura_texto, tamanho_fonte)
            if chave not in self._cache:
                rect = painter.boundingRect(
                    QRectF(0, 0, largura_texto, 1000),
                    Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                    legenda["texto"],
                )
                self._cache[chave] = max(altura_caixa, rect.height())
            alturas.append(self._cache[chave])

        centro_y = self.height() / 2
        ponto_inicial_y = self.height() - tamanho_fonte / 2
        posicoes = {atual: ponto_inicial_y}
        for indice in range(atual - 1, -1, -1):
            posicoes[indice] = (
                posicoes[indice + 1] - (alturas[indice] + alturas[indice + 1]) / 2
            )
        for indice in range(atual + 1, len(alturas)):
            posicoes[indice] = (
                posicoes[indice - 1] + (alturas[indice - 1] + alturas[indice]) / 2
            )
        deslocamento = (
            (alturas[atual] + alturas[atual + 1]) / 2
            if atual < len(alturas) - 1
            else (
                (alturas[atual - 1] + alturas[atual]) / 2
                if atual > 0
                else alturas[atual]
            )
        )
        for indice, legenda in enumerate(self.legendas):
            y = posicoes[indice] - progresso * deslocamento
            distancia = (y - centro_y) / max(34, alturas[indice])
            if abs(distancia) > 2.1:
                continue
            intensidade = max(55, 255 - round(abs(distancia) * 105))
            retangulo = QRectF(
                self.MARGEM / 2,
                y - alturas[indice] / 2,
                largura_texto,
                alturas[indice],
            )
            painter.setPen(QColor(0, 0, 0))
            for deslocamento_x, deslocamento_y in (
                (-1, -1),
                (-1, 1),
                (1, -1),
                (1, 1),
            ):
                painter.drawText(
                    retangulo.translated(deslocamento_x, deslocamento_y),
                    Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                    legenda["texto"],
                )
            painter.setPen(QColor(intensidade, intensidade, intensidade))
            painter.drawText(
                retangulo,
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                legenda["texto"],
            )
