from pathlib import Path
import random

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget


class Avatar2D(QWidget):
    LIMIAR_ABERTURA_BOCA = 0.20
    LIMIAR_FECHAMENTO_BOCA = 0.10
    SUAVIZACAO_ATAQUE = 0.65
    SUAVIZACAO_LIBERACAO = 0.40
    # Ajuste o tamanho de cada componente aqui. O valor multiplica o tamanho do PNG.
    ESCALAS_RELATIVAS = {
        "olhos": 0.54,
        "boca": 0.75,
        "M": 0.75,
        "I": 0.75,
        "A": 0.75,
        "Ã": 0.75,
        "L": 0.75,
        "TH": 0.75,
        "O": 0.75,
        "E": 0.75,
        "S": 0.75,
        "F": 0.75,
        "U": 0.75,
        "cabelo": 3.1256,
    }
    # Posição proporcional ao corpo: (x, y), com 0.0 no início e 1.0 no fim.
    POSICOES = {
        "olhos": (0.50, 0.266),
        "boca": (0.498, 0.4),
        "M": (0.498, 0.4),
        "I": (0.498, 0.4),
        "A": (0.498, 0.39),
        "Ã": (0.498, 0.39),
        "L": (0.498, 0.39),
        "TH": (0.498, 0.39),
        "O": (0.498, 0.39),
        "E": (0.498, 0.395),
        "S": (0.498, 0.395),
        "F": (0.498, 0.395),
        "U": (0.498, 0.395),
    }
    COMPONENTES = {
        "corpo": ("upper.png", "corpo"),
        "olhos_abertos": ("ollhos abertos.png", "olhos_abertos"),
        "olhos_fechados": ("ollhos fechado.png", "olhos_fechados"),
        "boca_aberta": ("boca/A.png", "A"),
        "boca_repouso": ("boca/boca repouso.png", "boca_repouso"),
        "cabelo": ("cabelo.png", "cabelo"),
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
        self._boca_aberta = False
        self._intensidade_suavizada = 0.0
        self._timer_piscar = QTimer(self)
        self._timer_piscar.timeout.connect(self._piscar)
        self._timer_piscar.start(random.randint(2200, 4800))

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
        if nome.startswith("boca"):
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

    def definir_intensidade_fala(self, intensidade):
        # O envelope RMS sincronizado com o áudio determina o estado da boca.
        intensidade = max(0.0, min(1.0, float(intensidade)))
        fator = (
            self.SUAVIZACAO_ATAQUE
            if intensidade > self._intensidade_suavizada
            else self.SUAVIZACAO_LIBERACAO
        )
        self._intensidade_suavizada += fator * (
            intensidade - self._intensidade_suavizada
        )
        if self._boca_aberta:
            boca_aberta = self._intensidade_suavizada > self.LIMIAR_FECHAMENTO_BOCA
        else:
            boca_aberta = self._intensidade_suavizada >= self.LIMIAR_ABERTURA_BOCA
        if boca_aberta != self._boca_aberta:
            self._boca_aberta = boca_aberta
            self.update()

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

        corpo = self._pixmaps["corpo"]
        escala = min(self.width() / corpo.width(), self.height() / corpo.height(), 1.0)
        corpo_exibido = corpo.scaled(
            max(1, round(corpo.width() * escala)),
            max(1, round(corpo.height() * escala)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        if self.alinhamento == "esquerda":
            x = 0
        else:
            x = (self.width() - corpo_exibido.width()) // 2
        y = self.height() - corpo_exibido.height()
        painter.drawPixmap(x, y, corpo_exibido)

        olhos = self._pixmaps[
            "olhos_fechados" if self._olhos_fechados else "olhos_abertos"
        ]
        boca = self._pixmaps["boca_aberta" if self._boca_aberta else "boca_repouso"]
        cabelo = self._pixmaps["cabelo"]
        olhos_exibidos = olhos.scaled(
            max(1, round(olhos.width() * escala)),
            max(1, round(olhos.height() * escala)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        boca_exibida = boca.scaled(
            max(1, round(boca.width() * escala)),
            max(1, round(boca.height() * escala)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        cabelo_exibido = cabelo.scaled(
            max(1, round(cabelo.width() * escala)),
            max(1, round(cabelo.height() * escala)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        nome_boca = "boca_aberta" if self._boca_aberta else "boca_repouso"
        componente_boca = self.COMPONENTES[nome_boca][1]
        componente_olhos = self.COMPONENTES[
            "olhos_fechados" if self._olhos_fechados else "olhos_abertos"
        ][1]
        posicao_boca = self._posicao_componente(componente_boca)
        posicao_olhos = self._posicao_componente(componente_olhos)
        centro_x_olhos = x + corpo_exibido.width() * posicao_olhos[0]
        painter.drawPixmap(
            round(centro_x_olhos - olhos_exibidos.width() / 2),
            y + round(corpo_exibido.height() * posicao_olhos[1]),
            olhos_exibidos,
        )
        painter.drawPixmap(
            round(
                x + corpo_exibido.width() * posicao_boca[0] - boca_exibida.width() / 2
            ),
            y + round(corpo_exibido.height() * posicao_boca[1]),
            boca_exibida,
        )
        painter.drawPixmap(x, y, cabelo_exibido)
