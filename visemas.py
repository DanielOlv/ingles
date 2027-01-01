"""Mapeamento aproximado de texto para os 12 visemas do avatar."""
import unicodedata

_NASAL = "\u00c3"
_DIGRAFOS = {
    "TH": "TH", "SH": "S", "CH": "S", "ZH": "S", "PH": "F",
    "WH": "U", "QU": "U", "NG": _NASAL, "NH": _NASAL, "EE": "I",
    "EA": "I", "OO": "U", "OU": "U", "OW": "U", "AI": "A",
    "AY": "A", "OA": "O", "OI": "O", "OY": "O", "ER": "E",
    "IR": "E", "UR": "E", "RL": "L",
}
_SIMPLES = {
    "A": "A", "E": "E", "I": "I", "Y": "I", "O": "O", "U": "U",
    "W": "U", "Q": "U", "F": "F", "V": "F", "L": "L", "N": "L",
    "D": "L", "T": "L", "R": "L", "S": "S", "Z": "S", "C": "S",
    "B": "M", "P": "M", "M": "M", "G": _NASAL, "J": "S", "K": "S",
}


def _sem_acentos(letra):
    decomposicao = unicodedata.normalize("NFD", letra)
    if "\u0303" in decomposicao:
        return _NASAL
    return decomposicao[0] if decomposicao else letra


def sequencia_visemas(texto, duracao_ms):
    """Retorna segmentos [in?cio_ms, fim_ms, visema] dentro da fala."""
    texto = texto.upper().replace("\u2019", "'")
    eventos = []
    i = 0
    while i < len(texto):
        par = texto[i:i + 2]
        if par in _DIGRAFOS:
            eventos.append((_DIGRAFOS[par], False))
            i += 2
            continue
        c = texto[i]
        if c.isspace():
            if eventos and eventos[-1][0] is not None:
                eventos.append((None, True))
        elif c in ",.;:!?\u2026-\u2014":
            if eventos and eventos[-1][0] is not None:
                eventos.append((None, True))
        elif c.isalpha():
            eventos.append((_SIMPLES.get(_sem_acentos(c), _NASAL), False))
        i += 1

    while eventos and eventos[-1][0] is None:
        eventos.pop()
    fonemas = [(visema, peso) for visema, pausa in eventos if not pausa
               for peso in [1.35 if visema in ("A", "E", "I", "O", "U", _NASAL) else 0.8]]
    if not fonemas or duracao_ms <= 0:
        return []

    quantidade_pausas = sum(pausa for _, pausa in eventos)
    pausa_total = min(float(duracao_ms) * 0.18, quantidade_pausas * 85.0)
    pausa_individual = pausa_total / quantidade_pausas if quantidade_pausas else 0.0
    tempo_fala = max(0.0, float(duracao_ms) - pausa_total)
    peso_total = sum(peso for _, peso in fonemas)
    tempo = 0.0
    indice_fonema = 0
    resultado = []
    for visema, pausa in eventos:
        if pausa:
            tempo = min(float(duracao_ms), tempo + pausa_individual)
            continue
        peso = fonemas[indice_fonema][1]
        indice_fonema += 1
        fim = min(float(duracao_ms), tempo + tempo_fala * peso / peso_total)
        if fim > tempo:
            resultado.append((round(tempo), round(fim), visema))
        tempo = fim
    return resultado


def visema_no_tempo(marcador, tempo_s):
    relativo = (tempo_s - marcador["tempo"]) * 1000
    duracao = max(0.0, (marcador.get("fim", marcador["tempo"]) - marcador["tempo"]) * 1000)
    if relativo < 0 or relativo >= duracao:
        return "repouso"
    for inicio, fim, visema in marcador.get("visemas", ()):
        if inicio <= relativo < min(fim, duracao):
            return visema
    return "repouso"
