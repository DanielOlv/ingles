import asyncio
import hashlib
import json
import os
import re
from pydub import AudioSegment
from PySide6.QtWidgets import QApplication
import geracao_audio
from geracao_audio import (
    CAMINHO,
    PERSONAGENS,
    caminho_audio_fala,
    carregar_marcadores_dialogo,
    gerar_conversa_audio,
)
from player import Player


def assinatura_cache(conteudo_roteiro):
    with open(geracao_audio.__file__, "rb") as arquivo:
        codigo_audio = arquivo.read()

    configuracoes = {
        "roteiro": conteudo_roteiro,
        "codigo_audio": hashlib.sha256(codigo_audio).hexdigest(),
        "personagens": PERSONAGENS,
        "voz_narrador": geracao_audio.VOZ_NARRADOR,
        "ambientes": geracao_audio.AMBIENTES,
        "compressor_threshold_dbfs": geracao_audio.VOZ_COMPRESSOR_THRESHOLD_DBFS,
        "compressor_ratio": geracao_audio.VOZ_COMPRESSOR_RATIO,
        "compressor_attack_ms": geracao_audio.VOZ_COMPRESSOR_ATTACK_MS,
        "compressor_release_ms": geracao_audio.VOZ_COMPRESSOR_RELEASE_MS,
        "intervalo_intensidade_ms": geracao_audio.INTERVALO_INTENSIDADE_MS,
        "atraso_narracao_ms": geracao_audio.ATRASO_NARRACAO_MS,
    }
    conteudo = json.dumps(
        configuracoes,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(conteudo.encode("utf-8")).hexdigest()


def caminho_metadados_cache(caminho_audio):
    return os.path.splitext(caminho_audio)[0] + ".cache.json"


def cache_esta_valido(caminho_audio, assinatura):
    caminho_metadados = caminho_metadados_cache(caminho_audio)
    try:
        with open(caminho_metadados, "r", encoding="utf-8") as arquivo:
            metadados = json.load(arquivo)
    except (OSError, ValueError):
        return False
    return metadados.get("assinatura") == assinatura


def salvar_metadados_cache(caminho_audio, assinatura):
    caminho_metadados = caminho_metadados_cache(caminho_audio)
    with open(caminho_metadados, "w", encoding="utf-8") as arquivo:
        json.dump({"assinatura": assinatura}, arquivo, ensure_ascii=False)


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
    with open(f"{CAMINHO}dialogo_en.txt", "r", encoding="utf-8") as arquivo:
        conteudo = arquivo.read()

    assinatura = assinatura_cache(conteudo)
    if os.path.isfile(caminho_final) and cache_esta_valido(caminho_final, assinatura):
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

    if os.path.isfile(caminho_final):
        os.remove(caminho_final)
    caminho_srt = os.path.splitext(caminho_final)[0] + ".srt"
    if os.path.isfile(caminho_srt):
        os.remove(caminho_srt)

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

    await gerar_conversa_audio(
        falas,
        ambiente,
        player,
        quebrar_legendas_por_pontuacao,
        exportar_legendas_se_ausente,
        forcar_regeneracao=True,
    )
    if os.path.isfile(caminho_final):
        salvar_metadados_cache(caminho_final, assinatura)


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
