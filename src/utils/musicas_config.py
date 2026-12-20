import unicodedata

CAMPOS_POR_TIPO_EVENTO = {
    "Casamento": [
        {"chave": "entrada_noivo", "rotulo": "Entrada do Noivo"},
        {"chave": "entrada_pais", "rotulo": "Entrada dos Pais"},
        {"chave": "entrada_padrinhos", "rotulo": "Entrada dos Padrinhos"},
        {"chave": "entrada_daminhas", "rotulo": "Entrada das Daminhas / Pajens"},
        {"chave": "entrada_noiva", "rotulo": "Entrada da Noiva"},
        {"chave": "entrada_aliancas", "rotulo": "Entrada das Alianças"},
        {"chave": "cumprimentos", "rotulo": "Cumprimentos / Assinaturas"},
        {"chave": "saida_noivos", "rotulo": "Saída dos Noivos"},
        {"chave": "entrada_festa", "rotulo": "Entrada dos Noivos na Festa"},
        {"chave": "valsa", "rotulo": "Valsa / Primeira Dança"},
        {"chave": "jogar_buque", "rotulo": "Hora do Buquê"},
    ],
    "15 Anos": [
        {"chave": "entrada_pais", "rotulo": "Entrada dos Pais"},
        {"chave": "entrada_amigos", "rotulo": "Entrada dos Amigos / Casais"},
        {"chave": "entrada_debutante", "rotulo": "Entrada da Debutante"},
        {"chave": "valsa_pai", "rotulo": "Valsa com o Pai"},
        {"chave": "valsa_principe", "rotulo": "Valsa com o Príncipe / 15 Casais"},
        {"chave": "troca_vestido", "rotulo": "Entrada após Troca de Vestido"},
        {"chave": "parabens", "rotulo": "Hora do Parabéns / Bolo"},
        {"chave": "abertura_pista", "rotulo": "Abertura da Pista / Dança Coreografada"},
    ],
    "Aniversário": [
        {"chave": "recepcao", "rotulo": "Música de Recepção / Ambiente"},
        {"chave": "entrada_aniversariante", "rotulo": "Entrada do(a) Aniversariante"},
        {"chave": "retrospectiva", "rotulo": "Música da Retrospectiva"},
        {"chave": "parabens", "rotulo": "Hora do Parabéns"},
        {"chave": "abertura_pista", "rotulo": "Abertura da Pista de Dança"},
    ],
    "Formatura": [
        {"chave": "entrada_familia", "rotulo": "Entrada dos Pais / Família"},
        {"chave": "entrada_formando", "rotulo": "Entrada do(a) Formando(a)"},
        {"chave": "valsa", "rotulo": "Valsa da Formatura"},
        {"chave": "brinde", "rotulo": "Música do Brinde / Homenagem"},
        {"chave": "abertura_pista", "rotulo": "Abertura da Pista"},
    ],
    "Padrão": [
        {"chave": "entrada_pais", "rotulo": "Entrada dos Pais / Família"},
        {"chave": "entrada_principal", "rotulo": "Entrada Principal"},
        {"chave": "homenagem", "rotulo": "Momento Especial / Homenagem"},
        {"chave": "valsa", "rotulo": "Valsa / Dança Especial (se houver)"},
        {"chave": "abertura_pista", "rotulo": "Abertura da Pista"},
    ],
}

ESTILOS_BOATE = [
    "Sertanejo",
    "Funk",
    "Pagode",
    "Pop",
    "Eletrônica",
    "Axé",
    "Forró",
    "Rock",
    "Flashback 80/90",
    "MPB",
    "Reggaeton",
    "Gospel",
]

_ROTULOS_LEGADOS = {
    "entrada_pais": "Entrada dos Pais",
    "entrada_padrinhos": "Entrada dos Padrinhos",
    "entrada_principal": "Entrada Principal",
    "valse": "Valsa",
}


def _normalizar_texto(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii")
    return sem_acento.strip().lower()


def obter_campos_por_tipo(tipo_nome: str) -> list:
    """Retorna a lista de campos de entrada conforme o tipo do evento (com fallback Padrão)."""
    norm = _normalizar_texto(tipo_nome)
    for chave_tipo, campos in CAMPOS_POR_TIPO_EVENTO.items():
        if chave_tipo == "Padrão":
            continue
        if _normalizar_texto(chave_tipo) == norm:
            return campos

    if "casamento" in norm:
        return CAMPOS_POR_TIPO_EVENTO["Casamento"]
    if "15" in norm or "debutante" in norm:
        return CAMPOS_POR_TIPO_EVENTO["15 Anos"]
    if "aniversario" in norm or "infantil" in norm:
        return CAMPOS_POR_TIPO_EVENTO["Aniversário"]
    if "formatura" in norm:
        return CAMPOS_POR_TIPO_EVENTO["Formatura"]

    return CAMPOS_POR_TIPO_EVENTO["Padrão"]


def obter_rotulo_campo(chave: str, tipo_nome: str = "") -> str:
    """Resolve o rótulo legível de uma chave de entrada (incluindo chaves antigas)."""
    for campo in obter_campos_por_tipo(tipo_nome):
        if campo["chave"] == chave:
            return campo["rotulo"]

    for campos in CAMPOS_POR_TIPO_EVENTO.values():
        for campo in campos:
            if campo["chave"] == chave:
                return campo["rotulo"]

    if chave in _ROTULOS_LEGADOS:
        return _ROTULOS_LEGADOS[chave]

    return chave.replace("_", " ").capitalize()


def normalizar_respostas(respostas_raw: dict, tipo_nome: str = "") -> dict:
    """Normaliza tanto o formato novo quanto registros antigos de respostas_json."""
    if not isinstance(respostas_raw, dict):
        respostas_raw = {}

    entradas = {}
    if isinstance(respostas_raw.get("entradas"), dict):
        entradas.update({k: str(v) for k, v in respostas_raw["entradas"].items() if v is not None})
    else:
        # Compatibilidade com formato antigo
        mapa_legado = {
            "entrada_pais": "entrada_pais",
            "entrada_padrinhos": "entrada_padrinhos",
            "entrada_principal": "entrada_noiva" if "casamento" in _normalizar_texto(tipo_nome) else "entrada_principal",
            "valse": "valsa",
        }
        for chave_antiga, chave_nova in mapa_legado.items():
            val = respostas_raw.get(chave_antiga)
            if val:
                entradas[chave_nova] = str(val)

    estilos_obrig = respostas_raw.get("boate_estilos_obrigatorios")
    if not isinstance(estilos_obrig, list):
        estilos_obrig = []

    estilos_proib = respostas_raw.get("boate_estilos_proibidos")
    if not isinstance(estilos_proib, list):
        estilos_proib = []

    musicas_obrig = respostas_raw.get("boate_musicas_obrigatorias")
    if musicas_obrig is None:
        musicas_obrig = respostas_raw.get("boate_obrigatorias", "")

    musicas_proib = respostas_raw.get("boate_musicas_proibidas")
    if musicas_proib is None:
        musicas_proib = respostas_raw.get("boate_proibidas", "")

    return {
        "entradas": entradas,
        "boate_estilos_obrigatorios": [str(x) for x in estilos_obrig],
        "boate_musicas_obrigatorias": str(musicas_obrig or ""),
        "boate_estilos_proibidos": [str(x) for x in estilos_proib],
        "boate_musicas_proibidas": str(musicas_proib or ""),
    }
