from pathlib import Path
import random
import tkinter as tk
from fractions import Fraction


class Avatar2D(tk.Canvas):
    ESCALA = 1
    ESCALA_MAXIMA = 10.0
    # Ajuste cada peça em relação à escala aplicada ao corpo.
    ESCALAS_RELATIVAS = {
        "olhos": 0.54,
        "boca_aberta": 2.1,
        "boca_fechada": 2.9,
        "cabelo": 3.1256,
    }
    # Coordenadas proporcionais ao PNG upper.png, com origem no canto superior.
    POSICOES = {
        "olhos": (0.50, 0.266),
        "boca_aberta": (0.497, 0.39),
        "boca_fechada": (0.497, 0.4),
    }

    def __init__(self, pai, diretorio=None, fundo="#0f0f0f"):
        super().__init__(pai, bg=fundo, highlightthickness=0)
        raiz = (
            Path(diretorio)
            if diretorio
            else Path(__file__).resolve().parent / "personagens" / "Casey" / "corpo"
        )
        self.imagens = {
            nome: self._aplicar_escala(
                tk.PhotoImage(file=str(raiz / arquivo)),
                self._tamanho_relativo(nome),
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
        self._boca_aberta = False
        self._falando = False
        self._itens = {}
        self.bind("<Configure>", self._desenhar)
        self.after(900, self._piscar)

    def _tamanho_relativo(self, nome):
        """Retorna o tamanho da peça em relação ao tamanho global do avatar."""
        return self.ESCALA * self._escala_relativa(nome)

    def _escala_relativa(self, nome):
        for prefixo, escala in self.ESCALAS_RELATIVAS.items():
            if nome == prefixo or nome.startswith(f"{prefixo}_"):
                return escala
        return 1.0

    @staticmethod
    def _aplicar_escala(imagem, escala):
        escala = float(escala)
        if escala <= 0:
            raise ValueError("ESCALA deve ser maior que zero")

        escala = min(escala, Avatar2D.ESCALA_MAXIMA)
        if escala < 1:
            fator = max(1, round(1 / escala))
            return imagem if fator == 1 else imagem.subsample(fator, fator)

        razao = Fraction(str(escala)).limit_denominator(100)
        if razao.numerator == razao.denominator:
            return imagem
        return imagem.zoom(razao.numerator, razao.numerator).subsample(
            razao.denominator, razao.denominator
        )

    def definir_falando(self, falando):
        falando = bool(falando)
        if falando != self._falando:
            self._falando = falando
            self._boca_aberta = falando
            self._desenhar()

    def _piscar(self):
        if not self.winfo_exists():
            return
        self._olhos_fechados = True
        self._desenhar()
        self.after(150, self._abrir_olhos)
        self.after(random.randint(2200, 4800), self._piscar)

    def _abrir_olhos(self):
        if self.winfo_exists():
            self._olhos_fechados = False
            self._desenhar()

    def _desenhar(self, _evento=None):
        largura, altura = self.winfo_width(), self.winfo_height()
        if largura < 2 or altura < 2:
            return
        corpo = self.imagens["corpo"]
        escala = min(largura / corpo.width(), altura / corpo.height(), 1.0)
        fator = max(1, int(1 / escala + 0.999))
        corpo_exibido = corpo if fator == 1 else corpo.subsample(fator, fator)
        x = (largura - corpo_exibido.width()) // 2
        y = altura - corpo_exibido.height()
        self.delete("all")
        self._itens.clear()
        self._itens["corpo"] = self.create_image(x, y, image=corpo_exibido, anchor="nw")
        self._corpo_exibido = corpo_exibido

        # Os arquivos de olhos têm uma tela larga própria; centralizá-la sobre o rosto.
        olhos = self.imagens[
            "olhos_fechados" if self._olhos_fechados else "olhos_abertos"
        ]
        nome_boca = "boca_aberta" if self._boca_aberta else "boca_fechada"
        boca = self.imagens[nome_boca]
        cabelo = self.imagens["cabelo"]
        reducao = max(1, fator)
        olhos_exibidos = olhos if reducao == 1 else olhos.subsample(reducao, reducao)
        boca_exibida = boca if reducao == 1 else boca.subsample(reducao, reducao)
        cabelo_exibido = cabelo if reducao == 1 else cabelo.subsample(reducao, reducao)
        centro_x_olhos = x + corpo_exibido.width() * self.POSICOES["olhos"][0]
        self._itens["olhos"] = self.create_image(
            centro_x_olhos,
            y + int(corpo_exibido.height() * self.POSICOES["olhos"][1]),
            image=olhos_exibidos,
            anchor="n",
        )
        self._itens["boca"] = self.create_image(
            x + corpo_exibido.width() * self.POSICOES[nome_boca][0],
            y + int(corpo_exibido.height() * self.POSICOES[nome_boca][1]),
            image=boca_exibida,
            anchor="n",
        )
        self._itens["cabelo"] = self.create_image(
            x,
            y,
            image=cabelo_exibido,
            anchor="nw",
        )
        self._olhos_exibidos = olhos_exibidos
        self._boca_exibida = boca_exibida
        self._cabelo_exibido = cabelo_exibido
