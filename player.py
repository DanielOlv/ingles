import os
import threading

from PySide6.QtCore import Qt, QTimer, Signal, QUrl, QEvent
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from cena import Cena
from legenda import Legenda
from visemas import sequencia_visemas, visema_no_tempo


class Trilha(QWidget):
    PULO_SEGUNDOS = 3

    def __init__(self, pai):
        super().__init__(pai)
        self.setFixedHeight(60)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.duracao = 0.0
        self.posicao = 0.0
        self.marcadores = []
        self.cores = {}
        self.tooltip = None
        self.arrastando = False
        self.mouse_x = None
        self.arrastou = False

    def atualizar(self, posicao, duracao, marcadores, cores):
        self.posicao = posicao
        self.duracao = duracao
        self.marcadores = marcadores
        self.cores = cores
        self.update()

    def tempo_na_posicao(self, x):
        largura = max(1, self.width() - 16)
        return max(0, min(self.duracao, (x - 8) / largura * self.duracao))

    def tempo_para_clique(self, x):
        tempo = self.tempo_na_posicao(x)
        if not self.marcadores:
            return tempo
        marcador = min(self.marcadores, key=lambda item: abs(item["tempo"] - tempo))
        return (
            max(0, marcador["tempo"] - 1)
            if abs(marcador["tempo"] - tempo) <= 3
            else tempo
        )

    def mousePressEvent(self, evento):
        if evento.button() == Qt.MouseButton.LeftButton:
            self.arrastando = True
            self.arrastou = False

    def mouseMoveEvent(self, evento):
        self.mouse_x = evento.position().x()
        self.tooltip = self._marcador_no_x(self.mouse_x)
        if self.arrastando and evento.buttons() & Qt.MouseButton.LeftButton:
            self.arrastou = True
            self.window().ir_para(self.tempo_na_posicao(self.mouse_x))
        self.update()

    def leaveEvent(self, evento):
        self.mouse_x = None
        self.tooltip = None
        self.update()

    def mouseReleaseEvent(self, evento):
        self.arrastando = False
        if evento.button() == Qt.MouseButton.LeftButton and not self.arrastou:
            self.window().ir_para(self.tempo_na_posicao(evento.position().x()))
        self.arrastou = False

    def _marcador_no_x(self, x):
        if not self.marcadores:
            return None
        largura = max(1, self.width() - 16)
        marcador = min(
            self.marcadores,
            key=lambda item: abs(
                8 + largura * item["tempo"] / max(self.duracao, 1) - x
            ),
        )
        pos_x = 8 + largura * marcador["tempo"] / max(self.duracao, 1)
        return marcador if abs(pos_x - x) <= 9 else None

    def paintEvent(self, evento):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        largura = self.width()
        if largura <= 1:
            return
        inicio, fim = 8, largura - 8
        y = 48
        progresso = inicio + (fim - inicio) * self.posicao / max(self.duracao, 1)
        painter.setPen(
            QPen(QColor("#4a4a4a"), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        painter.drawLine(inicio, y, fim, y)
        painter.setPen(
            QPen(QColor("#ff0033"), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        painter.drawLine(inicio, y, round(progresso), y)
        for marcador in self.marcadores:
            x = inicio + (fim - inicio) * marcador["tempo"] / max(self.duracao, 1)
            painter.setPen(
                QPen(QColor(self.cores.get(marcador["personagem"], "#ffffff")), 3)
            )
            painter.drawLine(round(x), 40, round(x), 56)
        painter.setBrush(QColor("#ff0033"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(round(progresso - 6), y - 6, 12, 12)
        if self.tooltip:
            texto = f'{self.tooltip["personagem"]} · {Player.formatar_tempo(self.tooltip["tempo"])}'
            painter.setPen(QColor("#ffffff"))
            painter.setFont(QFont("Arial", 10, QFont.Weight.Bold))
            largura_texto = painter.fontMetrics().horizontalAdvance(texto) + 18
            x = max(55, min(largura - 55, self.mouse_x or 55))
            painter.fillRect(
                round(x - largura_texto / 2), 2, largura_texto, 25, QColor("#303030")
            )
            painter.drawText(
                round(x - largura_texto / 2),
                2,
                largura_texto,
                25,
                Qt.AlignmentFlag.AlignCenter,
                texto,
            )


class ControleVolume(QWidget):
    def __init__(self, botao, slider, pai=None):
        super().__init__(pai)
        self.botao = botao
        self.slider = slider
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.slider)
        layout.addWidget(self.botao)
        self.slider.hide()
        self.botao.installEventFilter(self)
        self.slider.installEventFilter(self)

    def _mostrar_slider(self):
        self.slider.show()

    def _ocultar_slider(self):
        if not self.botao.hasFocus() and not self.slider.hasFocus():
            self.slider.hide()

    def enterEvent(self, evento):
        self._mostrar_slider()
        super().enterEvent(evento)

    def leaveEvent(self, evento):
        self._ocultar_slider()
        super().leaveEvent(evento)

    def focusInEvent(self, evento):
        self._mostrar_slider()
        super().focusInEvent(evento)

    def focusOutEvent(self, evento):
        QTimer.singleShot(0, self._ocultar_slider)
        super().focusOutEvent(evento)

    def eventFilter(self, observado, evento):
        if observado in (self.botao, self.slider):
            if evento.type() == QEvent.Type.FocusIn:
                self._mostrar_slider()
            elif evento.type() == QEvent.Type.FocusOut:
                QTimer.singleShot(0, self._ocultar_slider)
        return super().eventFilter(observado, evento)


class Player(QWidget):
    PULO_SEGUNDOS = 3
    LIMIAR_INTENSIDADE_VISEMA = 0.12
    CORES_PERSONAGENS = [
        "#ff5252",
        "#1dd326",
        "#b700ff",
        "#ffa600",
        "#006eff",
        "#ff8800",
    ]
    LEGENDA_FATOR_VERTICAL = 1
    LEGENDA_FATOR_ALTURA = 0.09
    LEGENDA_ALTURA_MINIMA = 10
    LEGENDA_ALTURA_MAXIMA = 72

    geracao_atualizada = Signal(float, str)
    falha_geracao_sinal = Signal(str)
    audio_carregado = Signal(str, list, list, int)

    def __init__(self, caminho_audio=None, marcadores=None, gerador=None):
        super().__init__()
        self.caminho_audio = caminho_audio
        self.duracao = 0.0
        self.marcadores = sorted(marcadores or [], key=lambda item: item["tempo"])
        self.legendas = []
        self.audio_pronto = False
        self.posicao = 0.0
        self.reproduzindo = False
        self.pausado = False
        self.volume = 1.0
        self.mutado = False
        self.cores = {}
        for marcador in self.marcadores:
            nome = marcador["personagem"]
            if nome not in self.cores:
                self.cores[nome] = self.CORES_PERSONAGENS[
                    len(self.cores) % len(self.CORES_PERSONAGENS)
                ]

        self.geracao_atualizada.connect(self._atualizar_geracao_ui)
        self.falha_geracao_sinal.connect(self._falha_geracao_ui)
        self.audio_carregado.connect(self._carregar_audio_ui)

        self.setWindowTitle("Player")
        self.resize(960, 600)
        self.setMinimumSize(680, 470)
        self._estado_maximizado_antes_tela_cheia = False
        self.setStyleSheet("background-color: #0f0f0f; color: #f1f1f1;")
        caminho_icone = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "player.ico"
        )
        if os.path.isfile(caminho_icone):
            self.setWindowIcon(QIcon(caminho_icone))

        self.audio_saida = QAudioOutput()
        self.reprodutor = QMediaPlayer()
        self.reprodutor.setAudioOutput(self.audio_saida)
        self.reprodutor.positionChanged.connect(self._posicao_mudou)
        self.reprodutor.playbackStateChanged.connect(self._estado_mudou)
        self.reprodutor.mediaStatusChanged.connect(self._estado_midia_mudou)

        self._criar_interface()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._atualizar_progresso)
        self._timer.start(40)

        if caminho_audio:
            self._carregar_audio_inicial(caminho_audio)
        if gerador:
            QTimer.singleShot(
                100,
                lambda: threading.Thread(
                    target=gerador, args=(self,), daemon=True
                ).start(),
            )

    def _criar_interface(self):
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        self.cena = Cena(self)
        raiz.addWidget(self.cena, 1)

        self.painel_geracao = QWidget(self)
        layout_geracao = QVBoxLayout(self.painel_geracao)
        layout_geracao.setContentsMargins(24, 18, 24, 18)
        layout_geracao.setSpacing(12)
        self.status_geracao = QLabel("Aguardando geração...")
        self.status_geracao.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_geracao.setStyleSheet("color: #eeeeee;")
        self.barra_geracao = QProgressBar()
        self.barra_geracao.setRange(0, 100)
        self.barra_geracao.setTextVisible(False)
        self.barra_geracao.setStyleSheet(
            "QProgressBar {background:#303030;border:none;height:8px;} QProgressBar::chunk {background:#ff0033;}"
        )
        layout_geracao.addWidget(self.status_geracao)
        layout_geracao.addWidget(self.barra_geracao)
        self.painel_geracao.setFixedWidth(460)
        self.painel_geracao.setStyleSheet(
            "QWidget {background-color: rgba(15, 15, 15, 235);"
            "border: 1px solid #3a3a3a; border-radius: 10px;}"
        )
        self.painel_geracao.raise_()

        rodape = QWidget(self)
        self.rodape = rodape
        rodape.setStyleSheet("background-color: rgba(15, 15, 15, 220);")
        layout_rodape = QVBoxLayout(rodape)
        layout_rodape.setContentsMargins(20, 0, 20, 10)
        self.painel_legenda = Legenda(rodape)
        self.painel_legenda.setParent(self)
        self.painel_legenda.raise_()

        linha_tempo = QHBoxLayout()
        self.tempo_atual = QLabel("00:00")
        self.tempo_total = QLabel("00:00")
        self.tempo_atual.setStyleSheet("color:#aaaaaa")
        self.tempo_total.setStyleSheet("color:#aaaaaa")
        self.trilha = Trilha(rodape)
        linha_tempo.addWidget(self.tempo_atual)
        linha_tempo.addWidget(self.trilha, 1)
        linha_tempo.addWidget(self.tempo_total)
        layout_rodape.addLayout(linha_tempo)

        controles = QGridLayout()
        controles.setContentsMargins(0, 0, 0, 0)
        controles.setColumnStretch(0, 1)
        controles.setColumnStretch(1, 0)
        controles.setColumnStretch(2, 1)

        controles_centro = QHBoxLayout()
        controles_centro.setSpacing(10)
        self.botao_voltar = self._botao("−3", lambda: self.buscar(-3))
        self.botao = self._botao("▶", self.reproduzir, principal=True)
        self.botao_avancar = self._botao("+3", lambda: self.buscar(3))
        controles_centro.addWidget(self.botao_voltar)
        controles_centro.addWidget(self.botao)
        controles_centro.addWidget(self.botao_avancar)
        controles.addLayout(controles_centro, 0, 1)

        self.botao_tela_cheia = self._botao("⛶", self.alternar_tela_cheia)
        controles.addWidget(self.botao_tela_cheia, 0, 0, Qt.AlignmentFlag.AlignLeft)

        self.slider_volume = QSlider(Qt.Orientation.Horizontal)
        self.slider_volume.setRange(0, 100)
        self.slider_volume.setValue(100)
        self.slider_volume.setFixedWidth(96)
        self.slider_volume.setFixedHeight(24)
        self.slider_volume.setStyleSheet(
            "QSlider::groove:horizontal {height:4px;background:#4a4a4a;border-radius:2px;} "
            "QSlider::handle:horizontal {width:12px;height:12px;margin:-4px 0;"
            "background:#ffffff;border-radius:6px;} "
            "QSlider::sub-page:horizontal {background:#ff0033;border-radius:2px;}"
        )
        self.slider_volume.valueChanged.connect(self.alterar_volume)
        self.botao_volume = self._botao("🔊", self.alternar_mudo)
        self.botao_volume.setStyleSheet(
            "QPushButton {border:none;background:transparent;color:white;"
            "font-weight:bold;font-size:17px;} "
            "QPushButton:hover {background:transparent;color:#dddddd;}"
        )
        self.controle_volume = ControleVolume(
            self.botao_volume, self.slider_volume, rodape
        )
        controles.addWidget(self.controle_volume, 0, 2, Qt.AlignmentFlag.AlignRight)
        layout_rodape.addLayout(controles)
        rodape.hide()
        rodape.raise_()
        self.setMouseTracking(True)
        QApplication.instance().installEventFilter(self)
        QTimer.singleShot(0, self._posicionar_legenda)

    def focusInEvent(self, evento):
        super().focusInEvent(evento)

    def _mostrar_controles(self):
        if hasattr(self, "rodape"):
            rodape = self.rodape
            self._posicionar_rodape()
            rodape.show()
            rodape.raise_()

    def _ocultar_controles(self):
        if hasattr(self, "rodape"):
            self.rodape.hide()

    def enterEvent(self, evento):
        super().enterEvent(evento)

    def leaveEvent(self, evento):
        self._ocultar_controles()
        super().leaveEvent(evento)

    def eventFilter(self, observado, evento):
        if (
            evento.type() == QEvent.Type.KeyPress
            and (observado is self or self.isAncestorOf(observado))
            and self._processar_tecla(evento)
        ):
            return True

        if evento.type() == QEvent.Type.MouseMove:
            posicao = evento.globalPosition().toPoint()
            posicao_local = self.mapFromGlobal(posicao)
            altura_controles = max(120, self.rodape.sizeHint().height())
            na_faixa_inferior = (
                self.rect().contains(posicao_local)
                and posicao_local.y() >= self.height() - altura_controles
            )
            if na_faixa_inferior:
                self._mostrar_controles()
            else:
                self._ocultar_controles()

        if (
            evento.type() == QEvent.Type.MouseButtonPress
            and hasattr(self, "rodape")
            and self.rodape.isVisible()
        ):
            posicao = evento.globalPosition().toPoint()
            if not self.rodape.geometry().contains(self.mapFromGlobal(posicao)):
                self._ocultar_controles()
        return super().eventFilter(observado, evento)

    def _posicionar_legenda(self):
        margem = 20
        altura = max(
            self.LEGENDA_ALTURA_MINIMA,
            min(
                self.LEGENDA_ALTURA_MAXIMA,
                round(self.height() * self.LEGENDA_FATOR_ALTURA),
            ),
        )
        self.painel_legenda.setFixedHeight(altura)
        centro_y = round(self.height() * self.LEGENDA_FATOR_VERTICAL)
        y = centro_y - altura // 2
        self.painel_legenda.setGeometry(
            margem,
            max(0, min(y, self.height() - altura)),
            max(1, self.cena.width() - margem * 2),
            altura,
        )

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        if hasattr(self, "painel_geracao"):
            largura = min(460, max(280, self.width() - 40))
            altura = self.painel_geracao.sizeHint().height()
            self.painel_geracao.setFixedWidth(largura)
            self.painel_geracao.setGeometry(
                (self.width() - largura) // 2,
                (self.height() - altura) // 2,
                largura,
                altura,
            )
            self.painel_geracao.raise_()
        if hasattr(self, "painel_legenda"):
            self._posicionar_legenda()
        if hasattr(self, "rodape"):
            self._posicionar_rodape()

    def _posicionar_rodape(self):
        altura = self.rodape.sizeHint().height()
        self.rodape.setGeometry(0, self.height() - altura, self.width(), altura)

    def _botao(self, texto, comando, principal=False):
        botao = QPushButton(texto)
        botao.setFixedSize(56 if principal else 46, 56 if principal else 46)
        botao.setStyleSheet(
            "QPushButton {border:none;border-radius:%dpx;background:%s;color:white;font-weight:bold;font-size:%dpx;} "
            "QPushButton:hover {background:%s;}"
            % (
                28 if principal else 23,
                "#ff0033" if principal else "#272727",
                20 if principal else 17,
                "#cc0029" if principal else "#3a3a3a",
            )
        )
        botao.clicked.connect(comando)
        return botao

    def _processar_tecla(self, evento):
        if evento.key() == Qt.Key.Key_Space:
            self.reproduzir()
            return True
        elif evento.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.alternar_tela_cheia()
            return True
        elif evento.key() == Qt.Key.Key_F11:
            self.alternar_tela_cheia()
            return True
        elif evento.key() == Qt.Key.Key_Left:
            self.buscar(
                -15 if evento.modifiers() & Qt.KeyboardModifier.ShiftModifier else -3
            )
            return True
        elif evento.key() == Qt.Key.Key_Right:
            self.buscar(
                15 if evento.modifiers() & Qt.KeyboardModifier.ShiftModifier else 3
            )
            return True
        return False

    def keyPressEvent(self, evento):
        if not self._processar_tecla(evento):
            super().keyPressEvent(evento)

    def alternar_tela_cheia(self):
        if self.isFullScreen():
            if self._estado_maximizado_antes_tela_cheia:
                self.showMaximized()
            else:
                self.showNormal()
            self.botao_tela_cheia.setText("⛶")
        else:
            self._estado_maximizado_antes_tela_cheia = self.isMaximized()
            self.showFullScreen()
            self.botao_tela_cheia.setText("▣")

    def closeEvent(self, evento):
        self.reprodutor.stop()
        super().closeEvent(evento)

    @staticmethod
    def formatar_tempo(segundos):
        segundos = max(0, int(segundos))
        return f"{segundos // 60:02d}:{segundos % 60:02d}"

    def atualizar_geracao(self, percentual, mensagem):
        self.geracao_atualizada.emit(float(percentual), mensagem)

    def _atualizar_geracao_ui(self, percentual, mensagem):
        self.status_geracao.setText(mensagem)
        self.barra_geracao.setValue(max(0, min(100, round(percentual))))

    def falha_geracao(self, mensagem):
        self.falha_geracao_sinal.emit(mensagem)

    def _falha_geracao_ui(self, mensagem):
        self.status_geracao.setText(mensagem)
        self.status_geracao.setStyleSheet("color:#ff6b6b")

    def carregar_audio(
        self, caminho_audio, marcadores=None, legendas=None, duracao_ms=None
    ):
        self.audio_carregado.emit(
            caminho_audio, marcadores or [], legendas or [], duracao_ms or 0
        )

    def _carregar_audio_inicial(self, caminho_audio):
        self.audio_carregado.emit(caminho_audio, self.marcadores, self.legendas, 0)

    def _carregar_audio_ui(self, caminho_audio, marcadores, legendas, duracao_ms):
        self.caminho_audio = caminho_audio
        self.marcadores = sorted(marcadores, key=lambda item: item["tempo"])
        self.legendas = sorted(legendas, key=lambda item: item["tempo"])
        self.duracao = duracao_ms / 1000 if duracao_ms else 0
        self.cores.clear()
        for marcador in self.marcadores:
            nome = marcador["personagem"]
            if nome not in self.cores:
                self.cores[nome] = self.CORES_PERSONAGENS[
                    len(self.cores) % len(self.CORES_PERSONAGENS)
                ]
        self.reprodutor.setSource(QUrl.fromLocalFile(os.path.abspath(caminho_audio)))
        self.audio_pronto = True
        self.posicao = 0.0
        self.painel_geracao.hide()
        self.tempo_total.setText(self.formatar_tempo(self.duracao))
        self.atualizar_exibicao()

    def posicao_atual(self):
        if self.reproduzindo and not self.pausado:
            return min(self.duracao, self.reprodutor.position() / 1000)
        return self.posicao

    def reproduzir(self):
        if not self.audio_pronto:
            return
        if self.reprodutor.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.posicao = self.posicao_atual()
            self.reprodutor.pause()
            self.pausado = True
            self.atualizar_exibicao()
            self.botao.setText("▶")
        else:
            if self.posicao >= self.duracao:
                self.posicao = 0.0
            self.reprodutor.setPosition(round(self.posicao * 1000))
            self.reprodutor.play()
            self.reproduzindo = True
            self.pausado = False
            self.botao.setText("▮▮")

    def buscar(self, delta):
        if self.audio_pronto:
            self.ir_para(self.posicao_atual() + delta)

    def ir_para(self, destino):
        estava_reproduzindo = self.reproduzindo and not self.pausado
        self.posicao = max(0.0, min(self.duracao, float(destino)))
        self.reprodutor.setPosition(round(self.posicao * 1000))
        if estava_reproduzindo:
            self.reprodutor.play()
        elif self.pausado:
            self.pausado = False
            self.reproduzindo = False
            self.botao.setText("▶")
        self.atualizar_exibicao()
        if self.posicao >= self.duracao:
            self._parar_no_fim()

    def alternar_mudo(self):
        self.mutado = not self.mutado
        if self.mutado:
            self.slider_volume.setValue(0)
        else:
            self.slider_volume.setValue(max(1, round(self.volume * 100)))
        self._atualizar_volume()

    def alterar_volume(self, valor):
        valor = float(valor) / 100
        if valor > 0:
            self.volume = valor
            self.mutado = False
        else:
            self.mutado = True
        self._atualizar_volume()

    def _atualizar_volume(self):
        self.audio_saida.setVolume(0 if self.mutado else self.volume)
        self.botao_volume.setText("🔇" if self.mutado else "🔊")

    def atualizar_exibicao(self):
        atual = self.posicao_atual()
        self.tempo_atual.setText(self.formatar_tempo(atual))
        intensidade = 0.0
        if self.reproduzindo and not self.pausado:
            marcador = next(
                (
                    item
                    for item in reversed(self.marcadores)
                    if item["personagem"].casefold() == "casey"
                    and item["tempo"] <= atual < item.get("fim", item["tempo"])
                ),
                None,
            )
            if marcador:
                envelope = marcador.get("intensidade", [])
                intervalo_ms = marcador.get("intervalo_intensidade_ms", 40)
                indice = int((atual - marcador["tempo"]) * 1000 / intervalo_ms)
                if 0 <= indice < len(envelope):
                    intensidade = envelope[indice]
                if not marcador.get("visemas") and marcador.get("texto"):
                    marcador["visemas"] = sequencia_visemas(
                        marcador["texto"],
                        round((marcador["fim"] - marcador["tempo"]) * 1000),
                    )
                visema = visema_no_tempo(marcador, atual)
                if intensidade < self.LIMIAR_INTENSIDADE_VISEMA:
                    visema = "repouso"
                self.cena.avatar.definir_visema(visema)
            else:
                self.cena.avatar.definir_visema("repouso")
        else:
            self.cena.avatar.definir_visema("repouso")
        self.painel_legenda.atualizar(atual, self.legendas)
        self.trilha.atualizar(atual, self.duracao, self.marcadores, self.cores)

    def _posicao_mudou(self, posicao):
        self.posicao = posicao / 1000
        self.atualizar_exibicao()

    def _estado_mudou(self, estado):
        if estado == QMediaPlayer.PlaybackState.PlayingState:
            self.reproduzindo = True
            self.pausado = False
            self.botao.setText("▮▮")
        elif estado == QMediaPlayer.PlaybackState.PausedState:
            self.pausado = True
            self.atualizar_exibicao()
            self.botao.setText("▶")

    def _estado_midia_mudou(self, estado):
        if estado == QMediaPlayer.MediaStatus.EndOfMedia:
            self._parar_no_fim()

    def _atualizar_progresso(self):
        if self.reproduzindo and not self.pausado:
            self.atualizar_exibicao()

    def _parar_no_fim(self):
        self.reprodutor.stop()
        self.posicao = self.duracao
        self.reproduzindo = False
        self.pausado = False
        self.botao.setText("▶")
        self.atualizar_exibicao()


def main():
    app = QApplication.instance() or QApplication([])
    player = Player()
    player.show()
    app.exec()


if __name__ == "__main__":
    main()
