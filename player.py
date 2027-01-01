import os
import time
import threading
import tkinter as tk
from tkinter import ttk

import pygame
from pydub import AudioSegment
from avata import Avatar2D


class BotaoCircular(tk.Canvas):
    def __init__(self, pai, texto, comando, principal=False):
        self.diametro = 56 if principal else 46
        self.cor = "#ff0033" if principal else "#272727"
        self.cor_hover = "#cc0029" if principal else "#3a3a3a"
        self.texto = texto
        self.comando = comando
        super().__init__(
            pai,
            width=self.diametro,
            height=self.diametro,
            bg="#0f0f0f",
            highlightthickness=0,
            cursor="hand2",
        )
        self.bind("<Button-1>", lambda _evento: self.comando())
        self.bind(
            "<Enter>",
            lambda _evento: self.itemconfigure(self.circulo, fill=self.cor_hover),
        )
        self.bind(
            "<Leave>", lambda _evento: self.itemconfigure(self.circulo, fill=self.cor)
        )
        margem = 1
        self.circulo = self.create_oval(
            margem,
            margem,
            self.diametro - margem,
            self.diametro - margem,
            fill=self.cor,
            outline="",
        )
        self.rotulo = self.create_text(
            self.diametro / 2,
            self.diametro / 2,
            text=self.texto,
            fill="white",
            font=("Arial", 15 if principal else 10, "bold"),
        )

    def set_text(self, texto):
        self.itemconfigure(self.rotulo, text=texto)


class VolumeSlider(tk.Canvas):
    def __init__(self, pai, comando):
        super().__init__(
            pai,
            width=112,
            height=36,
            bg="#0f0f0f",
            highlightthickness=0,
            cursor="hand2",
        )
        self.valor = 100
        self.comando = comando
        self.bind("<Configure>", lambda _evento: self.desenhar())
        self.bind("<Button-1>", self.ajustar)
        self.bind("<B1-Motion>", self.ajustar)

    def get(self):
        return self.valor

    def set(self, valor):
        self.valor = max(0, min(100, float(valor)))
        self.desenhar()

    def ajustar(self, evento):
        largura = max(1, self.winfo_width() - 16)
        self.valor = max(0, min(100, (evento.x - 8) / largura * 100))
        self.desenhar()
        self.comando(self.valor)

    def desenhar(self):
        self.delete("all")
        inicio, fim = 8, max(9, self.winfo_width() - 8)
        x = inicio + (fim - inicio) * self.valor / 100
        y = self.winfo_height() / 2
        self.create_line(inicio, y, fim, y, fill="#4a4a4a", width=4, capstyle="round")
        if x > inicio:
            self.create_line(inicio, y, x, y, fill="#f1f1f1", width=4, capstyle="round")
        self.create_oval(x - 6, y - 6, x + 6, y + 6, fill="#f1f1f1", outline="")


class Player:
    PULO_SEGUNDOS = 3
    FRACAO_ALTURA_LEGENDA = 0.2
    MARGEM_LEGENDA = 60
    FONTE_MINIMA = 10
    FONTE_MAXIMA = 24
    FATOR_FONTE_JANELA = 0.022
    CORES_PERSONAGENS = [
        "#ff5252",
        "#1dd326",
        "#b700ff",
        "#ffa600",
        "#006eff",
        "#ff8800",
    ]

    def __init__(self, caminho_audio=None, marcadores=None, gerador=None):
        self.caminho_audio = caminho_audio
        self.duracao = (
            len(AudioSegment.from_mp3(caminho_audio)) / 1000 if caminho_audio else 0
        )
        self.audio_pronto = caminho_audio is not None
        self.marcadores = sorted(marcadores or [], key=lambda item: item["tempo"])
        self.legendas = []
        self.cache_alturas_legendas = {}
        self.cores = {}
        for marcador in self.marcadores:
            nome = marcador["personagem"]
            if nome not in self.cores:
                self.cores[nome] = self.CORES_PERSONAGENS[
                    len(self.cores) % len(self.CORES_PERSONAGENS)
                ]

        self.posicao = 0.0
        self.inicio_reproducao = None
        self.reproduzindo = False
        self.pausado = False
        self.arrastando = False
        self.retomar_apos_arraste = False
        self.timer_generation = 0
        self.volume = 1.0
        self.mutado = False

        pygame.mixer.init()
        if caminho_audio:
            pygame.mixer.music.load(caminho_audio)

        self.janela = tk.Tk()
        self.janela.title("Player")
        self.janela.geometry("960x600")
        self.janela.minsize(680, 470)
        self.janela.state("zoomed")
        self.janela.configure(bg="#0f0f0f")
        caminho_icone = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "player.ico"
        )
        self.janela.iconbitmap(default=caminho_icone)
        self.janela.iconbitmap(caminho_icone)
        self.janela.bind("<space>", self.atalho_espaco)
        self.janela.bind("<Left>", lambda _evento: self.buscar(-self.PULO_SEGUNDOS))
        self.janela.bind("<Right>", lambda _evento: self.buscar(self.PULO_SEGUNDOS))
        self.janela.bind("<Shift-Left>", lambda _evento: self.buscar(-15))
        self.janela.bind("<Shift-Right>", lambda _evento: self.buscar(15))
        self.janela.bind(
            "<Configure>",
            lambda _evento: self.janela.after_idle(self._imprimir_dimensoes_legenda),
        )

        self.criar_interface()
        self.janela.protocol("WM_DELETE_WINDOW", self.fechar)
        if gerador:
            self.janela.after(
                100,
                lambda: threading.Thread(
                    target=gerador, args=(self,), daemon=True
                ).start(),
            )
        self.janela.mainloop()

    def _ajustar_altura_legenda(self, _evento=None):
        if not hasattr(self, "painel_legenda"):
            return
        altura = max(
            1,
            round(self.janela.winfo_height() * self.FRACAO_ALTURA_LEGENDA),
        )
        self.avatar.pack_configure(pady=(0, altura))
        self.rodape.place(
            relx=0.5,
            rely=1.0,
            relwidth=0.94,
            relheight=self.FRACAO_ALTURA_LEGENDA,
            anchor="s",
        )
        self.painel_legenda.configure(height=max(1, round(altura * 0.72)))

    def _imprimir_dimensoes_legenda(self):
        if not hasattr(self, "painel_legenda"):
            return
        print(
            "Legenda resize:",
            f"janela={self.janela.winfo_width()}x{self.janela.winfo_height()}",
            f"painel={self.painel_legenda.winfo_width()}x"
            f"{self.painel_legenda.winfo_height()}",
            f"fracao_altura={self.FRACAO_ALTURA_LEGENDA}",
        )

    def atualizar_geracao(self, percentual, mensagem):
        def atualizar():
            if not self.janela.winfo_exists():
                return
            self.status_geracao.set(mensagem)
            self.valor_geracao.set(max(0, min(100, percentual)))

        try:
            self.janela.after(0, atualizar)
        except tk.TclError:
            pass

    def falha_geracao(self, mensagem):
        def atualizar():
            if self.janela.winfo_exists():
                self.status_geracao.set(mensagem)
                for widget in self.painel_geracao.winfo_children():
                    if isinstance(widget, tk.Label):
                        widget.configure(fg="#ff6b6b")

        try:
            self.janela.after(0, atualizar)
        except tk.TclError:
            pass

    def carregar_audio(
        self, caminho_audio, marcadores=None, legendas=None, duracao_ms=None
    ):
        def carregar():
            if not self.janela.winfo_exists():
                return
            pygame.mixer.music.load(caminho_audio)
            self.caminho_audio = caminho_audio
            self.duracao = (
                duracao_ms / 1000
                if duracao_ms is not None
                else len(AudioSegment.from_mp3(caminho_audio)) / 1000
            )
            self.posicao = 0
            self.marcadores = sorted(marcadores or [], key=lambda item: item["tempo"])
            self.legendas = sorted(legendas or [], key=lambda item: item["tempo"])
            self.cache_alturas_legendas.clear()
            self.cores.clear()
            for marcador in self.marcadores:
                nome = marcador["personagem"]
                if nome not in self.cores:
                    self.cores[nome] = self.CORES_PERSONAGENS[
                        len(self.cores) % len(self.CORES_PERSONAGENS)
                    ]
            self.audio_pronto = True
            self.tempo_total.set(self.formatar_tempo(self.duracao))
            self.painel_geracao.place_forget()
            self.atualizar_exibicao()

        try:
            self.janela.after(0, carregar)
        except tk.TclError:
            pass

    def criar_interface(self):
        self.avatar = Avatar2D(self.janela)
        self.avatar.pack(fill="both", expand=True)

        self.painel_geracao = tk.Frame(self.janela, bg="#0f0f0f")
        self.status_geracao = tk.StringVar(value="Aguardando gera\u00e7\u00e3o...")
        tk.Label(
            self.painel_geracao,
            textvariable=self.status_geracao,
            font=("Arial", 11),
            fg="#aaaaaa",
            bg="#0f0f0f",
        ).pack(fill="x", pady=(0, 10))
        estilo = ttk.Style(self.janela)
        estilo.configure(
            "Geracao.Horizontal.TProgressbar",
            troughcolor="#303030",
            background="#ff0033",
            bordercolor="#303030",
            lightcolor="#ff0033",
            darkcolor="#ff0033",
        )
        self.valor_geracao = tk.DoubleVar(value=0)
        self.barra_geracao = ttk.Progressbar(
            self.painel_geracao,
            variable=self.valor_geracao,
            maximum=100,
            mode="determinate",
            style="Geracao.Horizontal.TProgressbar",
        )
        self.barra_geracao.pack(fill="x")
        self.painel_geracao.place(relx=0.5, rely=0.46, relwidth=0.46, anchor="center")

        self.rodape = tk.Frame(self.janela, bg="#0f0f0f")
        self.rodape.place(
            relx=0.5,
            rely=1.0,
            relwidth=0.94,
            relheight=self.FRACAO_ALTURA_LEGENDA,
            anchor="s",
        )
        self.painel_legenda = tk.Canvas(
            self.rodape,
            height=1,
            bg="#0f0f0f",
            highlightthickness=0,
        )
        self.painel_legenda.pack(fill="x", pady=(0, 8))
        self.janela.bind("<Configure>", self._ajustar_altura_legenda)
        self.tempo_atual = tk.StringVar(value=self.formatar_tempo(0))
        self.tempo_total = tk.StringVar(value=self.formatar_tempo(self.duracao))
        linha_tempo = tk.Frame(self.rodape, bg="#0f0f0f")
        linha_tempo.pack(fill="x")
        tk.Label(
            linha_tempo,
            textvariable=self.tempo_atual,
            fg="#aaaaaa",
            bg="#0f0f0f",
            font=("Arial", 9),
        ).pack(side="left", padx=(0, 10))
        tk.Label(
            linha_tempo,
            textvariable=self.tempo_total,
            fg="#aaaaaa",
            bg="#0f0f0f",
            font=("Arial", 9),
        ).pack(side="right", padx=(10, 0))
        self.trilha = tk.Canvas(
            linha_tempo,
            height=60,
            bg="#0f0f0f",
            highlightthickness=0,
            cursor="hand2",
        )
        self.trilha.pack(side="left", fill="x", expand=True, pady=(3, 10))
        self.trilha.bind("<Configure>", lambda _evento: self.desenhar_trilha())
        self.trilha.bind("<Button-1>", self.iniciar_arraste)
        self.trilha.bind("<B1-Motion>", self.mover_arraste)
        self.trilha.bind("<ButtonRelease-1>", self.finalizar_arraste)
        self.trilha.bind("<Motion>", self.mostrar_tooltip_marcador)
        self.trilha.bind("<Leave>", self.esconder_tooltip_marcador)

        controles = tk.Frame(self.rodape, bg="#0f0f0f", height=62)
        controles.pack(fill="x")
        controles.pack_propagate(False)
        volume = tk.Frame(controles, bg="#0f0f0f")
        volume.place(relx=1, rely=0.5, anchor="e")
        self.botao_volume = tk.Button(
            volume,
            text="\U0001f50a",
            command=self.alternar_mudo,
            font=("Segoe UI Emoji", 21),
            fg="#f1f1f1",
            bg="#0f0f0f",
            activeforeground="#ffffff",
            activebackground="#0f0f0f",
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            padx=2,
            pady=0,
            cursor="hand2",
        )
        self.botao_volume.pack(side="right")
        self.slider_volume = VolumeSlider(volume, self.alterar_volume)
        self.slider_visivel = False
        self.slider_volume.pack(side="left", before=self.botao_volume)
        self.slider_volume.pack_forget()
        self.esconder_slider_id = None
        for widget in (volume, self.botao_volume, self.slider_volume):
            widget.bind("<Enter>", self.mostrar_slider_volume)
            widget.bind("<Leave>", self.agendar_ocultar_slider_volume)

        transportes = tk.Frame(controles, bg="#0f0f0f")
        transportes.place(relx=0.5, rely=0.5, anchor="center")
        botoes = tk.Frame(transportes, bg="#0f0f0f")
        botoes.pack(anchor="center")
        self.criar_botao(
            botoes,
            f"\u2212{self.PULO_SEGUNDOS}",
            lambda: self.buscar(-self.PULO_SEGUNDOS),
        ).pack(side="left", padx=8)
        self.botao = self.criar_botao(botoes, "\u25b6", self.reproduzir, principal=True)
        self.botao.pack(side="left", padx=8)
        self.criar_botao(
            botoes,
            f"+{self.PULO_SEGUNDOS}",
            lambda: self.buscar(self.PULO_SEGUNDOS),
        ).pack(side="left", padx=8)

    @staticmethod
    def criar_botao(pai, texto, comando, principal=False):
        return BotaoCircular(pai, texto, comando, principal=principal)

    @staticmethod
    def formatar_tempo(segundos):
        segundos = max(0, int(segundos))
        return f"{segundos // 60:02d}:{segundos % 60:02d}"

    def posicao_atual(self):
        if (
            self.reproduzindo
            and not self.pausado
            and self.inicio_reproducao is not None
        ):
            return min(
                self.duracao, self.posicao + time.monotonic() - self.inicio_reproducao
            )
        return self.posicao

    def tempo_na_posicao(self, x):
        largura = max(1, self.trilha.winfo_width() - 16)
        return max(0, min(self.duracao, (x - 8) / largura * self.duracao))

    def tempo_para_clique(self, x):
        tempo = self.tempo_na_posicao(x)
        if not self.marcadores:
            return tempo
        marcador = min(self.marcadores, key=lambda item: abs(item["tempo"] - tempo))
        if abs(marcador["tempo"] - tempo) <= 3:
            return max(0, marcador["tempo"] - 1)
        return tempo

    def desenhar_trilha(self):
        if not hasattr(self, "trilha"):
            return
        self.trilha.delete("all")
        largura = self.trilha.winfo_width()
        if largura <= 1:
            return
        y = 48
        inicio, fim = 8, largura - 8
        progresso = inicio + (fim - inicio) * self.posicao_atual() / max(
            self.duracao, 1
        )
        self.trilha.create_line(
            inicio, y, fim, y, fill="#4a4a4a", width=4, capstyle="round"
        )
        self.trilha.create_line(
            inicio, y, progresso, y, fill="#ff0033", width=4, capstyle="round"
        )
        for marcador in self.marcadores:
            x = inicio + (fim - inicio) * marcador["tempo"] / max(self.duracao, 1)
            self.trilha.create_line(
                x,
                40,
                x,
                56,
                fill=self.cores[marcador["personagem"]],
                width=3,
                tags=("marcador",),
            )
        self.trilha.create_oval(
            progresso - 6, y - 6, progresso + 6, y + 6, fill="#ff0033", outline=""
        )
        if getattr(self, "x_mouse", None) is not None:
            self.desenhar_tooltip_marcador(self.x_mouse)

    def mostrar_tooltip_marcador(self, evento):
        self.x_mouse = evento.x
        self.desenhar_tooltip_marcador(evento.x)

    def desenhar_tooltip_marcador(self, x_mouse):
        if not self.marcadores:
            return
        largura = max(1, self.trilha.winfo_width() - 16)
        marcador = min(
            self.marcadores,
            key=lambda item: abs(
                8 + largura * item["tempo"] / max(self.duracao, 1) - x_mouse
            ),
        )
        x_marcador = 8 + largura * marcador["tempo"] / max(self.duracao, 1)
        if abs(x_marcador - x_mouse) > 9:
            self.trilha.delete("tooltip_marcador")
            return
        texto = f'{marcador["personagem"]} · {self.formatar_tempo(marcador["tempo"])}'
        if getattr(self, "tooltip_marcador", None) is not None:
            self.trilha.delete(self.tooltip_marcador)
        self.tooltip_marcador = self.trilha.create_text(
            max(55, min(self.trilha.winfo_width() - 55, x_marcador)),
            15,
            text=texto,
            fill="#ffffff",
            font=("Arial", 10, "bold"),
            anchor="center",
            tags=("tooltip_marcador",),
        )
        caixa = self.trilha.bbox(self.tooltip_marcador)
        if caixa:
            fundo = self.trilha.create_rectangle(
                caixa[0] - 9,
                caixa[1] - 8,
                caixa[2] + 9,
                caixa[3] + 6,
                fill="#303030",
                outline="#555555",
                width=1,
                tags=("tooltip_marcador",),
            )
            self.trilha.tag_raise(self.tooltip_marcador, fundo)

    def esconder_tooltip_marcador(self, _evento=None):
        self.x_mouse = None
        self.trilha.delete("tooltip_marcador")

    def iniciar_arraste(self, evento):
        if not self.audio_pronto:
            return
        self.arrastando = True
        self.arraste_moveu = False
        self.retomar_apos_arraste = self.reproduzindo and not self.pausado
        if self.retomar_apos_arraste:
            self.posicao = self.posicao_atual()
            pygame.mixer.music.pause()
            self.pausado = True
            self.timer_generation += 1
        self.posicao = self.tempo_para_clique(evento.x)
        self.atualizar_exibicao()

    def mover_arraste(self, evento):
        if self.arrastando and self.audio_pronto:
            self.arraste_moveu = True
            self.posicao = self.tempo_na_posicao(evento.x)
            self.atualizar_exibicao()

    def finalizar_arraste(self, evento):
        if not self.arrastando:
            return
        self.posicao = (
            self.tempo_na_posicao(evento.x)
            if self.arraste_moveu
            else self.tempo_para_clique(evento.x)
        )
        self.arrastando = False
        if self.retomar_apos_arraste:
            self.iniciar_audio()
        elif self.reproduzindo:
            self.pausado = True
            self.botao.set_text("▶")
        self.retomar_apos_arraste = False
        if self.posicao >= self.duracao:
            self.parar_no_fim()
        else:
            self.atualizar_exibicao()

    def alternar_mudo(self):
        self.mutado = not self.mutado
        if self.mutado:
            atual = self.slider_volume.get() / 100
            if atual > 0:
                self.volume = atual
            self.slider_volume.set(0)
        else:
            self.slider_volume.set(max(1, round(self.volume * 100)))
        self.atualizar_volume_audio()

    def mostrar_slider_volume(self, _evento=None):
        if self.esconder_slider_id is not None:
            self.janela.after_cancel(self.esconder_slider_id)
            self.esconder_slider_id = None
        if not self.slider_visivel:
            self.slider_volume.pack(side="left", before=self.botao_volume)
            self.slider_visivel = True

    def agendar_ocultar_slider_volume(self, _evento=None):
        if self.esconder_slider_id is not None:
            self.janela.after_cancel(self.esconder_slider_id)
        self.esconder_slider_id = self.janela.after(
            250, self.ocultar_slider_volume_se_mouse_fora
        )

    def ocultar_slider_volume_se_mouse_fora(self):
        self.esconder_slider_id = None
        widget = self.janela.winfo_containing(
            self.janela.winfo_pointerx(), self.janela.winfo_pointery()
        )
        if widget in (self.botao_volume, self.slider_volume):
            return
        self.slider_volume.pack_forget()
        self.slider_visivel = False

    def alterar_volume(self, valor):
        valor = float(valor) / 100
        if valor > 0:
            self.volume = valor
            self.mutado = False
        else:
            self.mutado = True
        self.atualizar_volume_audio()

    def atualizar_volume_audio(self):
        pygame.mixer.music.set_volume(0 if self.mutado else self.volume)
        self.botao_volume.config(text="\U0001f507" if self.mutado else "\U0001f50a")

    def buscar(self, delta):
        if self.audio_pronto:
            self.ir_para(self.posicao_atual() + delta)

    def ir_para(self, destino):
        estava_reproduzindo = self.reproduzindo and not self.pausado
        self.posicao = max(0.0, min(self.duracao, float(destino)))
        if estava_reproduzindo:
            self.iniciar_audio()
        elif self.pausado:
            pygame.mixer.music.stop()
            self.pausado = False
            self.reproduzindo = False
            self.botao.set_text("▶")
        self.atualizar_exibicao()
        if self.posicao >= self.duracao:
            self.parar_no_fim()

    def iniciar_audio(self):
        pygame.mixer.music.stop()
        if self.posicao >= self.duracao:
            self.posicao = 0.0
        pygame.mixer.music.play(start=self.posicao)
        self.inicio_reproducao = time.monotonic()
        self.reproduzindo = True
        self.pausado = False
        self.botao.set_text("▮▮")
        self.agendar_progresso()

    def reproduzir(self):
        if not self.audio_pronto:
            return
        if not self.reproduzindo:
            if self.posicao >= self.duracao:
                self.posicao = 0.0
            self.iniciar_audio()
        elif not self.pausado:
            self.posicao = self.posicao_atual()
            pygame.mixer.music.pause()
            self.pausado = True
            self.timer_generation += 1
            self.botao.set_text("▶")
            self.atualizar_exibicao()
        else:
            pygame.mixer.music.unpause()
            self.inicio_reproducao = time.monotonic()
            self.pausado = False
            self.botao.set_text("▮▮")
            self.agendar_progresso()

    def agendar_progresso(self):
        self.timer_generation += 1
        generation = self.timer_generation
        self.janela.after(100, lambda: self.atualizar_progresso(generation))

    def atalho_espaco(self, _evento):
        self.reproduzir()
        return "break"

    def atualizar_exibicao(self):
        atual = self.posicao_atual()
        self.tempo_atual.set(self.formatar_tempo(atual))
        self.avatar.definir_falando(
            any(
                marcador["personagem"].casefold() == "casey"
                and marcador["tempo"] <= atual < marcador.get("fim", marcador["tempo"])
                for marcador in self.marcadores
            )
        )
        self.painel_legenda.delete("all")
        if self.legendas:
            indice_atual = next(
                (
                    indice
                    for indice, legenda in enumerate(self.legendas)
                    if legenda["tempo"] <= atual < legenda["fim"]
                ),
                None,
            )
            if indice_atual is None:
                indice_atual = next(
                    (
                        indice
                        for indice, legenda in enumerate(self.legendas)
                        if legenda["tempo"] > atual
                    ),
                    None,
                )
                progresso = 0.0
                if indice_atual == 0:
                    indice_atual = None
            else:
                legenda_atual = self.legendas[indice_atual]
                progresso = (atual - legenda_atual["tempo"]) / max(
                    0.001, legenda_atual["fim"] - legenda_atual["tempo"]
                )

            if indice_atual is not None:
                centro_y = self.painel_legenda.winfo_height() / 2
                largura_painel = max(1, self.painel_legenda.winfo_width())
                largura_texto = max(1, largura_painel - self.MARGEM_LEGENDA)
                altura_janela = max(1, self.janela.winfo_height())
                tamanho_fonte = max(
                    self.FONTE_MINIMA,
                    min(
                        self.FONTE_MAXIMA,
                        round(altura_janela * self.FATOR_FONTE_JANELA),
                    ),
                )
                fonte_legenda = ("Arial", tamanho_fonte, "bold")
                alturas = []
                for legenda in self.legendas:
                    chave_altura = (legenda["texto"], largura_texto, tamanho_fonte)
                    if chave_altura not in self.cache_alturas_legendas:
                        item = self.painel_legenda.create_text(
                            -10_000,
                            -10_000,
                            text=legenda["texto"],
                            font=fonte_legenda,
                            width=largura_texto,
                            justify="center",
                        )
                        caixa = self.painel_legenda.bbox(item)
                        altura = max(34, caixa[3] - caixa[1] + 12) if caixa else 34
                        self.cache_alturas_legendas[chave_altura] = altura
                        self.painel_legenda.delete(item)
                    alturas.append(self.cache_alturas_legendas[chave_altura])

                posicoes = {indice_atual: centro_y}
                for indice in range(indice_atual - 1, -1, -1):
                    espaco = (alturas[indice] + alturas[indice + 1]) / 2
                    posicoes[indice] = posicoes[indice + 1] - espaco
                for indice in range(indice_atual + 1, len(alturas)):
                    espaco = (alturas[indice - 1] + alturas[indice]) / 2
                    posicoes[indice] = posicoes[indice - 1] + espaco

                if indice_atual < len(alturas) - 1:
                    deslocamento = (
                        alturas[indice_atual] + alturas[indice_atual + 1]
                    ) / 2
                elif indice_atual > 0:
                    deslocamento = (
                        alturas[indice_atual - 1] + alturas[indice_atual]
                    ) / 2
                else:
                    deslocamento = alturas[indice_atual]

                print(
                    "[LEGENDA]",
                    f"janela={self.janela.winfo_width()}x{altura_janela}",
                    f"painel={largura_painel}x" f"{self.painel_legenda.winfo_height()}",
                    f"fonte={tamanho_fonte}",
                    f"area_texto={largura_texto}",
                    f"indice={indice_atual}/{len(self.legendas) - 1}",
                    f"progresso={progresso:.3f}",
                    f"centro_y={centro_y:.1f}",
                    f"deslocamento={deslocamento:.1f}",
                    f"altura_itens={min(alturas)}-{max(alturas)}",
                )

                for indice, legenda in enumerate(self.legendas):
                    y = posicoes[indice] - progresso * deslocamento
                    distancia = (y - centro_y) / max(34, alturas[indice])
                    if abs(distancia) > 2.1:
                        continue
                    intensidade = max(55, 255 - round(abs(distancia) * 105))
                    cor = f"#{intensidade:02x}{intensidade:02x}{intensidade:02x}"
                    self.painel_legenda.create_text(
                        largura_painel / 2,
                        y,
                        text=legenda["texto"],
                        fill=cor,
                        font=fonte_legenda,
                        width=largura_texto,
                        justify="center",
                        anchor="center",
                    )
        self.desenhar_trilha()

    def parar_no_fim(self):
        pygame.mixer.music.stop()
        self.posicao = self.duracao
        self.reproduzindo = False
        self.pausado = False
        self.botao.set_text("▶")
        self.atualizar_exibicao()

    def atualizar_progresso(self, generation):
        if generation != self.timer_generation or not self.reproduzindo or self.pausado:
            return
        atual = self.posicao_atual()
        if not pygame.mixer.music.get_busy() or atual >= self.duracao:
            self.parar_no_fim()
            return
        self.atualizar_exibicao()
        self.janela.after(100, lambda: self.atualizar_progresso(generation))

    def fechar(self):
        pygame.mixer.music.stop()
        pygame.mixer.quit()
        self.janela.destroy()
