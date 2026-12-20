import os
import tempfile
import urllib.request
from fpdf import FPDF
from datetime import datetime, timedelta
import por_extenso
from src.utils.musicas_config import (
    normalizar_respostas,
    obter_campos_por_tipo,
    obter_rotulo_campo,
)

class PDFGenerator:
    @staticmethod
    def _valor_por_extenso_fallback(valor: float) -> str:
        """Converte valor em reais para extenso em Python puro (fallback)."""
        unidades = ["", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove"]
        especiais = ["dez", "onze", "doze", "treze", "quatorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove"]
        dezenas = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]
        centenas = ["", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos", "setecentos", "oitocentos", "novecentos"]

        def ate_999(n: int) -> str:
            if n == 0:
                return ""
            if n == 100:
                return "cem"
            partes = []
            c, resto = divmod(n, 100)
            if c:
                partes.append(centenas[c])
            if 10 <= resto <= 19:
                partes.append(especiais[resto - 10])
            else:
                d, u = divmod(resto, 10)
                if d:
                    partes.append(dezenas[d])
                if u:
                    partes.append(unidades[u])
            return " e ".join(partes)

        def inteiro_extenso(n: int) -> str:
            if n == 0:
                return "zero"
            partes = []
            milhoes, resto = divmod(n, 1_000_000)
            milhares, resto = divmod(resto, 1_000)
            if milhoes:
                partes.append(f"{ate_999(milhoes)} {'milhão' if milhoes == 1 else 'milhões'}")
            if milhares:
                partes.append("mil" if milhares == 1 else f"{ate_999(milhares)} mil")
            if resto:
                partes.append(ate_999(resto))
            if len(partes) > 1 and (resto < 100 or resto % 100 == 0):
                return ", ".join(partes[:-1]) + " e " + partes[-1]
            return " e ".join(partes) if len(partes) == 2 and resto < 100 else ", ".join(partes)

        total_centavos = int(round(abs(float(valor or 0.0)) * 100))
        reais, centavos = divmod(total_centavos, 100)

        trechos = []
        if reais > 0 or centavos == 0:
            sufixo_r = "real" if reais == 1 else "reais"
            trechos.append(f"{inteiro_extenso(reais)} {sufixo_r}")
        if centavos > 0:
            sufixo_c = "centavo" if centavos == 1 else "centavos"
            trechos.append(f"{inteiro_extenso(centavos)} {sufixo_c}")

        resultado = " e ".join(trechos)
        return resultado[0].upper() + resultado[1:] if resultado else "Zero reais"

    @staticmethod
    def gerar_roteiro_pdf(evento, respostas, output_path="roteiro_musicas.pdf"):
        tipo_nome = evento.get("tipo_nome") or "Evento"
        cliente_nome = evento.get("cliente_nome") or "Cliente"
        dados = normalizar_respostas(respostas, tipo_nome)

        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 20)
        pdf.cell(0, 10, "Lu Art' Fest - Roteiro Musical", ln=True, align='C')
        pdf.ln(5)

        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, f"Evento: {tipo_nome}", ln=True)
        pdf.set_font("Helvetica", "", 12)
        pdf.cell(0, 8, f"Cliente: {cliente_nome}", ln=True)

        data_str = evento['data_evento'][:10] if evento.get('data_evento') else "Sem data"
        pdf.cell(0, 8, f"Data: {data_str}", ln=True)
        pdf.ln(8)

        # --- MÚSICAS DE ENTRADA ---
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_fill_color(240, 240, 240)
        pdf.cell(0, 10, " Músicas de Entrada ", ln=True, fill=True)
        pdf.ln(2)

        entradas = dados.get("entradas") or {}
        campos_tipo = obter_campos_por_tipo(tipo_nome)
        ordem_chaves = [c["chave"] for c in campos_tipo]
        chaves_extras = [k for k in entradas.keys() if k not in ordem_chaves]

        alguma_entrada = False
        for chave in ordem_chaves + chaves_extras:
            valor = (entradas.get(chave) or "").strip()
            if valor:
                alguma_entrada = True
                rotulo = obter_rotulo_campo(chave, tipo_nome)
                pdf.set_x(pdf.l_margin)
                pdf.set_font("Helvetica", "B", 11)
                pdf.multi_cell(pdf.epw, 6, f"{rotulo}:", new_x="LMARGIN", new_y="NEXT")
                pdf.set_x(pdf.l_margin)
                pdf.set_font("Helvetica", "", 11)
                pdf.multi_cell(pdf.epw, 6, f"  {valor}", new_x="LMARGIN", new_y="NEXT")
                pdf.ln(1)

        if not alguma_entrada:
            pdf.set_font("Helvetica", "I", 11)
            pdf.cell(0, 7, "Nenhuma música de entrada informada.", ln=True)

        # --- PREFERÊNCIAS DA BOATE ---
        pdf.ln(5)
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_fill_color(240, 240, 240)
        pdf.cell(0, 10, " Músicas da Boate ", ln=True, fill=True)
        pdf.ln(2)

        estilos_obrig = dados.get("boate_estilos_obrigatorios") or []
        musicas_obrig = (dados.get("boate_musicas_obrigatorias") or "").strip()
        estilos_proib = dados.get("boate_estilos_proibidos") or []
        musicas_proib = (dados.get("boate_musicas_proibidas") or "").strip()

        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Estilos Obrigatórios:", ln=True)
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "", 11)
        pdf.multi_cell(pdf.epw, 6, ", ".join(estilos_obrig) if estilos_obrig else "Nenhum estilo selecionado", new_x="LMARGIN", new_y="NEXT")

        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Músicas Específicas Obrigatórias:", ln=True)
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "", 11)
        pdf.multi_cell(pdf.epw, 6, musicas_obrig if musicas_obrig else "Nenhuma", new_x="LMARGIN", new_y="NEXT")

        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Estilos Proibidos:", ln=True)
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "", 11)
        pdf.multi_cell(pdf.epw, 6, ", ".join(estilos_proib) if estilos_proib else "Nenhum estilo selecionado", new_x="LMARGIN", new_y="NEXT")

        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Músicas Específicas Proibidas:", ln=True)
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "", 11)
        pdf.multi_cell(pdf.epw, 6, musicas_proib if musicas_proib else "Nenhuma", new_x="LMARGIN", new_y="NEXT")

        pdf.output(output_path)
        return output_path

    @staticmethod
    def gerar_contrato_pdf(evento, cliente, itens, output_path="contrato.pdf"):
        pdf = FPDF()
        pdf.add_page()
        pdf.set_margins(20, 20, 20) # Margens padrão A4
        
        # --- CABEÇALHO ---
        pdf.set_font("Helvetica", "B", 14)
        pdf.multi_cell(0, 8, "CONTRATO DE PRESTAÇÃO DE SERVIÇOS DE DECORAÇÃO E LOCAÇÃO DE BENS MÓVEIS", align='C')
        pdf.ln(5)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 6, "Lu Art' Fest", ln=True, align='C')
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 5, "Rua Vale Verde N° 56 - Cachoeira Do Vale -- Timóteo - MG", ln=True, align='C')
        pdf.cell(0, 5, "Responsável: Lucilene de Freitas Martins", ln=True, align='C')
        pdf.cell(0, 5, "CNPJ: 18.927.896/0001-14 | Tel.: (31) 98675-3010", ln=True, align='C')
        pdf.ln(10)
        
        # --- INTRODUÇÃO ---
        pdf.set_font("Helvetica", "", 10)
        intro = ("Pelo presente instrumento, de um lado Lucilene de Freitas Martins, portadora do CPF 007.415.346-30, "
                 "representante da empresa LuArt'Fest, doravante denominada simplesmente CONTRATADA, e de outro lado ")
        pdf.write(5, intro)
        pdf.set_font("Helvetica", "B", 10)
        pdf.write(5, f"{cliente['nome_completo']}")
        pdf.set_font("Helvetica", "", 10)
        pdf.write(5, f", portador(a) do CPF {cliente.get('cpf', '')}, doravante denominado(a) simplesmente CONTRATANTE, "
                     "celebram o presente contrato sob as cláusulas e condições seguintes:")
        pdf.ln(10)

        # --- CLÁUSULA 1 ---
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "CLÁUSULA 1ª - DO EVENTO", ln=True)
        pdf.set_font("Helvetica", "", 10)
        
        # Formatação de data (converte AAAA-MM-DD para DD/MM/AAAA)
        data_dt = evento.get('data_evento', '')
        if data_dt and len(data_dt) >= 10:
            ano, mes, dia = data_dt[:10].split('-')
            dt_str = f"{dia}/{mes}/{ano}"
        else:
            dt_str = "___/___/_____"
            
        hora_str = data_dt[11:16] if data_dt and len(data_dt) > 10 else "__:__"
        
        # Endereço do evento
        local = f"{evento.get('endereco_rua', '')}, {evento.get('endereco_numero', '')} - {evento.get('endereco_bairro', '')}, {evento.get('endereco_cidade', '')}"
        if not evento.get('endereco_rua'):
            local = f"{cliente.get('endereco_rua', '')}, {cliente.get('endereco_numero', '')} - {cliente.get('endereco_bairro', '')}, {cliente.get('endereco_cidade', '')}"

        pdf.write(5, "O evento será realizado no dia ")
        pdf.set_font("Helvetica", "B", 10)
        pdf.write(5, dt_str)
        pdf.set_font("Helvetica", "", 10)
        pdf.write(5, " às ")
        pdf.set_font("Helvetica", "B", 10)
        pdf.write(5, hora_str)
        pdf.set_font("Helvetica", "", 10)
        pdf.write(5, ", no seguinte local: ")
        pdf.set_font("Helvetica", "B", 10)
        pdf.write(5, local)
        pdf.set_font("Helvetica", "", 10)
        pdf.write(5, ".")
        pdf.ln(10)

        # --- CLÁUSULA 2 ---
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "CLÁUSULA 2ª - DO OBJETO (ITENS LOCADOS E SERVIÇO)", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.write(5, "A CONTRATADA fornecerá a locação e montagem dos seguintes itens decorativos:")
        pdf.ln(6)
        
        for item in itens:
            pdf.cell(10, 5, "", ln=False) # Recuo inicial
            pdf.set_font("Helvetica", "B", 10)
            pdf.cell(0, 5, f"- {item['quantidade_alugada']}x {item['nome_item']}", ln=True)
            pdf.set_font("Helvetica", "", 10)
            
            # Se for um Kit, adiciona a composição com um recuo extra
            if item.get('is_kit') == 1 and item.get('composicao'):
                for comp in item['composicao']:
                    pdf.cell(25, 5, "", ln=False) # Recuo maior
                    pdf.cell(0, 5, f"* {comp['quantidade']}x {comp['nome_item']}", ln=True)
        pdf.ln(5)

        # --- CLÁUSULA 3 ---
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "CLÁUSULA 3ª - DOS VALORES E FORMA DE PAGAMENTO", ln=True)
        pdf.set_font("Helvetica", "", 10)
        
        valor_total = evento.get('valor_total', 0.0)
        try:
            # Gera a string completa: "R$ 15.000,00 (quinze mil reais)"
            texto_moeda = por_extenso.moeda(valor_total, moeda="real")
            
            # Extrai apenas o que está dentro dos parênteses: "quinze mil reais"
            valor_extenso = texto_moeda.split('(')[1].rstrip(')')
        except Exception:
            valor_extenso = "valor por extenso indisponível"

        pdf.write(5, "Pela prestação dos serviços e locação, o CONTRATANTE pagará à CONTRATADA o valor total de ")
        pdf.set_font("Helvetica", "B", 10)
        pdf.write(5, f"R$ {valor_total:.2f} ({valor_extenso})")
        pdf.set_font("Helvetica", "", 10)
        pdf.write(5, ".")
        pdf.ln(6)
        
        pdf.write(5, "Forma de pagamento: ")
        pdf.set_font("Helvetica", "B", 10)
        pdf.write(5, evento.get('forma_pagamento', 'A combinar'))
        pdf.set_font("Helvetica", "", 10)
        pdf.write(5, ".")
        pdf.ln(6)
        
        pdf.write(5, "Parágrafo Único: A quitação total do valor do contrato deve ser concluída até, no máximo, 7 (sete) dias antes do evento. A falta de pagamento do saldo devedor neste prazo será considerada como desistência por parte do CONTRATANTE, isentando a CONTRATADA da prestação do serviço.")
        pdf.ln(10)

        # --- CLÁUSULA 4 ---
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "CLÁUSULA 4ª - DA MONTAGEM E DESMONTAGEM", ln=True)
        pdf.set_font("Helvetica", "", 10)
        
        pdf.write(5, "a) Caso a montagem da decoração seja em área aberta, sem cobertura, e no momento da montagem ou durante o evento esteja chovendo, cabe exclusivamente ao CONTRATANTE providenciar uma cobertura.")
        pdf.ln(6)
        pdf.write(5, f"b) É de inteira responsabilidade do CONTRATANTE garantir que no local da festa haja energia elétrica e que o espaço esteja liberado para montagem com antecedência de {evento.get('horas_antecedencia', 2)} horas.")
        pdf.ln(6)
        
        # Datas de desmontagem
        dt_desmont = evento.get('data_desmontagem', '')
        if dt_desmont and len(dt_desmont) >= 10:
            ano_d, mes_d, dia_d = dt_desmont[:10].split('-')
            dt_desm_str = f"{dia_d}/{mes_d}/{ano_d}"
        else:
            dt_desm_str = "___/___/_____"
            
        hora_desm_str = dt_desmont[11:16] if dt_desmont and len(dt_desmont) > 10 else "__:__"
        
        pdf.write(5, "c) A desmontagem e retirada dos materiais ocorrerá no dia ")
        pdf.set_font("Helvetica", "B", 10)
        pdf.write(5, f"{dt_desm_str} às {hora_desm_str} horas.")
        pdf.set_font("Helvetica", "", 10)
        pdf.ln(10)

        # --- CLÁUSULA 5 ---
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "CLÁUSULA 5ª - DAS ALTERAÇÕES E SERVIÇOS EXTRAS", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.write(5, "a) Alterações no serviço contratado devem ser solicitadas por escrito com, no mínimo, 15 (quinze) dias de antecedência à data do evento, cabendo à CONTRATADA avaliar a viabilidade e se as mudanças gerarão alteração no valor.")
        pdf.ln(6)
        pdf.write(5, "b) Caso haja necessidade de organizar as mesas dos convidados no salão (serviço que não faz parte da decoração principal do cenário), será cobrada uma taxa adicional de 5% sobre o valor total do contrato.")
        pdf.ln(10)

        # --- CLÁUSULA 6 ---
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "CLÁUSULA 6ª - DO CANCELAMENTO E REMARCAÇÃO", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.write(5, "a) Em caso de rescisão/cancelamento de contrato por parte do CONTRATANTE com mais de 30 dias de antecedência do evento, será cobrada uma multa rescisória de 20% do valor total do contrato, sendo o restante (se já pago) devolvido.")
        pdf.ln(6)
        pdf.write(5, "b) Caso o cancelamento ocorra a menos de 15 dias do evento, o valor pago a título de sinal não será restituído, devido à reserva da data e inviabilidade de novos agendamentos para o mesmo dia.")
        pdf.ln(6)
        pdf.write(5, "c) Em caso de solicitação de mudança na data do evento, esta só ocorrerá se houver disponibilidade na agenda da CONTRATADA. Não havendo disponibilidade, o contrato será considerado cancelado, aplicando-se as regras das alíneas anteriores.")
        pdf.ln(10)

        # --- CLÁUSULA 7 ---
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "CLÁUSULA 7ª - DOS DANOS E PERDAS", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.write(5, "Toda e qualquer peça do cenário e acervo da CONTRATADA que for danificada, quebrada, manchada ou extraviada (perdida) durante o período em que estiver no local do evento, gerará a cobrança de uma taxa de reposição no valor de mercado da peça atualizada, que deverá ser paga pelo CONTRATANTE à vista.")
        pdf.ln(10)

        # --- CLÁUSULA 8 ---
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "CLÁUSULA 8ª - DOS DIREITOS DE IMAGEM", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.write(5, "O CONTRATANTE autoriza a CONTRATADA a realizar fotos e vídeos do cenário decorado (antes e durante o evento) para fins de divulgação de portfólio em suas redes sociais e materiais publicitários.")
        pdf.ln(10)

        # --- CLÁUSULA 9 ---
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, "CLÁUSULA 9ª - DO FORO", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.write(5, "Para dirimir quaisquer controvérsias oriundas deste contrato, as partes elegem o foro da Comarca de Timóteo - MG.")
        pdf.ln(6)
        pdf.write(5, "E, por estarem de pleno acordo, assinam o presente contrato em 02 (duas) vias de igual teor.")
        pdf.ln(15)

        # --- ASSINATURAS ---
        meses = {1: 'janeiro', 2: 'fevereiro', 3: 'março', 4: 'abril', 5: 'maio', 6: 'junho',
                 7: 'julho', 8: 'agosto', 9: 'setembro', 10: 'outubro', 11: 'novembro', 12: 'dezembro'}
        hoje = datetime.now()
        data_assinatura = f"Timóteo - MG, {hoje.day} de {meses[hoje.month]} de {hoje.year}."
        
        pdf.cell(0, 5, data_assinatura, ln=True)
        pdf.ln(20)

        pdf.cell(0, 5, "__________________________________________________________", ln=True, align='C')
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 5, "Lu Art' Fest - Lucilene de Freitas Martins (CONTRATADA)", ln=True, align='C')
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 5, "CNPJ 18.927.896/0001-14 | CPF 007.415.346-30", ln=True, align='C')
        pdf.ln(15)

        pdf.cell(0, 5, "__________________________________________________________", ln=True, align='C')
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 5, f"{cliente['nome_completo']} (CONTRATANTE)", ln=True, align='C')
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 5, f"CPF {cliente.get('cpf', '')}", ln=True, align='C')

        pdf.output(output_path)
        return output_path

    @staticmethod
    def gerar_recibo_pdf(evento, cliente, valor_recebido, valor_total, forma_pagamento="", output_path="recibo.pdf"):
        valor_pago = float(valor_recebido or 0.0)
        total_contrato = float(valor_total or 0.0)
        saldo_restante = max(0.0, total_contrato - valor_pago)
        eh_quitacao = valor_pago >= total_contrato and total_contrato > 0

        titulo_recibo = "RECIBO DE QUITAÇÃO" if eh_quitacao else "RECIBO DE SINAL / PAGAMENTO PARCIAL"

        valor_pago_fmt = f"R$ {valor_pago:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        valor_total_fmt = f"R$ {total_contrato:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        saldo_fmt = f"R$ {saldo_restante:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        try:
            valor_extenso = por_extenso.moeda(round(valor_pago, 2), moeda="real")
        except Exception:
            valor_extenso = PDFGenerator._valor_por_extenso_fallback(valor_pago)

        cliente_nome = (cliente.get("nome_completo") if cliente else None) or evento.get("cliente_nome") or "Cliente"
        cliente_cpf = (cliente.get("cpf") if cliente else "") or "não informado"
        tipo_evento = evento.get("tipo_nome") or "Evento"

        data_evento_raw = (evento.get("data_evento") or "")[:10]
        if len(data_evento_raw) == 10 and data_evento_raw[4] == "-" and data_evento_raw[7] == "-":
            ano, mes, dia = data_evento_raw.split("-")
            data_evento_fmt = f"{dia}/{mes}/{ano}"
        else:
            data_evento_fmt = data_evento_raw or "A definir"

        forma_pgto = (forma_pagamento or evento.get("forma_pagamento") or "Não informada").strip()

        pdf = FPDF()
        pdf.add_page()
        pdf.set_margins(20, 20, 20)

        # --- CABEÇALHO INSTITUCIONAL ---
        pdf.set_font("Helvetica", "B", 15)
        pdf.cell(0, 8, "Lu Art' Fest", ln=True, align="C")
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 5, "Rua Vale Verde N° 56 - Cachoeira Do Vale -- Timóteo - MG", ln=True, align="C")
        pdf.cell(0, 5, "Responsável: Lucilene de Freitas Martins", ln=True, align="C")
        pdf.cell(0, 5, "CNPJ: 18.927.896/0001-14 | Tel.: (31) 98675-3010", ln=True, align="C")
        pdf.ln(6)

        # Linha divisória
        pdf.set_draw_color(217, 119, 6)
        pdf.line(20, pdf.get_y(), 190, pdf.get_y())
        pdf.ln(8)

        # --- TÍTULO DO RECIBO ---
        pdf.set_font("Helvetica", "B", 15)
        pdf.cell(0, 10, titulo_recibo, ln=True, align="C")
        pdf.ln(4)

        # --- CAIXA DE VALOR EM DESTAQUE ---
        pdf.set_fill_color(255, 248, 225)
        pdf.set_draw_color(217, 119, 6)
        pdf.set_font("Helvetica", "B", 18)
        pdf.cell(0, 14, f"VALOR RECEBIDO: {valor_pago_fmt}", border=1, ln=True, align="C", fill=True)
        pdf.set_font("Helvetica", "I", 10)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 6, f"({valor_extenso})", align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(8)

        # --- CORPO DO RECIBO ---
        pdf.set_font("Helvetica", "", 11)
        texto_corpo = (
            f"Recebemos de {cliente_nome}, inscrito(a) no CPF sob o nº {cliente_cpf}, "
            f"a importância de {valor_pago_fmt} ({valor_extenso}), referente à prestação de serviços "
            f"de decoração e locação de bens móveis para o evento {tipo_evento}, agendado para o dia {data_evento_fmt}."
        )
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 7, texto_corpo, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(6)

        # --- DETALHES DO PAGAMENTO ---
        pdf.set_fill_color(245, 245, 245)
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 8, "Detalhes do Pagamento", ln=True, fill=True)
        pdf.ln(2)

        pdf.set_font("Helvetica", "", 11)
        pdf.cell(0, 7, f"Forma de Pagamento: {forma_pgto}", ln=True)
        pdf.cell(0, 7, f"Valor Total do Contrato: {valor_total_fmt}", ln=True)
        pdf.cell(0, 7, f"Valor Recebido até o Momento: {valor_pago_fmt}", ln=True)

        if eh_quitacao:
            pdf.set_font("Helvetica", "B", 11)
            pdf.cell(0, 7, "Situação: PAGAMENTO TOTAL QUITADO (Saldo Restante: R$ 0,00)", ln=True)
        else:
            pdf.set_font("Helvetica", "B", 11)
            pdf.cell(0, 7, f"Saldo Restante a Quitar: {saldo_fmt}", ln=True)
            pdf.set_font("Helvetica", "I", 10)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(
                pdf.epw,
                6,
                "Obs.: Conforme contrato, o saldo restante deverá ser quitado até 7 (sete) dias antes da data do evento.",
                new_x="LMARGIN",
                new_y="NEXT",
            )

        pdf.ln(8)
        pdf.set_font("Helvetica", "", 11)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(
            pdf.epw,
            6,
            "Para maior clareza, firmamos o presente recibo para que produza os devidos efeitos legais.",
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.ln(12)

        # --- DATA POR EXTENSO E ASSINATURA ---
        meses = {
            1: "janeiro", 2: "fevereiro", 3: "março", 4: "abril", 5: "maio", 6: "junho",
            7: "julho", 8: "agosto", 9: "setembro", 10: "outubro", 11: "novembro", 12: "dezembro",
        }
        hoje = datetime.now()
        data_extenso = f"Timóteo - MG, {hoje.day} de {meses[hoje.month]} de {hoje.year}."
        pdf.cell(0, 6, data_extenso, ln=True)
        pdf.ln(22)

        pdf.cell(0, 5, "__________________________________________________________", ln=True, align="C")
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 5, "Lu Art' Fest - Lucilene de Freitas Martins", ln=True, align="C")
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 5, "CNPJ 18.927.896/0001-14 | CPF 007.415.346-30", ln=True, align="C")

        pdf.output(output_path)
        return output_path

    @staticmethod
    def _baixar_imagem_temp(foto_url: str, temps_criados: list):
        """Retorna caminho local de imagem pronto para FPDF ou None se indisponível."""
        if not foto_url:
            return None
        url = str(foto_url).strip()
        if url.startswith("http://") or url.startswith("https://"):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "LuArtFestApp/1.0"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    dados = resp.read()
                ext = ".jpg"
                url_sem_query = url.split("?")[0].lower()
                for candidata in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
                    if url_sem_query.endswith(candidata):
                        ext = candidata
                        break
                tmp = tempfile.NamedTemporaryFile(suffix=ext, delete=False)
                tmp.write(dados)
                tmp.close()
                temps_criados.append(tmp.name)
                return tmp.name
            except Exception as ex:
                print(f"[ORCAMENTO IMG AVISO] Falha ao baixar foto '{url}': {ex}")
                return None
        if os.path.exists(url):
            return url
        return None

    @staticmethod
    def gerar_orcamento_pdf(evento, cliente, itens, validade_dias=7, output_path="orcamento.pdf"):
        def fmt_moeda(v):
            num = float(v or 0.0)
            return f"R$ {num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        def fmt_data_hora(data_str):
            if not data_str:
                return "A definir"
            raw = str(data_str).strip()
            for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"):
                try:
                    dt = datetime.strptime(raw[:19], fmt)
                    return dt.strftime("%d/%m/%Y às %H:%M")
                except ValueError:
                    continue
            if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
                p = raw[:10].split("-")
                return f"{p[2]}/{p[1]}/{p[0]}"
            return raw

        def montar_endereco(origem):
            if not origem:
                return ""
            rua = (origem.get("endereco_rua") or "").strip()
            numero = (origem.get("endereco_numero") or "").strip()
            bairro = (origem.get("endereco_bairro") or "").strip()
            cidade = (origem.get("endereco_cidade") or "").strip()
            partes = []
            if rua:
                partes.append(f"{rua}, {numero}" if numero else rua)
            if bairro:
                partes.append(bairro)
            if cidade:
                partes.append(cidade)
            return " - ".join(partes)

        hoje = datetime.now()
        data_emissao = hoje.strftime("%d/%m/%Y")
        data_validade = (hoje + timedelta(days=int(validade_dias or 7))).strftime("%d/%m/%Y")

        cliente_nome = (cliente.get("nome_completo") if cliente else None) or evento.get("cliente_nome") or "Cliente"
        cliente_tel = (cliente.get("telefone") if cliente else "") or "Não informado"
        tipo_evento = evento.get("tipo_nome") or "Evento"
        data_evento_fmt = fmt_data_hora(evento.get("data_evento"))
        forma_pgto = (evento.get("forma_pagamento") or "A combinar").strip()

        ev_tem_rua = bool((evento.get("endereco_rua") or "").strip() or (evento.get("endereco_bairro") or "").strip())
        cli_tem_rua = bool(cliente and ((cliente.get("endereco_rua") or "").strip() or (cliente.get("endereco_bairro") or "").strip()))
        if ev_tem_rua:
            local_evento = montar_endereco(evento)
        elif cli_tem_rua:
            local_evento = montar_endereco(cliente)
        else:
            local_evento = montar_endereco(evento) or montar_endereco(cliente) or "A definir"

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=18)
        pdf.set_margins(15, 15, 15)
        pdf.add_page()

        # --- CABEÇALHO INSTITUCIONAL ---
        pdf.set_font("Helvetica", "B", 16)
        pdf.set_text_color(180, 83, 9)
        pdf.cell(0, 8, "Lu Art' Fest", ln=True, align="C")
        pdf.set_text_color(60, 60, 60)
        pdf.set_font("Helvetica", "", 9.5)
        pdf.cell(0, 5, "Rua Vale Verde N° 56 - Cachoeira Do Vale -- Timóteo - MG", ln=True, align="C")
        pdf.cell(0, 5, "Responsável: Lucilene de Freitas Martins | CNPJ: 18.927.896/0001-14", ln=True, align="C")
        pdf.cell(0, 5, "Tel. / WhatsApp: (31) 98675-3010", ln=True, align="C")
        pdf.ln(4)

        pdf.set_draw_color(217, 119, 6)
        pdf.line(15, pdf.get_y(), 195, pdf.get_y())
        pdf.ln(5)

        # --- TÍTULO E VALIDADE ---
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "B", 14)
        pdf.cell(0, 8, "ORÇAMENTO DE DECORAÇÃO / LOCAÇÃO", ln=True, align="C")
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(90, 90, 90)
        pdf.cell(0, 5, f"Emissão: {data_emissao}   |   Validade: {data_validade} ({validade_dias} dias)", ln=True, align="C")
        pdf.ln(5)

        # --- DADOS DO CLIENTE E EVENTO ---
        pdf.set_text_color(0, 0, 0)
        pdf.set_fill_color(255, 248, 225)
        pdf.set_draw_color(230, 200, 140)
        y_box = pdf.get_y()
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 7, "  Dados do Cliente e do Evento", border="LTR", ln=True, fill=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.set_x(15)
        pdf.multi_cell(
            pdf.epw,
            6,
            f"  Cliente: {cliente_nome}   |   Telefone: {cliente_tel}\n"
            f"  Evento: {tipo_evento}   |   Data: {data_evento_fmt}\n"
            f"  Local: {local_evento}",
            border="LBR",
            fill=True,
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.ln(6)

        # --- LISTA VISUAL DOS ITENS ---
        pdf.set_font("Helvetica", "B", 11.5)
        pdf.set_text_color(120, 53, 15)
        pdf.cell(0, 7, "Itens e Kits Selecionados", ln=True)
        pdf.ln(2)

        temps_criados = []
        subtotal_itens = 0.0

        try:
            if not itens:
                pdf.set_text_color(100, 100, 100)
                pdf.set_font("Helvetica", "I", 10)
                pdf.cell(0, 8, "Nenhum item adicionado a este orçamento.", ln=True)
            else:
                for item in itens:
                    qtd = int(item.get("quantidade_alugada") or 1)
                    valor_unit = float(item.get("valor_aluguel") or 0.0)
                    subtotal = qtd * valor_unit
                    subtotal_itens += subtotal

                    nome_item = item.get("nome_item") or "Item"
                    eh_kit = bool(item.get("is_kit"))
                    composicao = item.get("composicao") or []

                    # Estima altura necessária para evitar quebra no meio do card
                    linhas_comp = len(composicao) if eh_kit else 0
                    altura_estimada = max(28, 18 + linhas_comp * 4.5)
                    if pdf.get_y() + altura_estimada > 272:
                        pdf.add_page()

                    y_inicio = pdf.get_y()
                    x_card = 15
                    w_card = pdf.epw
                    thumb_size = 22
                    x_thumb = x_card + 3
                    y_thumb = y_inicio + 3
                    x_texto = x_thumb + thumb_size + 5
                    w_texto = w_card - (x_texto - x_card) - 3

                    # Tenta desenhar texto primeiro para medir altura real do card
                    pdf.set_xy(x_texto, y_inicio + 3)
                    pdf.set_text_color(20, 20, 20)
                    pdf.set_font("Helvetica", "B", 10.5)
                    titulo_item = f"{nome_item} [KIT]" if eh_kit else nome_item
                    pdf.multi_cell(w_texto, 5.5, titulo_item, new_x="LEFT", new_y="NEXT")

                    if eh_kit and composicao:
                        pdf.set_x(x_texto)
                        pdf.set_font("Helvetica", "", 8.5)
                        pdf.set_text_color(95, 95, 95)
                        comp_str = "Composição: " + ", ".join(
                            f"{c['quantidade']}x {c['nome_item']}" for c in composicao
                        )
                        pdf.multi_cell(w_texto, 4.5, comp_str, new_x="LEFT", new_y="NEXT")

                    pdf.ln(1)
                    pdf.set_x(x_texto)
                    pdf.set_font("Helvetica", "", 9.5)
                    pdf.set_text_color(55, 55, 55)
                    pdf.multi_cell(
                        w_texto,
                        5.5,
                        f"Qtd: {qtd}   |   Unitário: {fmt_moeda(valor_unit)}   |   Subtotal: {fmt_moeda(subtotal)}",
                        new_x="LEFT",
                        new_y="NEXT",
                    )

                    y_fim_texto = pdf.get_y() + 3
                    altura_card = max(thumb_size + 6, y_fim_texto - y_inicio)

                    # Borda do card
                    pdf.set_draw_color(215, 215, 215)
                    pdf.rect(x_card, y_inicio, w_card, altura_card)

                    # Miniatura da foto (22x22 mm) ou placeholder cinza claro
                    caminho_img = PDFGenerator._baixar_imagem_temp(item.get("foto_url"), temps_criados)
                    desenhou_img = False
                    if caminho_img:
                        try:
                            pdf.image(caminho_img, x=x_thumb, y=y_thumb, w=thumb_size, h=thumb_size)
                            desenhou_img = True
                        except Exception as ex:
                            print(f"[ORCAMENTO IMG AVISO] Falha ao renderizar foto '{caminho_img}': {ex}")

                    if not desenhou_img:
                        pdf.set_fill_color(235, 235, 235)
                        pdf.set_draw_color(205, 205, 205)
                        pdf.rect(x_thumb, y_thumb, thumb_size, thumb_size, style="FD")
                        pdf.set_xy(x_thumb, y_thumb + 8)
                        pdf.set_font("Helvetica", "", 7.5)
                        pdf.set_text_color(130, 130, 130)
                        pdf.cell(thumb_size, 5, "Sem foto", align="C")

                    pdf.set_xy(15, y_inicio + altura_card + 3)

            # --- TOTAIS E RODAPÉ ---
            valor_adicional = float(evento.get("valor_adicional") or 0.0)
            valor_total = float(evento.get("valor_total") or (subtotal_itens + valor_adicional))

            if pdf.get_y() > 235:
                pdf.add_page()

            pdf.ln(3)
            if valor_adicional > 0:
                pdf.set_text_color(60, 60, 60)
                pdf.set_font("Helvetica", "", 10)
                pdf.cell(0, 6, f"Subtotal dos Itens: {fmt_moeda(subtotal_itens)}", ln=True, align="R")
                pdf.cell(0, 6, f"Taxa Adicional (Frete / Extras): {fmt_moeda(valor_adicional)}", ln=True, align="R")
                pdf.ln(2)

            pdf.set_fill_color(255, 243, 199)
            pdf.set_draw_color(217, 119, 6)
            pdf.set_text_color(120, 53, 15)
            pdf.set_font("Helvetica", "B", 14)
            pdf.cell(0, 12, f"VALOR TOTAL DO ORÇAMENTO: {fmt_moeda(valor_total)}", border=1, ln=True, align="C", fill=True)
            pdf.ln(4)

            pdf.set_text_color(40, 40, 40)
            pdf.set_font("Helvetica", "B", 10)
            pdf.cell(0, 6, f"Forma de Pagamento: {forma_pgto}", ln=True)
            pdf.ln(2)

            pdf.set_font("Helvetica", "I", 9.5)
            pdf.set_text_color(90, 90, 90)
            pdf.set_x(15)
            pdf.multi_cell(
                pdf.epw,
                5.5,
                f"Observação: Este orçamento é válido até {data_validade} e não garante a reserva da data "
                "nem dos itens listados sem a confirmação mediante pagamento do sinal.",
                new_x="LMARGIN",
                new_y="NEXT",
            )
            pdf.ln(4)

            pdf.set_font("Helvetica", "B", 9.5)
            pdf.set_text_color(180, 83, 9)
            pdf.cell(
                0,
                6,
                "Lu Art' Fest | Contato / WhatsApp: (31) 98675-3010 | Timóteo - MG",
                ln=True,
                align="C",
            )

            pdf.output(output_path)
            return output_path
        finally:
            for tmp_path in temps_criados:
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass

    @staticmethod
    def gerar_contrato_pegue_e_monte_pdf(
        evento,
        cliente,
        itens,
        data_retirada="",
        data_devolucao="",
        output_path="contrato_pegue_monte.pdf",
    ):
        valor_total = float(evento.get("valor_total") or 0.0)
        valor_fmt = f"R$ {valor_total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        try:
            valor_extenso = por_extenso.moeda(round(valor_total, 2), moeda="real")
        except Exception:
            valor_extenso = PDFGenerator._valor_por_extenso_fallback(valor_total)

        cliente_nome = (cliente.get("nome_completo") if cliente else None) or evento.get("cliente_nome") or "Locatário"
        cliente_cpf = (cliente.get("cpf") if cliente else "") or "não informado"
        cliente_tel = (cliente.get("telefone") if cliente else "") or "não informado"

        partes_end = []
        if cliente:
            rua = (cliente.get("endereco_rua") or "").strip()
            num = (cliente.get("endereco_numero") or "").strip()
            bairro = (cliente.get("endereco_bairro") or "").strip()
            cidade = (cliente.get("endereco_cidade") or "").strip()
            if rua:
                partes_end.append(f"{rua}, {num}" if num else rua)
            if bairro:
                partes_end.append(bairro)
            if cidade:
                partes_end.append(cidade)
        endereco_cliente = " - ".join(partes_end) if partes_end else "não informado"

        tipo_evento = evento.get("tipo_nome") or "Evento"
        forma_pgto = (evento.get("forma_pagamento") or "Pix / Dinheiro / Cartão").strip()

        data_ev_raw = (evento.get("data_evento") or "")[:10]
        if len(data_ev_raw) == 10 and data_ev_raw[4] == "-" and data_ev_raw[7] == "-":
            a, m, d = data_ev_raw.split("-")
            data_evento_fmt = f"{d}/{m}/{a}"
        else:
            data_evento_fmt = data_ev_raw or "A definir"

        retirada_txt = (data_retirada or "").strip() or f"{data_evento_fmt} (horário a combinar)"
        devolucao_txt = (data_devolucao or "").strip() or "1º dia útil após o evento (horário a combinar)"

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=18)
        pdf.set_margins(20, 18, 20)
        pdf.add_page()

        # --- CABEÇALHO INSTITUCIONAL ---
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(
            pdf.epw,
            7,
            "CONTRATO DE LOCAÇÃO DE DECORAÇÃO - MODALIDADE PEGUE E MONTE",
            align="C",
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 6, "Lu Art' Fest", ln=True, align="C")
        pdf.set_font("Helvetica", "", 9.5)
        pdf.cell(0, 5, "Rua Vale Verde N° 56 - Cachoeira Do Vale -- Timóteo - MG", ln=True, align="C")
        pdf.cell(0, 5, "Responsável: Lucilene de Freitas Martins", ln=True, align="C")
        pdf.cell(0, 5, "CNPJ: 18.927.896/0001-14 | Tel.: (31) 98675-3010", ln=True, align="C")
        pdf.ln(6)

        # --- IDENTIFICAÇÃO DAS PARTES ---
        pdf.set_font("Helvetica", "", 10)
        intro = (
            f"Pelo presente instrumento particular, de um lado Lucilene de Freitas Martins, CPF 007.415.346-30, "
            f"representante da empresa Lu Art' Fest (CNPJ 18.927.896/0001-14), doravante denominada LOCADORA, "
            f"e de outro lado {cliente_nome}, CPF {cliente_cpf}, telefone {cliente_tel}, residente em {endereco_cliente}, "
            f"doravante denominado(a) LOCATÁRIO(A), ajustam o presente contrato de locação na modalidade Pegue e Monte, "
            f"para o evento {tipo_evento} em {data_evento_fmt}, mediante as cláusulas abaixo:"
        )
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5.5, intro, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

        def secao(titulo, texto):
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 6, titulo, new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 10)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 5.5, texto, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)

        # --- CLÁUSULA 1: OBJETO E LISTA DE PEÇAS ---
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.cell(0, 6, "CLÁUSULA 1ª - DO OBJETO E LISTA DETALHADA DE PEÇAS", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(
            pdf.epw,
            5.5,
            "O objeto deste contrato é a locação temporária dos itens e/ou kits abaixo discriminados, "
            "para conferência no ato da retirada e da devolução:",
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.ln(1)

        if itens:
            for item in itens:
                qtd = int(item.get("quantidade_alugada") or 1)
                nome_it = item.get("nome_item") or "Item"
                eh_kit = bool(item.get("is_kit"))
                tag = " [KIT]" if eh_kit else ""
                pdf.set_font("Helvetica", "B", 10)
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(pdf.epw, 5.5, f"  - {qtd}x {nome_it}{tag}", new_x="LMARGIN", new_y="NEXT")
                for comp in item.get("composicao") or []:
                    pdf.set_font("Helvetica", "", 9.5)
                    pdf.set_x(pdf.l_margin)
                    pdf.multi_cell(
                        pdf.epw,
                        5,
                        f"      * {comp['quantidade']}x {comp['nome_item']}",
                        new_x="LMARGIN",
                        new_y="NEXT",
                    )
        else:
            pdf.set_font("Helvetica", "I", 10)
            pdf.cell(0, 5.5, "  - Nenhum item discriminado.", ln=True)
        pdf.ln(3)

        # --- CLÁUSULA 2: RETIRADA E DEVOLUÇÃO ---
        secao(
            "CLÁUSULA 2ª - DA RETIRADA E DEVOLUÇÃO",
            f"Retirada combinada: {retirada_txt}. Devolução combinada: {devolucao_txt}. "
            "Tanto a retirada quanto a devolução ocorrerão no endereço da LOCADORA (Rua Vale Verde N° 56, "
            "Cachoeira do Vale, Timóteo - MG), mediante conferência presencial de todas as peças no ato da "
            "entrega e da devolução.",
        )

        # --- CLÁUSULA 3: TRANSPORTE, MONTAGEM E DESMONTAGEM ---
        secao(
            "CLÁUSULA 3ª - DO TRANSPORTE, MONTAGEM E DESMONTAGEM",
            "Na modalidade Pegue e Monte, é de responsabilidade integral e exclusiva do(a) LOCATÁRIO(A) o "
            "transporte adequado, a carga e descarga, a montagem, a desmontagem e a embalagem segura das peças "
            "locadas, não estando inclusos serviços de frete ou montagem pela LOCADORA.",
        )

        # --- CLÁUSULA 4: CONSERVAÇÃO, AVARIAS E EXTRAVIO ---
        secao(
            "CLÁUSULA 4ª - DA CONSERVAÇÃO, AVARIAS E EXTRAVIO",
            "O(A) LOCATÁRIO(A) compromete-se a zelar pelos bens e devolvê-los nas mesmas condições recebidas, "
            "limpos e livres de restos de fita adesiva, cola quente, balões ou produtos que danifiquem pintura, "
            "tecidos ou estruturas. Em caso de quebra, mancha irreversível, rasgo, avaria ou extravio de "
            "qualquer peça, o(a) LOCATÁRIO(A) obriga-se ao ressarcimento integral do valor de reposição ou "
            "conserto do item danificado.",
        )

        # --- CLÁUSULA 5: ATRASO NA DEVOLUÇÃO ---
        secao(
            "CLÁUSULA 5ª - DO ATRASO NA DEVOLUÇÃO",
            "O atraso na devolução das peças além da data e horário combinados, sem aviso e autorização prévia "
            "da LOCADORA, implicará cobrança de diária adicional equivalente a 30% (trinta por cento) do valor "
            "da locação por dia de atraso, além de eventual indenização caso prejudique locações subsequentes.",
        )

        # --- CLÁUSULA 6: PAGAMENTO, SINAL E CANCELAMENTO ---
        secao(
            "CLÁUSULA 6ª - DO PAGAMENTO, SINAL E CANCELAMENTO",
            f"O valor total da locação é de {valor_fmt} ({valor_extenso}), a ser pago via {forma_pgto}. "
            "A reserva da data e das peças somente é garantida mediante pagamento do sinal combinado, devendo "
            "o saldo restante ser quitado até 7 (sete) dias antes do evento ou, quando autorizado, no ato da "
            "retirada. Em caso de cancelamento pelo(a) LOCATÁRIO(A) com menos de 7 (sete) dias de antecedência, "
            "o valor do sinal não será restituído, podendo ser convertido em crédito para reagendamento único "
            "conforme disponibilidade de agenda da LOCADORA.",
        )

        # --- CLÁUSULA 7: FORO ---
        secao(
            "CLÁUSULA 7ª - DO FORO",
            "Para dirimir quaisquer controvérsias oriundas deste contrato, as partes elegem o foro da Comarca "
            "de Timóteo - MG. E, por estarem de pleno acordo, assinam o presente instrumento em 02 (duas) vias "
            "de igual teor.",
        )

        # --- DATA E ASSINATURAS ---
        meses = {
            1: "janeiro", 2: "fevereiro", 3: "março", 4: "abril", 5: "maio", 6: "junho",
            7: "julho", 8: "agosto", 9: "setembro", 10: "outubro", 11: "novembro", 12: "dezembro",
        }
        hoje = datetime.now()
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, f"Timóteo - MG, {hoje.day} de {meses[hoje.month]} de {hoje.year}.", ln=True)
        pdf.ln(16)

        pdf.cell(0, 5, "__________________________________________________________", ln=True, align="C")
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 5, "Lu Art' Fest - Lucilene de Freitas Martins (LOCADORA)", ln=True, align="C")
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 5, "CNPJ 18.927.896/0001-14 | CPF 007.415.346-30", ln=True, align="C")
        pdf.ln(14)

        pdf.cell(0, 5, "__________________________________________________________", ln=True, align="C")
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 5, f"{cliente_nome} (LOCATÁRIO)", ln=True, align="C")
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 5, f"CPF {cliente_cpf}", ln=True, align="C")

        pdf.output(output_path)
        return output_path

    @staticmethod
    def _dados_comuns_contrato(evento, cliente):
        valor_total = float(evento.get("valor_total") or 0.0)
        valor_fmt = f"R$ {valor_total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        try:
            valor_extenso = por_extenso.moeda(round(valor_total, 2), moeda="real")
        except Exception:
            valor_extenso = PDFGenerator._valor_por_extenso_fallback(valor_total)

        cliente_nome = (cliente.get("nome_completo") if cliente else None) or evento.get("cliente_nome") or "Contratante"
        cliente_cpf = (cliente.get("cpf") if cliente else "") or "não informado"
        cliente_tel = (cliente.get("telefone") if cliente else "") or "não informado"

        def montar_end(origem):
            if not origem:
                return ""
            rua = (origem.get("endereco_rua") or "").strip()
            num = (origem.get("endereco_numero") or "").strip()
            bairro = (origem.get("endereco_bairro") or "").strip()
            cidade = (origem.get("endereco_cidade") or "").strip()
            partes = []
            if rua:
                partes.append(f"{rua}, {num}" if num else rua)
            if bairro:
                partes.append(bairro)
            if cidade:
                partes.append(cidade)
            return " - ".join(partes)

        ev_tem_rua = bool((evento.get("endereco_rua") or "").strip() or (evento.get("endereco_bairro") or "").strip())
        local_evento = montar_end(evento) if ev_tem_rua else (montar_end(cliente) or montar_end(evento) or "a definir")
        endereco_cliente = montar_end(cliente) or "não informado"

        data_ev_raw = (evento.get("data_evento") or "")[:10]
        if len(data_ev_raw) == 10 and data_ev_raw[4] == "-" and data_ev_raw[7] == "-":
            a, m, d = data_ev_raw.split("-")
            data_evento_fmt = f"{d}/{m}/{a}"
        else:
            data_evento_fmt = data_ev_raw or "A definir"

        return {
            "valor_fmt": valor_fmt,
            "valor_extenso": valor_extenso,
            "cliente_nome": cliente_nome,
            "cliente_cpf": cliente_cpf,
            "cliente_tel": cliente_tel,
            "endereco_cliente": endereco_cliente,
            "local_evento": local_evento,
            "tipo_evento": evento.get("tipo_nome") or "Evento",
            "data_evento_fmt": data_evento_fmt,
            "forma_pgto": (evento.get("forma_pagamento") or "Pix / Dinheiro / Cartão").strip(),
        }

    @staticmethod
    def _renderizar_cabecalho_e_assinaturas_contrato(pdf, titulo, blocos_clausulas, info):
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 7, titulo, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 6, "Lu Art' Fest", ln=True, align="C")
        pdf.set_font("Helvetica", "", 9.5)
        pdf.cell(0, 5, "Rua Vale Verde N° 56 - Cachoeira Do Vale -- Timóteo - MG", ln=True, align="C")
        pdf.cell(0, 5, "Responsável: Lucilene de Freitas Martins", ln=True, align="C")
        pdf.cell(0, 5, "CNPJ: 18.927.896/0001-14 | Tel.: (31) 98675-3010", ln=True, align="C")
        pdf.ln(6)

        pdf.set_font("Helvetica", "", 10)
        intro = (
            f"Pelo presente instrumento particular, de um lado Lucilene de Freitas Martins, CPF 007.415.346-30, "
            f"representante da empresa Lu Art' Fest (CNPJ 18.927.896/0001-14), doravante denominada CONTRATADA, "
            f"e de outro lado {info['cliente_nome']}, CPF {info['cliente_cpf']}, telefone {info['cliente_tel']}, "
            f"residente em {info['endereco_cliente']}, doravante denominado(a) CONTRATANTE, ajustam a prestação "
            f"de serviços para o evento {info['tipo_evento']}, agendado para o dia {info['data_evento_fmt']}, "
            f"a realizar-se em {info['local_evento']}, mediante as cláusulas abaixo:"
        )
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5.5, intro, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

        for titulo_clausula, texto_clausula in blocos_clausulas:
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 6, titulo_clausula, new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 10)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 5.5, texto_clausula, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)

        meses = {
            1: "janeiro", 2: "fevereiro", 3: "março", 4: "abril", 5: "maio", 6: "junho",
            7: "julho", 8: "agosto", 9: "setembro", 10: "outubro", 11: "novembro", 12: "dezembro",
        }
        hoje = datetime.now()
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, f"Timóteo - MG, {hoje.day} de {meses[hoje.month]} de {hoje.year}.", ln=True)
        pdf.ln(16)

        pdf.cell(0, 5, "__________________________________________________________", ln=True, align="C")
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 5, "Lu Art' Fest - Lucilene de Freitas Martins (CONTRATADA)", ln=True, align="C")
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 5, "CNPJ 18.927.896/0001-14 | CPF 007.415.346-30", ln=True, align="C")
        pdf.ln(14)

        pdf.cell(0, 5, "__________________________________________________________", ln=True, align="C")
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 5, f"{info['cliente_nome']} (CONTRATANTE)", ln=True, align="C")
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 5, f"CPF {info['cliente_cpf']}", ln=True, align="C")

    @staticmethod
    def gerar_contrato_cerimonial_pdf(
        evento,
        cliente,
        qtd_cerimonialistas=1,
        qtd_recepcionistas=0,
        duracao_horas=5,
        horario_chegada="",
        output_path="contrato_cerimonial.pdf",
    ):
        info = PDFGenerator._dados_comuns_contrato(evento, cliente)
        qtd_cerim = max(1, int(qtd_cerimonialistas or 1))
        qtd_recep = max(0, int(qtd_recepcionistas or 0))
        horas = max(1, int(duracao_horas or 5))
        chegada_txt = (horario_chegada or "").strip() or "com antecedência combinada antes do início do evento"

        equipe_txt = f"{qtd_cerim} cerimonialista(s)/ajudante(s)"
        if qtd_recep > 0:
            equipe_txt += f" e {qtd_recep} recepcionista(s)"

        clausulas = [
            (
                "CLÁUSULA 1ª - DO OBJETO E DA EQUIPE",
                f"O objeto deste contrato é a prestação de serviços de Cerimonial e Assessoria do Dia pela CONTRATADA, "
                f"compreendendo a organização de cortejo e protocolo, acompanhamento do cronograma do evento, recepção "
                f"e orientação dos convidados e coordenação dos fornecedores no local. A equipe alocada será composta "
                f"por {equipe_txt}, com previsão de chegada às {chegada_txt}.",
            ),
            (
                "CLÁUSULA 2ª - DA DURAÇÃO E HORA EXTRA",
                f"A prestação dos serviços terá duração total de {horas} (hora/horas) de evento a partir do horário "
                f"combinado. Caso o evento ultrapasse a carga horária contratada, será cobrado valor proporcional "
                f"de hora extra por hora ou fração excedente, a ser acordado e quitado junto à CONTRATADA.",
            ),
            (
                "CLÁUSULA 3ª - DAS OBRIGAÇÕES DO(A) CONTRATANTE",
                "Compete ao(à) CONTRATANTE fornecer previamente à CONTRATADA o roteiro do evento, a lista de "
                "convidados/padrinhos e os contatos dos demais fornecedores com antecedência mínima de 7 (sete) dias, "
                "bem como disponibilizar alimentação adequada (lanche ou refeição) e água potável para toda a equipe "
                "durante o período de trabalho no evento.",
            ),
            (
                "CLÁUSULA 4ª - DO PAGAMENTO, SINAL E CANCELAMENTO",
                f"O valor total dos serviços é de {info['valor_fmt']} ({info['valor_extenso']}), a ser pago via "
                f"{info['forma_pgto']}. A reserva da data somente é confirmada mediante pagamento do sinal combinado, "
                f"devendo o saldo restante ser quitado até 7 (sete) dias antes do evento. Em caso de cancelamento "
                f"com menos de 15 (quinze) dias de antecedência, o sinal não será restituído, podendo ser revertido "
                f"em reagendamento único conforme disponibilidade de agenda da CONTRATADA.",
            ),
            (
                "CLÁUSULA 5ª - DO FORO",
                "Para dirimir quaisquer controvérsias oriundas deste contrato, as partes elegem o foro da Comarca "
                "de Timóteo - MG. E, por estarem de pleno acordo, assinam o presente instrumento em 02 (duas) vias "
                "de igual teor.",
            ),
        ]

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=18)
        pdf.set_margins(20, 18, 20)
        pdf.add_page()
        PDFGenerator._renderizar_cabecalho_e_assinaturas_contrato(
            pdf,
            "CONTRATO DE PRESTAÇÃO DE SERVIÇOS - CERIMONIAL E ASSESSORIA DE EVENTOS",
            clausulas,
            info,
        )
        pdf.output(output_path)
        return output_path

    @staticmethod
    def gerar_contrato_som_boate_pdf(
        evento,
        cliente,
        modalidade="Som Ambiente e Boate",
        duracao_horas=5,
        horario_inicio="",
        horario_termino="",
        observacoes_equipamentos="",
        output_path="contrato_som_boate.pdf",
    ):
        info = PDFGenerator._dados_comuns_contrato(evento, cliente)
        mod_txt = (modalidade or "Som Ambiente e Boate").strip()
        horas = max(1, int(duracao_horas or 5))
        ini_txt = (horario_inicio or "").strip() or "a combinar"
        fim_txt = (horario_termino or "").strip() or "a combinar"
        obs_eq = (observacoes_equipamentos or "").strip()

        inclui_boate = "boate" in mod_txt.lower()
        desc_equip = (
            "sistema de áudio profissional, microfone(s), iluminação e efeitos de pista de dança, além de operador/DJ"
            if inclui_boate
            else "sistema de áudio profissional para sonorização ambiente, microfone(s) e operador técnico"
        )
        if obs_eq:
            desc_equip += f". Equipamentos / observações adicionais: {obs_eq}"

        clausulas = [
            (
                "CLÁUSULA 1ª - DO OBJETO E MODALIDADE",
                f"O objeto deste contrato é a prestação de serviços na modalidade {mod_txt}, incluindo {desc_equip}.",
            ),
            (
                "CLÁUSULA 2ª - DO HORÁRIO, DURAÇÃO E HORA EXTRA",
                f"Os serviços serão executados no período estimado das {ini_txt} às {fim_txt}, totalizando carga "
                f"horária de {horas} hora(s) de evento. Caso o evento ultrapasse o horário combinado, será cobrada "
                f"hora extra proporcional por hora ou fração excedente, mediante disponibilidade da equipe.",
            ),
            (
                "CLÁUSULA 3ª - DA INFRAESTRUTURA E SEGURANÇA DOS EQUIPAMENTOS",
                "É responsabilidade do(a) CONTRATANTE disponibilizar ponto de energia elétrica compatível (110V/220V) "
                "próximo ao local de montagem, bem como área coberta e protegida contra chuva, sol forte, goteiras "
                "ou umidade. A CONTRATADA reserva-se o direito de suspender ou interromper imediatamente a operação "
                "caso haja risco elétrico, climático ou estrutural que comprometa a segurança da equipe ou dos equipamentos.",
            ),
            (
                "CLÁUSULA 4ª - DO REPERTÓRIO E ROTEIRO MUSICAL",
                "O(A) CONTRATANTE deverá preencher previamente o roteiro musical do evento (músicas de entrada, "
                "cerimônia, valsa e preferências de pista) com antecedência mínima de 5 (cinco) dias. A execução "
                "sonora respeitará integralmente as normas de volume e a lei do silêncio vigentes no local do evento.",
            ),
            (
                "CLÁUSULA 5ª - DE AVARIAS POR TERCEIROS",
                "O(A) CONTRATANTE responsabiliza-se integralmente por eventuais danos causados aos equipamentos da "
                "CONTRATADA por convidados ou terceiros presentes no evento (como derramamento de bebidas, quedas, "
                "vandalismo ou manuseio indevido), obrigando-se ao ressarcimento do conserto ou reposição.",
            ),
            (
                "CLÁUSULA 6ª - DO PAGAMENTO, SINAL E CANCELAMENTO",
                f"O valor total dos serviços é de {info['valor_fmt']} ({info['valor_extenso']}), a ser pago via "
                f"{info['forma_pgto']}. A reserva da data somente é garantida mediante pagamento do sinal combinado, "
                f"devendo o saldo restante ser quitado até 7 (sete) dias antes do evento. Em caso de cancelamento "
                f"com menos de 15 (quinze) dias de antecedência, o sinal não será devolvido, podendo ser utilizado "
                f"para reagendamento único conforme disponibilidade da CONTRATADA.",
            ),
            (
                "CLÁUSULA 7ª - DO FORO",
                "Para dirimir quaisquer controvérsias oriundas deste contrato, as partes elegem o foro da Comarca "
                "de Timóteo - MG. E, por estarem de pleno acordo, assinam o presente instrumento em 02 (duas) vias "
                "de igual teor.",
            ),
        ]

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=18)
        pdf.set_margins(20, 18, 20)
        pdf.add_page()
        PDFGenerator._renderizar_cabecalho_e_assinaturas_contrato(
            pdf,
            "CONTRATO DE PRESTAÇÃO DE SERVIÇOS - SONORIZAÇÃO AMBIENTE E BOATE",
            clausulas,
            info,
        )
        pdf.output(output_path)
        return output_path