from pathlib import Path
import random
import time

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QWidget


class Avatar2D(QWidget):
    TRANSICAO_VISEMA_MS = 40
    LIMIAR_ABERTURA_BOCA = 0.20
    LIMIAR_FECHAMENTO_BOCA = 0.10
    SUAVIZACAO_ATAQUE = 0.65
    SUAVIZACAO_LIBERACAO = 0.40
    NOMES_BOCA = frozenset(("M", "I", "A", "Ã", "L", "TH", "O", "E", "S", "F", "U"))
    # Ajuste o tamanho de cada componente aqui. O valor multiplica o tamanho do PNG.
    ESCALAS_RELATIVAS = {
        "olhos": 0.54,
        "boca": 0.75,
        **{
            nome: 0.75
            for nome in ("A", "M", "E", "I", "O", "U", "F", "L", "S", "TH", "Ã")
        },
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
        "E": (0.498, 0.393),
        "S": (0.498, 0.397),
        "F": (0.498, 0.395),
        "U": (0.498, 0.395),
    }
    COMPONENTES = {
        "corpo": ("upper.png", "corpo"),
        "olhos_abertos": ("ollhos abertos.png", "olhos_abertos"),
        "olhos_fechados": ("ollhos fechado.png", "olhos_fechados"),
        **{
            f"boca_{nome}": (f"boca/{nome}.png", nome)
            for nome in ("A", "M", "E", "I", "O", "U", "F", "L", "S", "TH", "\u00c3")
        },
        "boca_repouso": ("boca/repouso.png", "boca"),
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
        cabelo = self._pixmaps["cabelo"]
        olhos_exibidos = olhos.scaled(
            max(1, round(olhos.width() * escala)),
            max(1, round(olhos.height() * escala)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        cabelo_exibido = cabelo.scaled(
            max(1, round(cabelo.width() * escala)),
            max(1, round(cabelo.height() * escala)),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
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
        painter.drawPixmap(x, y, cabelo_exibido)
