"""Mapeamento aproximado de texto para os 12 visemas do avatar."""
import re
import unicodedata


_DIGRAFOS = {
    "TH": "TH", "SH": "S", "CH": "S", "ZH": "S", "PH": "F",
    "WH": "U", "QU": "U", "NG": "Ã", "NH": "Ã", "EE": "I",
    "EA": "I", "OO": "U", "OU": "U", "OW": "U", "AI": "A",
    "AY": "A", "OA": "O", "OI": "O", "OY": "O", "ER": "E",
    "IR": "E", "UR": "E", "RL": "L",
}
_SIMPLES = {
    "A": "A", "E": "E", "I": "I", "Y": "I", "O": "O", "U": "U",
    "W": "U", "Q": "U", "F": "F", "V": "F", "L": "L", "N": "L",
    "D": "L", "T": "L", "R": "L", "S": "S", "Z": "S", "C": "S",
    "B": "M", "P": "M", "M": "M", "G": "Ã", "J": "S", "K": "S",
}


def _sem_acentos(letra):
    decomposicao = unicodedata.normalize("NFD", letra)
    if any(unicodedata.category(c) == "Mn" for c in decomposicao):
        return "Ã"
    return letra


def sequencia_visemas(texto, duracao_ms):
    """Retorna segmentos [início_ms, fim_ms, visema] distribuídos pela fala."""
    texto = texto.upper().replace("’", "'")
    tokens = []
    i = 0
    while i < len(texto):
        par = texto[i:i + 2]
        if par in _DIGRAFOS:
            tokens.append(_DIGRAFOS[par])
            i += 2
            continue
        c = texto[i]
        if c.isspace() or c in ",.;:!?…-—":
            tokens.append(None)
        elif c.isalpha():
            tokens.append(_SIMPLES.get(_sem_acentos(c), "Ã"))
        i += 1
    if not tokens or duracao_ms <= 0:
        return []

    # Vogais recebem mais tempo que consoantes; pontuação reserva uma pausa curta.
    pesos = [0.16 if t is None else (1.35 if t in ("A", "E", "I", "O", "U", "Ã") else 0.8) for t in tokens]
    pausa = min(duracao_ms * 0.18, sum(85 for t in tokens if t is None))
    soma = sum(pesos)
    tempo = 0.0
    resultado = []
    fala = max(0.0, duracao_ms - pausa)
    for token, peso in zip(tokens, pesos):
        trecho = fala * peso / soma
        if token is not None and trecho > 0:
            resultado.append((round(tempo), round(tempo + trecho), token))
        tempo += trecho + (85 if token is None and pausa else 0)
    return resultado


def visema_no_tempo(marcador, tempo_s):
    relativo = (tempo_s - marcador["tempo"]) * 1000
    for inicio, fim, visema in marcador.get("visemas", ()):
        if inicio <= relativo < fim:
            return visema
    return "repouso"
