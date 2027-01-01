import asyncio
import edge_tts
import hashlib
import os
import random
import re
from pydub import AudioSegment
from pydub.effects import compress_dynamic_range, normalize
import io
from PySide6.QtWidgets import QApplication
from player import Player
from visemas import sequencia_visemas

PERSONAGENS = {
    "Narrador": "Male",
    "Casey": "Female",
    "Keshav Malani": "Male",
    "Richard Weyhrauch": "Male",
}
VOZ_NARRADOR = "en-US-ChristopherNeural"
CAMINHO = "dialogos/Business/1 Data Technology/1/"

AMBIENTES = {"coworking space": {"arquivo": "coworking.wav", "volume_db": -10}}
VOZ_COMPRESSOR_THRESHOLD_DBFS = -24
VOZ_COMPRESSOR_RATIO = 2.0
VOZ_COMPRESSOR_ATTACK_MS = 5
VOZ_COMPRESSOR_RELEASE_MS = 50


async def gerar_audio(texto, voz, velocidade="+0%", tom=0):
    for tentativa in range(3):
        try:
            comunicacao = edge_tts.Communicate(
                text=texto,
                voice=voz,
                rate=velocidade,
                volume="+100%",
                pitch=f"{tom:+d}Hz",
            )

            audio_bytes = b""

            async for trecho in comunicacao.stream():
                if trecho["type"] == "audio":
                    audio_bytes += trecho["data"]

            if not audio_bytes:
                raise RuntimeError("Nenhum áudio foi recebido.")

            audio = AudioSegment.from_file(io.BytesIO(audio_bytes), format="mp3")
            return normalize(audio)

        except Exception as erro:
            print(f"Falha na tentativa {tentativa + 1}/3: {erro}")
            if tentativa < 2:
                await asyncio.sleep(2)

    raise RuntimeError(f"Não foi possível gerar o áudio da fala.")


async def carregar_vozes():
    vozes_disponiveis = await edge_tts.list_voices()

    sotaques = {
        "en-US": "Americano",
        "en-GB": "Britânico",
        "en-IN": "Indiano",
        "en-AU": "Australiano",
        "en-CA": "Canadense",
        "en-IE": "Irlandês",
        "en-ZA": "Sul-africano",
    }

    banco = {locale: {"Female": [], "Male": []} for locale in sotaques}

    for voz in vozes_disponiveis:
        locale = voz["Locale"]

        if locale not in banco:
            continue

        if voz["Gender"] == "Female":
            banco[locale]["Female"].append(voz["ShortName"])

        elif voz["Gender"] == "Male":
            banco[locale]["Male"].append(voz["ShortName"])

    return banco, sotaques


def montar_conversa(conversa):
    conversa.export(
        f"{CAMINHO}audios/conversa_completa.mp3", format="mp3", bitrate="192k"
    )

    print("Conversa completa gerada!")


def validar_dialogo(blocos):
    erros = []

    for numero, bloco in enumerate(blocos, start=1):
        try:
            personagem, texto = bloco[1:].split("]", 1)
        except ValueError:
            erros.append(f"Bloco {numero}: formato inválido.")
            continue

        personagem = personagem.strip()
        texto = " ".join(texto.split())

        if personagem not in PERSONAGENS:
            erros.append(f"Bloco {numero}: personagem '{personagem}' não cadastrado.")

        if not texto:
            erros.append(f"Bloco {numero}: fala vazia para '{personagem}'.")

    if not blocos:
        erros.append("O roteiro está vazio.")

    if erros:
        print("\nErros encontrados no roteiro:")

        for erro in erros:
            print(f"- {erro}")

        return False

    personagens_encontrados = list(
        dict.fromkeys(bloco[1:].split("]", 1)[0].strip() for bloco in blocos)
    )

    return personagens_encontrados


def adicionar_ambiente(
    conversa,
    ambiente,
    intervalos_sem_ambiente=(),
    inicio_ambiente_ms=0,
):
    configuracao = AMBIENTES.get(ambiente)
    if configuracao is None:
        print("Nenhum ambiente sonoro cadastrado para este cenário.")
        return conversa

    caminho = f"ambientes/{configuracao['arquivo']}"
    if not os.path.exists(caminho):
        print(f"Arquivo de ambiente não encontrado: {caminho}")
        return conversa

    som_ambiente = normalize(AudioSegment.from_file(caminho))
    while len(som_ambiente) < len(conversa):
        som_ambiente += normalize(AudioSegment.from_file(caminho))

    som_ambiente = som_ambiente[: len(conversa)] + configuracao["volume_db"]
    inicio_ambiente_ms = max(0, min(inicio_ambiente_ms, len(conversa)))
    if inicio_ambiente_ms:
        silencio_inicial = (
            AudioSegment.silent(
                duration=inicio_ambiente_ms,
                frame_rate=som_ambiente.frame_rate,
            )
            .set_channels(som_ambiente.channels)
            .set_sample_width(som_ambiente.sample_width)
        )
        som_ambiente = silencio_inicial + som_ambiente[inicio_ambiente_ms:]

    fade_in_ms = 1_000  # Fade in do ambiente no in\u00edcio das falas
    duracao_fade_ambiente = min(
        fade_in_ms,
        max(0, len(som_ambiente) - inicio_ambiente_ms),
    )
    if duracao_fade_ambiente:
        fim_fade = inicio_ambiente_ms + duracao_fade_ambiente
        som_ambiente = (
            som_ambiente[:inicio_ambiente_ms]
            + som_ambiente[inicio_ambiente_ms:fim_fade].fade_in(duracao_fade_ambiente)
            + som_ambiente[fim_fade:]
        )

    fade_out_ambiente_ms = 5_000
    duracao_fade_out = min(fade_out_ambiente_ms, len(som_ambiente))
    if duracao_fade_out:
        inicio_fade_out = len(som_ambiente) - duracao_fade_out
        som_ambiente = som_ambiente[:inicio_fade_out] + som_ambiente[
            inicio_fade_out:
        ].fade_out(duracao_fade_out)

    if intervalos_sem_ambiente:
        faixa_ambiente = AudioSegment.empty()
        cursor = 0
        for inicio, fim in sorted(intervalos_sem_ambiente):
            inicio = max(cursor, min(inicio, len(conversa)))
            fim = max(inicio, min(fim, len(conversa)))
            faixa_ambiente += som_ambiente[cursor:inicio]
            silencio = (
                AudioSegment.silent(
                    duration=fim - inicio,
                    frame_rate=som_ambiente.frame_rate,
                )
                .set_channels(som_ambiente.channels)
                .set_sample_width(som_ambiente.sample_width)
            )
            faixa_ambiente += silencio
            cursor = fim
        faixa_ambiente += som_ambiente[cursor:]
        som_ambiente = faixa_ambiente

    print(f"Ambiente adicionado: {ambiente}")
    return normalize(conversa.overlay(som_ambiente))


def repetir_audio(audio, duracao_ms):
    if len(audio) == 0 or duracao_ms <= 0:
        return AudioSegment.empty()
    repeticoes = (duracao_ms // len(audio)) + 1
    return (audio * repeticoes)[:duracao_ms]


def adicionar_intro(conversa, intervalos_narrador):
    caminho_intro = "dialogos/Business/intro/1.mp3"
    if not os.path.isfile(caminho_intro):
        print(f"Arquivo de m\u00fasica n\u00e3o encontrado: {caminho_intro}")
        return conversa

    intro = AudioSegment.from_mp3(caminho_intro)
    volume_intro = -15
    fade_out_intro = 800  # Fade out da intro

    if intervalos_narrador:
        _, fim_primeira_fala = intervalos_narrador[0]
        duracao_intro = max(0, min(len(conversa), fim_primeira_fala))
        if duracao_intro:
            intro = repetir_audio(intro, duracao_intro)
            intro = (intro + volume_intro).fade_out(min(fade_out_intro, len(intro)))
            conversa = conversa.overlay(intro, position=0)

    caminho_musica = "dialogos/Business/musicas/1.mp3"
    volume_musica = -4
    fade_out_musica_ms = 5_000

    if os.path.isfile(caminho_musica):
        musica_fundo = AudioSegment.from_mp3(caminho_musica)
        inicio_fundo = fim_primeira_fala if intervalos_narrador else 0
        duracao_fundo = max(0, len(conversa) - inicio_fundo)
        if duracao_fundo:
            faixa_fundo = repetir_audio(musica_fundo, duracao_fundo)
            faixa_fundo = (faixa_fundo + volume_musica).fade_out(
                min(fade_out_musica_ms, duracao_fundo)
            )
            conversa = conversa.overlay(faixa_fundo, position=inicio_fundo)
    else:
        print(f"Arquivo de m\u00fasica de fundo n\u00e3o encontrado: {caminho_musica}")

    DURACAO_CONCLUSAO_MS = 8_000  # M\u00fasica sobre os \u00faltimos 10 segundos
    fade_in_final_ms = 800

    duracao_conclusao = min(DURACAO_CONCLUSAO_MS, len(conversa), len(intro))

    if duracao_conclusao:
        conclusao = normalize(intro[-duracao_conclusao:])
        conclusao = (conclusao + volume_intro).fade_in(
            min(fade_in_final_ms, len(conclusao))
        )
        conversa += conclusao
    print("Músicas adicionadas.")
    return normalize(conversa)


def caminho_audio_fala(numero, personagem, texto):
    identificador = hashlib.sha256(texto.encode("utf-8")).hexdigest()[:12]
    personagem_arquivo = re.sub(r"[^A-Za-z0-9_-]", "_", personagem)
    nome = f"fala_{numero:03d}_{personagem_arquivo}_{identificador}.mp3"
    return os.path.join(CAMINHO, "audios", "falas", nome)


INTERVALO_INTENSIDADE_MS = 40


def analisar_intensidade(audio, intervalo_ms=INTERVALO_INTENSIDADE_MS):
    """Retorna o envelope RMS da fala em níveis normalizados entre 0 e 1."""
    niveis_dbfs = []
    for inicio in range(0, len(audio), intervalo_ms):
        trecho = audio[inicio : inicio + intervalo_ms]
        niveis_dbfs.append(trecho.dBFS)
    niveis_voz = [nivel for nivel in niveis_dbfs if nivel != float("-inf")]
    if not niveis_voz:
        return [0.0] * len(niveis_dbfs)
    pico_dbfs = max(niveis_voz)
    return [
        (
            0.0
            if nivel == float("-inf")
            else max(0.0, min(1.0, (nivel - pico_dbfs + 32) / 32))
        )
        for nivel in niveis_dbfs
    ]


def carregar_marcadores_dialogo():
    """Reconstrói os pontos de entrada das falas a partir dos áudios já salvos."""
    caminho_dialogo = os.path.join(CAMINHO, "dialogo_en.txt")
    try:
        with open(caminho_dialogo, "r", encoding="utf-8") as arquivo:
            conteudo = arquivo.read()
    except OSError:
        return []

    blocos = re.split(r"(?m)(?=^\[[^\]\r\n]+\][ \t]*$)", conteudo)
    blocos = [bloco for bloco in blocos if bloco.strip()]
    if blocos:
        blocos.pop(0)  # A primeira linha de identificação contém o ambiente.

    marcadores = []
    cursor = 5_000  # Silêncio inserido antes da primeira fala.
    personagem_anterior = None
    for numero, bloco in enumerate(blocos, start=1):
        try:
            personagem, texto = bloco[1:].split("]", 1)
        except ValueError:
            return []
        personagem = personagem.strip()
        texto = " ".join(texto.split())
        caminho_fala = caminho_audio_fala(numero, personagem, texto)
        if not os.path.isfile(caminho_fala):
            return []
        if personagem_anterior is not None:
            cursor += 300 if personagem == personagem_anterior else 700
        audio_fala = AudioSegment.from_mp3(caminho_fala)
        marcadores.append(
            {
                "tempo": cursor / 1000,
                "fim": (cursor + len(audio_fala)) / 1000,
                "personagem": personagem,
                "intensidade": analisar_intensidade(audio_fala),
                "intervalo_intensidade_ms": INTERVALO_INTENSIDADE_MS,
                "visemas": sequencia_visemas(texto, len(audio_fala)),
            }
        )
        marcadores[-1]["texto"] = texto
        cursor += len(audio_fala)
        personagem_anterior = personagem
    return marcadores


def formatar_tempo_srt(segundos):
    total_ms = max(0, round(segundos * 1000))
    horas, restante = divmod(total_ms, 3_600_000)
    minutos, restante = divmod(restante, 60_000)
    segundos, milissegundos = divmod(restante, 1000)
    return f"{horas:02d}:{minutos:02d}:{segundos:02d},{milissegundos:03d}"


def quebrar_legendas_por_pontuacao(legendas):
    resultado = []
    for legenda in legendas:
        partes = [
            parte.strip()
            for parte in re.findall(r".+?(?:[.!?;:,]+(?=\s|$)|$)", legenda["texto"])
            if parte.strip()
        ]
        if len(partes) <= 1:
            resultado.append(legenda)
            continue

        duracao = legenda["fim"] - legenda["tempo"]
        pausas = []
        for parte in partes[:-1]:
            if re.search(r"[.!?]+[\"')\]]*$", parte):
                pausas.append(0.18)
            elif re.search(r"[;:]$", parte):
                pausas.append(0.12)
            else:
                pausas.append(0.08)

        pausa_total = min(sum(pausas), max(0, duracao - 0.08 * len(partes)))
        fator_pausa = pausa_total / sum(pausas) if sum(pausas) else 0
        pausas = [pausa * fator_pausa for pausa in pausas]
        duracao_fala = max(0, duracao - sum(pausas))

        def peso_fala(parte):
            palavras = re.findall(r"[A-Za-z0-9']+", parte)
            return sum(
                max(1, len(re.findall(r"[aeiouy]+", palavra.lower())))
                for palavra in palavras
            )

        pesos = [peso_fala(parte) for parte in partes]
        peso_total = sum(pesos) or len(partes)
        cursor = legenda["tempo"]
        for indice, parte in enumerate(partes):
            peso = pesos[indice] or 1
            fim_fala = cursor + duracao_fala * peso / peso_total
            fim = fim_fala + (pausas[indice] if indice < len(pausas) else 0)
            if indice == len(partes) - 1:
                fim = legenda["fim"]
            resultado.append(
                {
                    "tempo": cursor,
                    "fim": fim,
                    "personagem": legenda["personagem"],
                    "texto": parte,
                }
            )
            cursor = fim
    return resultado


def exportar_legendas_se_ausente(caminho_audio, legendas):
    caminho_srt = os.path.splitext(caminho_audio)[0] + ".srt"
    if os.path.isfile(caminho_srt) or not legendas:
        return
    with open(caminho_srt, "w", encoding="utf-8-sig", newline="\n") as arquivo:
        for indice, legenda in enumerate(legendas, start=1):
            arquivo.write(
                f"{indice}\n"
                f"{formatar_tempo_srt(legenda['tempo'])} --> "
                f"{formatar_tempo_srt(legenda['fim'])}\n"
                f"[{legenda['personagem']}] {legenda['texto']}\n\n"
            )
    print(f"Legendas criadas")


async def main(player):
    caminho_final = os.path.join(CAMINHO, "audios", "conversa_completa.mp3")
    if os.path.isfile(caminho_final):
        player.atualizar_geracao(95, "Audio existente; preparando o player...")
        marcadores_existentes = carregar_marcadores_dialogo()
        legendas_existentes = quebrar_legendas_por_pontuacao(marcadores_existentes)
        exportar_legendas_se_ausente(caminho_final, legendas_existentes)
        duracao_ms = len(AudioSegment.from_mp3(caminho_final))
        player.carregar_audio(
            caminho_final,
            marcadores=marcadores_existentes,
            legendas=legendas_existentes,
            duracao_ms=duracao_ms,
        )
        return

    with open(f"{CAMINHO}dialogo_en.txt", "r", encoding="utf-8") as arquivo:
        conteudo = arquivo.read()

    blocos = re.split(r"(?m)(?=^\[[^\]\r\n]+\][ \t]*$)", conteudo)
    blocos = [bloco for bloco in blocos if bloco.strip()]
    if not blocos:
        player.falha_geracao("O roteiro esta vazio.")
        return

    ambiente = blocos.pop(0)[1:].split("]", 1)[0].strip()
    personagens_encontrados = validar_dialogo(blocos)
    if not personagens_encontrados:
        player.falha_geracao("O roteiro tem erros e nao pode ser gerado.")
        return

    falas = []
    for numero, bloco in enumerate(blocos, start=1):
        personagem, texto = bloco[1:].split("]", 1)
        personagem = personagem.strip()
        texto = " ".join(texto.split())
        caminho_fala = caminho_audio_fala(numero, personagem, texto)
        falas.append((numero, personagem, texto, caminho_fala))

    os.makedirs(os.path.join(CAMINHO, "audios", "falas"), exist_ok=True)
    player.atualizar_geracao(5, "Preparando as falas...")
    falas_pendentes = [fala for fala in falas if not os.path.isfile(fala[3])]
    personagens_pendentes = list(dict.fromkeys(fala[1] for fala in falas_pendentes))
    vozes_escolhidas = {}

    if personagens_pendentes:
        player.atualizar_geracao(8, "Carregando vozes...")
        vozes_disponiveis, sotaques = await carregar_vozes()
        diferenca_minima = 10

        for personagem in personagens_pendentes:
            sexo = PERSONAGENS[personagem]
            if personagem == "Narrador":
                if VOZ_NARRADOR not in vozes_disponiveis["en-US"]["Male"]:
                    print(f"Voz fixa do narrador indisponível: {VOZ_NARRADOR}")
                    player.falha_geracao("Voz do narrador indisponivel.")
                    return
                vozes_escolhidas[personagem] = {
                    "voz": VOZ_NARRADOR,
                    "sotaque": "en-US",
                    "tom": 0,
                }
                continue

            opcoes_validas = []
            for locale in sotaques:
                for voz_candidata in vozes_disponiveis[locale][sexo]:
                    if voz_candidata == VOZ_NARRADOR:
                        continue
                    tons_utilizados = [
                        dados["tom"]
                        for dados in vozes_escolhidas.values()
                        if dados["voz"] == voz_candidata
                        and dados.get("sotaque") == locale
                    ]
                    tons_validos = [
                        tom
                        for tom in range(-20, 36)
                        if all(
                            abs(tom - anterior) >= diferenca_minima
                            for anterior in tons_utilizados
                        )
                    ]
                    if tons_validos:
                        opcoes_validas.append((locale, voz_candidata, tons_validos))

            if not opcoes_validas:
                player.falha_geracao(f"Sem voz disponivel para {personagem}.")
                return

            sotaque, voz, tons_validos = random.choice(opcoes_validas)
            tom = random.choice(tons_validos)
            vozes_escolhidas[personagem] = {
                "voz": voz,
                "sotaque": sotaque,
                "tom": tom,
            }
            print(f"Personagem: {personagem}, Voz: {voz}, Tom: {tom:+d}Hz")

    conversa = AudioSegment.empty()
    intervalos_sem_ambiente = []
    marcadores = []
    personagem_anterior = None
    inicio_ambiente_ms = None

    for numero, personagem, texto, caminho_fala in falas:
        percentual_inicio = 10 + (numero - 1) / max(1, len(falas)) * 68
        player.atualizar_geracao(
            percentual_inicio, f"Gerando fala {numero}/{len(falas)}: {personagem}"
        )
        if os.path.isfile(caminho_fala):
            audio = AudioSegment.from_mp3(caminho_fala)
            print(f"Reutilizado: {numero} / {len(falas)} ({personagem})")

        else:
            dados_voz = vozes_escolhidas.get(personagem)
            if not dados_voz:
                player.falha_geracao(f"Sem voz disponivel para {personagem}.")
                return
            audio = await gerar_audio(
                texto,
                dados_voz["voz"],
                tom=dados_voz["tom"],
            )
            audio.export(caminho_fala, format="mp3", bitrate="192k")
            print(f"Gerado e salvo: {numero} / {len(falas)} ({personagem})")

        audio = compress_dynamic_range(
            audio,
            threshold=VOZ_COMPRESSOR_THRESHOLD_DBFS,
            ratio=VOZ_COMPRESSOR_RATIO,
            attack=VOZ_COMPRESSOR_ATTACK_MS,
            release=VOZ_COMPRESSOR_RELEASE_MS,
        )
        audio = normalize(audio)

        if personagem_anterior is not None:
            pausa = 300 if personagem == personagem_anterior else 700
            conversa += AudioSegment.silent(duration=pausa)

        inicio_fala = len(conversa)
        conversa += audio
        marcadores.append(
            {
                "tempo": inicio_fala / 1000,
                "fim": len(conversa) / 1000,
                "personagem": personagem,
                "texto": texto,
                "intensidade": analisar_intensidade(audio),
                "intervalo_intensidade_ms": INTERVALO_INTENSIDADE_MS,
                "visemas": sequencia_visemas(texto, len(audio)),
            }
        )
        if personagem == "Narrador":
            intervalos_sem_ambiente.append((inicio_fala, len(conversa)))
        elif inicio_ambiente_ms is None:
            inicio_ambiente_ms = inicio_fala
        personagem_anterior = personagem
        percentual = 10 + numero / max(1, len(falas)) * 68
        player.atualizar_geracao(
            percentual, f"Gerando fala {numero}/{len(falas)}: {personagem}"
        )

    atraso_narracao_ms = 5_000  # Espera entre o início da intro e a primeira fala
    if atraso_narracao_ms > 0 and len(conversa):
        silencio_inicial = (
            AudioSegment.silent(
                duration=atraso_narracao_ms,
                frame_rate=conversa.frame_rate,
            )
            .set_channels(conversa.channels)
            .set_sample_width(conversa.sample_width)
        )
        conversa = silencio_inicial + conversa
        intervalos_sem_ambiente = [
            (inicio + atraso_narracao_ms, fim + atraso_narracao_ms)
            for inicio, fim in intervalos_sem_ambiente
        ]
        if inicio_ambiente_ms is not None:
            inicio_ambiente_ms += atraso_narracao_ms
        for marcador in marcadores:
            marcador["tempo"] += atraso_narracao_ms / 1000
            marcador["fim"] += atraso_narracao_ms / 1000

    player.atualizar_geracao(82, "Finalizando a conversa...")
    conversa_completa = adicionar_ambiente(
        conversa,
        ambiente=ambiente,
        intervalos_sem_ambiente=intervalos_sem_ambiente,
        inicio_ambiente_ms=(
            inicio_ambiente_ms if inicio_ambiente_ms is not None else len(conversa)
        ),
    )
    conversa_completa = adicionar_intro(
        conversa_completa, intervalos_narrador=intervalos_sem_ambiente
    )
    montar_conversa(conversa_completa)
    legendas = quebrar_legendas_por_pontuacao(marcadores)
    exportar_legendas_se_ausente(caminho_final, legendas)
    player.carregar_audio(
        caminho_final,
        marcadores=marcadores,
        legendas=legendas,
        duracao_ms=len(conversa_completa),
    )


def executar_geracao(player):
    try:
        asyncio.run(main(player))
    except Exception as erro:
        print(f"Falha na geracao: {erro}")
        player.falha_geracao(f"Falha na geracao: {erro}")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    player = Player(gerador=executar_geracao)
    tela_principal = app.primaryScreen()
    player.setScreen(tela_principal)
    area = tela_principal.availableGeometry()
    player.move(area.center() - player.rect().center())
    player.showMaximized()
    app.exec()
