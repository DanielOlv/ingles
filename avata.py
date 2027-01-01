from pathlib import Path
import random

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget


class Avatar2D(QWidget):
    ESCALAS_RELATIVAS = {
        "olhos": 0.54,
        "boca_aberta": 2.1,
        "boca_fechada": 2.9,
        "cabelo": 3.1256,
    }
    POSICOES = {
        "olhos": (0.50, 0.266),
        "boca_aberta": (0.497, 0.39),
        "boca_fechada": (0.497, 0.4),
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
        self._pixmaps = {
            nome: self._aplicar_escala(
                QPixmap(str(raiz / arquivo)), self._escala_relativa(nome)
            )
            for nome, arquivo in {
                "corpo": "upper.png",
                "olhos_abertos": "ollhos abertos.png",
                "olhos_fechados": "ollhos fechado.png",
                "boca_aberta": "boca aberta.png",
                "boca_fechada": "boca fechada.png",
                "cabelo": "cabelo.png",
            }.items()
        }
        self._olhos_fechados = False
        self._falando = False
        self._boca_aberta = False
        self._timer_boca = QTimer(self)
        self._timer_boca.setSingleShot(True)
        self._timer_boca.timeout.connect(self._animar_boca)
        self._timer_piscar = QTimer(self)
        self._timer_piscar.timeout.connect(self._piscar)
        self._timer_piscar.start(random.randint(2200, 4800))

    def _escala_relativa(self, nome):
        for prefixo, escala in self.ESCALAS_RELATIVAS.items():
            if nome == prefixo or nome.startswith(f"{prefixo}_"):
                return escala
        return 1.0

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

    def definir_falando(self, falando):
        falando = bool(falando)
        if falando != self._falando:
            self._falando = falando
            if falando:
                # Começa fechada e varia os tempos de abertura para evitar um
                # padrão mecânico durante falas longas.
                self._boca_aberta = False
                self._timer_boca.start(random.randint(45, 110))
            else:
                self._timer_boca.stop()
                self._boca_aberta = False
            self.update()

    def _animar_boca(self):
        if not self._falando:
            return
        self._boca_aberta = not self._boca_aberta
        self.update()
        if self._boca_aberta:
            intervalo = random.randint(75, 190)
        else:
            # Pequenas pausas variáveis simulam a articulação entre sílabas.
            intervalo = random.randint(90, 250)
            if random.random() < 0.16:
                intervalo += random.randint(100, 220)
        self._timer_boca.start(intervalo)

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
        boca = self._pixmaps["boca_aberta" if self._boca_aberta else "boca_fechada"]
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
        nome_boca = "boca_aberta" if self._boca_aberta else "boca_fechada"
        centro_x_olhos = x + corpo_exibido.width() * self.POSICOES["olhos"][0]
        painter.drawPixmap(
            round(centro_x_olhos - olhos_exibidos.width() / 2),
            y + round(corpo_exibido.height() * self.POSICOES["olhos"][1]),
            olhos_exibidos,
        )
        painter.drawPixmap(
            round(
                x
                + corpo_exibido.width() * self.POSICOES[nome_boca][0]
                - boca_exibida.width() / 2
            ),
            y + round(corpo_exibido.height() * self.POSICOES[nome_boca][1]),
            boca_exibida,
        )
        painter.drawPixmap(x, y, cabelo_exibido)
