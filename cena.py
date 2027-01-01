from PySide6.QtWidgets import QVBoxLayout, QWidget

from avata import Avatar2D


class Cena(QWidget):
    def __init__(self, pai=None, fundo="#0f0f0f"):
        super().__init__(pai)
        self.setStyleSheet(f"background-color: {fundo};")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.avatar = Avatar2D(self, fundo=fundo, alinhamento="esquerda")
        layout.addWidget(self.avatar)
