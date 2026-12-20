import flet as ft
import os
import re
import unicodedata
import urllib.parse
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from supabase import create_client
from src.database.sqlite_manager import DatabaseManager
from src.utils.pdf_generator import PDFGenerator
from src.utils.pdf_opener import abrir_ou_salvar_pdf
from src.utils.theme import ACCENT_LIGHT, BG_COLOR, CARD_BG, CARD_BORDER, PRIMARY, SECONDARY, TEXT_PRIMARY, TEXT_SECONDARY

try:
    from dotenv import load_dotenv
    _env_raiz = Path(__file__).resolve().parents[2] / ".env"
    if _env_raiz.exists():
        load_dotenv(dotenv_path=_env_raiz, override=False)
    else:
        load_dotenv(override=False)
except Exception:
    pass


def _sanitizar_nome_arquivo(texto: str) -> str:
    normalizado = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii")
    limpo = re.sub(r"[^A-Za-z0-9_-]", "", normalizado)
    return limpo or "Cliente"


def _upload_contrato_supabase(caminho_pdf: str, nome_storage: str):
    url = os.getenv("SUPABASE_URL", "https://ajmhcuejltjplcmrepud.supabase.co")
    key = os.getenv("SUPABASE_KEY", "sb_publishable_GMgIU-POKLmxI4B8nfS2zg_wG433qUS")
    if not url or not key:
        return None
    try:
        client = create_client(url, key)
        with open(caminho_pdf, "rb") as f:
            conteudo = f.read()
        client.storage.from_("contratos").upload(
            path=nome_storage,
            file=conteudo,
            file_options={"content-type": "application/pdf", "upsert": "true"},
        )
        return client.storage.from_("contratos").get_public_url(nome_storage)
    except Exception as ex:
        print(f"[CONTRATOS UPLOAD ERRO] Não foi possível enviar PDF ao Supabase Storage: {ex}")
        return None

class EventoDetalhesView(ft.Container):
    def __init__(self, app_page: ft.Page, db: DatabaseManager, evento: dict, on_back):
        super().__init__()
        self.main_page = app_page
        self.db = db
        self.evento = evento
        self.on_back = on_back
        self.expand = True
        self.padding = 20
        self.url_launcher = ft.UrlLauncher()

        self.lista_itens = ft.ListView(expand=True, spacing=10)
        
        header = ft.Row([
            ft.IconButton(icon=ft.Icons.ARROW_BACK, on_click=lambda e: self.on_back()),
            ft.Text(f"Evento: {evento['tipo_nome']}", size=20, weight=ft.FontWeight.BOLD, expand=True)
        ])

        info_evento = ft.Column([
            ft.Text(f"Cliente: {evento['cliente_nome']}", size=16),
            ft.Text(f"Data: {evento['data_evento'][:10]} | Status: {evento['status']}", size=14, color=ft.Colors.GREY_700),
        ])

        self.btn_add_item = ft.Button(
            content="Adicionar Móvel / Kit", 
            icon=ft.Icons.ADD_SHOPPING_CART,
            bgcolor=PRIMARY, 
            color=ft.Colors.WHITE,
            on_click=self.abrir_formulario_item
        )

        # --- ÁREA FINANCEIRA ---
        self.txt_valor_itens = ft.Text("R$ 0,00", size=14)
        self.txt_valor_adicional = ft.Text("R$ 0,00", size=14, color=ft.Colors.BLUE)
        self.txt_valor_total = ft.Text("R$ 0,00", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.GREEN_700)

        # Função para editar a taxa adicional
        async def editar_adicional(e):
            valor_atual = float(self.evento.get('valor_adicional', 0.0) or 0.0)
            campo_valor = ft.TextField(label="Valor Adicional (R$)", value=f"{valor_atual:.2f}".replace('.', ','), keyboard_type=ft.KeyboardType.NUMBER)

            def salvar_adicional(e):
                try:
                    novo_valor = float(campo_valor.value.replace(',', '.'))
                except ValueError:
                    novo_valor = 0.0
                
                self.db.conn.execute("UPDATE eventos SET valor_adicional = ? WHERE id = ?", (novo_valor, self.evento['id']))
                self.db.atualizar_valor_evento(self.evento['id'])
                
                # Atualiza a view atual
                self.evento = next((ev for ev in self.db.obter_eventos() if ev['id'] == self.evento['id']), self.evento)
                self.atualizar_resumo_financeiro()
                self.main_page.pop_dialog()

            self.main_page.show_dialog(ft.AlertDialog(
                title=ft.Text("Custo Adicional"),
                content=ft.Column([ft.Text("Ex: Gasolina, Frete, Hora Extra"), campo_valor]),
                actions=[
                    ft.TextButton("Cancelar", on_click=lambda e: self.main_page.pop_dialog()),
                    ft.Button("Salvar", on_click=salvar_adicional, bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE)
                ]
            ))

        self.painel_financeiro = ft.Container(
            content=ft.Column([
                ft.Text("Resumo Financeiro", size=16, weight=ft.FontWeight.BOLD, color=PRIMARY),
                ft.Row([ft.Text("Itens Alugados:"), self.txt_valor_itens], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Row([
                    ft.Text("Taxa Adicional:"), 
                    self.txt_valor_adicional,
                    ft.IconButton(icon=ft.Icons.EDIT, icon_size=16, on_click=editar_adicional, tooltip="Editar Adicional")
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Divider(),
                ft.Row([ft.Text("Total Final:", weight=ft.FontWeight.BOLD, size=16), self.txt_valor_total], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ]),
            bgcolor=ft.Colors.GREY_100,
            padding=15,
            border_radius=10,
            margin=ft.Margin.only(top=10, bottom=10)
        )

        async def _finalizar_e_abrir_contrato(caminho_pdf: str, nome_arquivo: str):
            caminho_absoluto = os.path.abspath(caminho_pdf)
            url_publica = _upload_contrato_supabase(caminho_absoluto, nome_arquivo)
            caminho_ou_url = url_publica if url_publica else caminho_absoluto
            self.db.salvar_contrato(evento['id'], caminho_ou_url)
            await abrir_ou_salvar_pdf(self.main_page, caminho_local=caminho_absoluto, url_publica=url_publica)

        def gerar_contrato(e):
            try:
                self.main_page.pop_dialog()
            except Exception:
                pass

            evento_atual = next((ev for ev in self.db.obter_eventos() if ev['id'] == evento['id']), self.evento)
            self.evento = evento_atual

            def _mascara_data_hora(ev_input):
                nums = re.sub(r"\D", "", ev_input.control.value or "")[:12]
                if len(nums) > 10:
                    res = f"{nums[:2]}/{nums[2:4]}/{nums[4:8]} {nums[8:10]}:{nums[10:]}"
                elif len(nums) > 8:
                    res = f"{nums[:2]}/{nums[2:4]}/{nums[4:8]} {nums[8:]}"
                elif len(nums) > 4:
                    res = f"{nums[:2]}/{nums[2:4]}/{nums[4:]}"
                elif len(nums) > 2:
                    res = f"{nums[:2]}/{nums[2:]}"
                else:
                    res = nums
                ev_input.control.value = res
                ev_input.control.update()

            def _mascara_hora(ev_input):
                nums = re.sub(r"\D", "", ev_input.control.value or "")[:4]
                ev_input.control.value = f"{nums[:2]}:{nums[2:]}" if len(nums) > 2 else nums
                ev_input.control.update()

            modelo_dd = ft.Dropdown(
                label="Modelo do Contrato",
                value="Decoracao",
                options=[
                    ft.dropdown.Option(key="Decoracao", text="Decoração Completa"),
                    ft.dropdown.Option(key="PegueMonte", text="Pegue e Monte"),
                    ft.dropdown.Option(key="Cerimonial", text="Apenas Cerimonial"),
                    ft.dropdown.Option(key="SomBoate", text="Som Ambiente / Boate"),
                ],
            )

            # Campos Pegue e Monte
            retirada_field = ft.TextField(
                label="Data/Hora de Retirada",
                hint_text="Ex: 20/12/2026 09:00 (opcional)",
                on_change=_mascara_data_hora,
                keyboard_type=ft.KeyboardType.NUMBER,
            )
            devolucao_field = ft.TextField(
                label="Data/Hora de Devolução",
                hint_text="Ex: 21/12/2026 11:00 (opcional)",
                on_change=_mascara_data_hora,
                keyboard_type=ft.KeyboardType.NUMBER,
            )
            grupo_pegue_monte = ft.Column([retirada_field, devolucao_field], spacing=8, visible=False)

            # Campos Cerimonial (pré-preenchidos com os dados de equipe do evento)
            qtd_cerim_ini = max(1, int(evento_atual.get("qtd_ajudantes") or 1))
            qtd_recep_ini = int(evento_atual.get("qtd_recepcionistas") or 0)
            chegada_ini = (evento_atual.get("horario_chegada_equipe") or "").strip()

            cerim_qtd_field = ft.TextField(
                label="Qtd. Cerimonialistas / Ajudantes",
                value=str(qtd_cerim_ini),
                keyboard_type=ft.KeyboardType.NUMBER,
            )
            cerim_recep_field = ft.TextField(
                label="Qtd. Recepcionistas",
                value=str(qtd_recep_ini),
                keyboard_type=ft.KeyboardType.NUMBER,
            )
            cerim_chegada_field = ft.TextField(
                label="Horário de Chegada da Equipe (HH:MM)",
                value=chegada_ini,
                hint_text="Ex: 14:00",
                on_change=_mascara_hora,
                keyboard_type=ft.KeyboardType.NUMBER,
            )
            cerim_duracao_field = ft.TextField(
                label="Duração do Evento (horas)",
                value="5",
                keyboard_type=ft.KeyboardType.NUMBER,
            )
            grupo_cerimonial = ft.Column(
                [cerim_qtd_field, cerim_recep_field, cerim_chegada_field, cerim_duracao_field],
                spacing=8,
                visible=False,
            )

            # Campos Som Ambiente / Boate
            som_modalidade_dd = ft.Dropdown(
                label="Modalidade",
                value="Som Ambiente e Boate",
                options=[
                    ft.dropdown.Option(key="Som Ambiente", text="Som Ambiente"),
                    ft.dropdown.Option(key="Boate", text="Boate"),
                    ft.dropdown.Option(key="Som Ambiente e Boate", text="Som Ambiente e Boate"),
                ],
            )
            som_duracao_field = ft.TextField(
                label="Duração (horas)",
                value="5",
                keyboard_type=ft.KeyboardType.NUMBER,
            )
            som_inicio_field = ft.TextField(
                label="Horário de Início (HH:MM)",
                hint_text="Ex: 19:00",
                on_change=_mascara_hora,
                keyboard_type=ft.KeyboardType.NUMBER,
            )
            som_fim_field = ft.TextField(
                label="Horário de Término (HH:MM)",
                hint_text="Ex: 00:00",
                on_change=_mascara_hora,
                keyboard_type=ft.KeyboardType.NUMBER,
            )
            som_obs_field = ft.TextField(
                label="Equipamentos / Observações (opcional)",
                hint_text="Ex: 2 caixas ativas, 2 microfones sem fio, iluminação LED",
                multiline=True,
                min_lines=2,
            )
            grupo_som = ft.Column(
                [som_modalidade_dd, som_duracao_field, som_inicio_field, som_fim_field, som_obs_field],
                spacing=8,
                visible=False,
            )

            def atualizar_campos_modelo(ev_sel):
                sel = modelo_dd.value or "Decoracao"
                grupo_pegue_monte.visible = sel == "PegueMonte"
                grupo_cerimonial.visible = sel == "Cerimonial"
                grupo_som.visible = sel == "SomBoate"
                self.main_page.update()

            modelo_dd.on_select = atualizar_campos_modelo

            async def confirmar_geracao(ev_click):
                self.main_page.pop_dialog()
                clientes = self.db.obter_clientes()
                cliente = next((c for c in clientes if c['id'] == evento['cliente_id']), None)

                if not cliente:
                    self.main_page.show_dialog(ft.AlertDialog(title=ft.Text("Erro"), content=ft.Text("Cliente não encontrado.")))
                    return

                itens = self.db.obter_itens_evento(evento['id'])
                self.evento['valor_total'] = self.db.calcular_valores_evento(evento['id'])[2]

                os.makedirs("contratos", exist_ok=True)
                primeiro_nome = _sanitizar_nome_arquivo(cliente['nome_completo'].split()[0])
                modelo = modelo_dd.value or "Decoracao"

                if modelo == "PegueMonte":
                    nome_arquivo = f"Contrato_PegueMonte_{primeiro_nome}_{evento['id'][:8]}.pdf"
                    caminho_saida = os.path.join("contratos", nome_arquivo)
                    caminho_pdf = PDFGenerator.gerar_contrato_pegue_e_monte_pdf(
                        evento=self.evento,
                        cliente=cliente,
                        itens=itens,
                        data_retirada=(retirada_field.value or "").strip(),
                        data_devolucao=(devolucao_field.value or "").strip(),
                        output_path=caminho_saida,
                    )
                elif modelo == "Cerimonial":
                    nome_arquivo = f"Contrato_Cerimonial_{primeiro_nome}_{evento['id'][:8]}.pdf"
                    caminho_saida = os.path.join("contratos", nome_arquivo)
                    qtd_c = int(re.sub(r"\D", "", cerim_qtd_field.value or "") or "1")
                    qtd_r = int(re.sub(r"\D", "", cerim_recep_field.value or "") or "0")
                    dur_c = int(re.sub(r"\D", "", cerim_duracao_field.value or "") or "5")
                    caminho_pdf = PDFGenerator.gerar_contrato_cerimonial_pdf(
                        evento=self.evento,
                        cliente=cliente,
                        qtd_cerimonialistas=qtd_c,
                        qtd_recepcionistas=qtd_r,
                        duracao_horas=dur_c,
                        horario_chegada=(cerim_chegada_field.value or "").strip(),
                        output_path=caminho_saida,
                    )
                elif modelo == "SomBoate":
                    nome_arquivo = f"Contrato_SomBoate_{primeiro_nome}_{evento['id'][:8]}.pdf"
                    caminho_saida = os.path.join("contratos", nome_arquivo)
                    dur_s = int(re.sub(r"\D", "", som_duracao_field.value or "") or "5")
                    caminho_pdf = PDFGenerator.gerar_contrato_som_boate_pdf(
                        evento=self.evento,
                        cliente=cliente,
                        modalidade=som_modalidade_dd.value or "Som Ambiente e Boate",
                        duracao_horas=dur_s,
                        horario_inicio=(som_inicio_field.value or "").strip(),
                        horario_termino=(som_fim_field.value or "").strip(),
                        observacoes_equipamentos=(som_obs_field.value or "").strip(),
                        output_path=caminho_saida,
                    )
                else:
                    nome_arquivo = f"Contrato_Decoracao_{primeiro_nome}_{evento['id'][:8]}.pdf"
                    caminho_saida = os.path.join("contratos", nome_arquivo)
                    caminho_pdf = PDFGenerator.gerar_contrato_pdf(self.evento, cliente, itens, caminho_saida)

                await _finalizar_e_abrir_contrato(caminho_pdf, nome_arquivo)

            dialog_modelo = ft.AlertDialog(
                title=ft.Text("Gerar Contrato PDF"),
                content=ft.Container(
                    content=ft.Column(
                        [
                            modelo_dd,
                            grupo_pegue_monte,
                            grupo_cerimonial,
                            grupo_som,
                        ],
                        tight=True,
                        scroll=ft.ScrollMode.AUTO,
                        spacing=10,
                    ),
                    width=400,
                ),
                actions=[
                    ft.TextButton("Cancelar", on_click=lambda _: self.main_page.pop_dialog()),
                    ft.Button(
                        content="Gerar Contrato",
                        icon=ft.Icons.DESCRIPTION,
                        bgcolor=ft.Colors.GREEN_700,
                        color=ft.Colors.WHITE,
                        on_click=confirmar_geracao,
                    ),
                ],
            )
            self.main_page.show_dialog(dialog_modelo)

        async def gerar_orcamento(e):
            clientes = self.db.obter_clientes()
            cliente = next((c for c in clientes if c['id'] == evento['cliente_id']), None)

            if not cliente:
                self.main_page.show_dialog(ft.AlertDialog(title=ft.Text("Erro"), content=ft.Text("Cliente não encontrado.")))
                return

            itens = self.db.obter_itens_evento(evento['id'])
            evento_atual = next((ev for ev in self.db.obter_eventos() if ev['id'] == evento['id']), self.evento)
            _, valor_adicional, valor_total = self.db.calcular_valores_evento(evento['id'])
            evento_atual['valor_adicional'] = valor_adicional
            evento_atual['valor_total'] = valor_total

            os.makedirs("orcamentos", exist_ok=True)
            primeiro_nome = _sanitizar_nome_arquivo(cliente['nome_completo'].split()[0])
            nome_arquivo = f"Orcamento_{primeiro_nome}_{evento['id'][:8]}.pdf"
            caminho_saida = os.path.join("orcamentos", nome_arquivo)

            caminho_pdf = PDFGenerator.gerar_orcamento_pdf(
                evento=evento_atual,
                cliente=cliente,
                itens=itens,
                validade_dias=7,
                output_path=caminho_saida,
            )
            caminho_absoluto = os.path.abspath(caminho_pdf)

            await abrir_ou_salvar_pdf(self.main_page, caminho_local=caminho_absoluto)

        btn_orcamento = ft.Button(
            content="Gerar Orçamento PDF",
            icon=ft.Icons.REQUEST_QUOTE,
            bgcolor=ft.Colors.BLUE_700,
            color=ft.Colors.WHITE,
            on_click=gerar_orcamento,
        )

        btn_contrato = ft.Button(
            content="Gerar Contrato PDF", 
            icon=ft.Icons.DESCRIPTION, 
            bgcolor=ft.Colors.GREEN_700, 
            color=ft.Colors.WHITE,
            on_click=gerar_contrato
        )

        acoes_pdf = ft.Row([btn_orcamento, btn_contrato], wrap=True, spacing=10)

        async def copiar_resumo(e):
            texto, _ = self.montar_resumo_whatsapp()
            await ft.Clipboard().set(texto)
            self.main_page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text("Resumo copiado!"),
                    content=ft.Text("O resumo do evento foi copiado para a área de transferência."),
                    actions=[ft.TextButton("OK", on_click=lambda _: self.main_page.pop_dialog())],
                )
            )

        async def enviar_whatsapp(e):
            texto, telefone_limpo = self.montar_resumo_whatsapp()
            texto_codificado = urllib.parse.quote(texto)
            if telefone_limpo:
                if telefone_limpo.startswith("55") and len(telefone_limpo) in (12, 13):
                    wa_url = f"https://wa.me/{telefone_limpo}?text={texto_codificado}"
                else:
                    wa_url = f"https://wa.me/55{telefone_limpo}?text={texto_codificado}"
            else:
                wa_url = f"https://wa.me/?text={texto_codificado}"

            try:
                if hasattr(self.main_page, "launch_url"):
                    await self.main_page.launch_url(wa_url)
                else:
                    await self.url_launcher.launch_url(wa_url)
            except Exception:
                webbrowser.open(wa_url)

        async def adicionar_google_agenda(e):
            url = self.montar_url_google_agenda()
            try:
                if hasattr(self.main_page, "launch_url"):
                    await self.main_page.launch_url(url)
                else:
                    await self.url_launcher.launch_url(url)
            except Exception:
                webbrowser.open(url)

        self.btn_copiar_resumo = ft.Button(
            content="Copiar Resumo",
            icon=ft.Icons.COPY,
            bgcolor=ft.Colors.BLUE_600,
            color=ft.Colors.WHITE,
            on_click=copiar_resumo,
        )

        self.btn_whatsapp_resumo = ft.Button(
            content="Enviar no WhatsApp",
            icon=ft.Icons.CHAT,
            bgcolor=ft.Colors.TEAL_600,
            color=ft.Colors.WHITE,
            on_click=enviar_whatsapp,
        )

        self.btn_google_agenda = ft.Button(
            content="Google Agenda",
            icon=ft.Icons.CALENDAR_MONTH,
            bgcolor=ft.Colors.INDIGO_600,
            color=ft.Colors.WHITE,
            on_click=adicionar_google_agenda,
        )

        acoes_resumo = ft.Row(
            [self.btn_copiar_resumo, self.btn_whatsapp_resumo, self.btn_google_agenda],
            wrap=True,
            spacing=10,
        )

        self.txt_progresso_checklist = ft.Text(
            "Devolvidos: 0/0",
            size=12,
            weight=ft.FontWeight.BOLD,
            color=ft.Colors.GREEN_800,
        )
        self.badge_progresso = ft.Container(
            content=self.txt_progresso_checklist,
            bgcolor=ft.Colors.GREEN_50,
            border=ft.Border.all(1, ft.Colors.GREEN_200),
            border_radius=12,
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
        )

        # --- CARD EQUIPE E MONTAGEM ---
        self.txt_equipe_qtd = ft.Text("", size=13, color=ft.Colors.GREY_800)
        self.txt_equipe_horario = ft.Text("", size=13, color=ft.Colors.GREY_800)
        self.txt_equipe_obs = ft.Text("", size=12, italic=True, color=ft.Colors.GREY_700, visible=False)

        self.btn_editar_equipe = ft.Button(
            content="Editar Equipe",
            icon=ft.Icons.GROUPS,
            bgcolor=PRIMARY,
            color=ft.Colors.WHITE,
            on_click=self.abrir_modal_equipe,
        )

        self.card_equipe = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.GROUPS, color=PRIMARY, size=22),
                            ft.Text("Equipe e Montagem", size=16, weight=ft.FontWeight.BOLD, color=PRIMARY, expand=True),
                            self.btn_editar_equipe,
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    self.txt_equipe_qtd,
                    self.txt_equipe_horario,
                    self.txt_equipe_obs,
                ],
                spacing=6,
            ),
            bgcolor=BG_COLOR,
            border=ft.Border.all(1, CARD_BORDER),
            border_radius=10,
            padding=ft.Padding.symmetric(horizontal=14, vertical=12),
            margin=ft.Margin.only(bottom=8),
        )

        self.content = ft.Column([
            header,
            ft.Divider(),
            info_evento,
            ft.Divider(),
            ft.Row(
                [
                    ft.Text("Decoração Alugada", size=18, weight=ft.FontWeight.BOLD, expand=True),
                    self.badge_progresso,
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            self.lista_itens,
            self.btn_add_item,
            self.card_equipe,
            self.painel_financeiro,
            acoes_pdf,
            ft.Container(height=6),
            ft.Text("Resumo para WhatsApp", size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.GREY_700),
            acoes_resumo,
        ], expand=True, scroll=ft.ScrollMode.AUTO)

        self.atualizar_card_equipe(atualizar_pagina=False)
        self.carregar_itens()

    def atualizar_card_equipe(self, atualizar_pagina: bool = True):
        ev = next((e for e in self.db.obter_eventos() if e["id"] == self.evento["id"]), self.evento)
        self.evento = ev
        qtd_aj = int(ev.get("qtd_ajudantes") or 0)
        qtd_rec = int(ev.get("qtd_recepcionistas") or 0)
        horario = (ev.get("horario_chegada_equipe") or "").strip()
        obs = (ev.get("observacoes_montagem") or "").strip()

        self.txt_equipe_qtd.value = f"Ajudantes: {qtd_aj}  |  Recepcionistas: {qtd_rec}"
        self.txt_equipe_horario.value = f"Horário de Chegada: {horario if horario else 'Não definido'}"
        if obs:
            self.txt_equipe_obs.value = f"Obs. Montagem: {obs}"
            self.txt_equipe_obs.visible = True
        else:
            self.txt_equipe_obs.value = ""
            self.txt_equipe_obs.visible = False

        if atualizar_pagina:
            self.main_page.update()

    @staticmethod
    def _formatar_hora_equipe(e):
        nums = re.sub(r"\D", "", e.control.value or "")[:4]
        valido = True
        if len(nums) >= 2 and int(nums[:2]) > 23:
            valido = False
        if len(nums) >= 4 and int(nums[2:4]) > 59:
            valido = False
        e.control.value = f"{nums[:2]}:{nums[2:]}" if len(nums) > 2 else nums
        e.control.error_text = "Hora inválida" if not valido else None
        e.control.update()

    def abrir_modal_equipe(self, e):
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        ev = next((item for item in self.db.obter_eventos() if item["id"] == self.evento["id"]), self.evento)
        ajudantes_field = ft.TextField(
            label="Quantidade de Ajudantes",
            value=str(int(ev.get("qtd_ajudantes") or 0)),
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        recep_field = ft.TextField(
            label="Quantidade de Recepcionistas",
            value=str(int(ev.get("qtd_recepcionistas") or 0)),
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        horario_field = ft.TextField(
            label="Horário de Chegada da Equipe (HH:MM)",
            value=(ev.get("horario_chegada_equipe") or "").strip(),
            hint_text="Ex: 14:00",
            on_change=self._formatar_hora_equipe,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        obs_field = ft.TextField(
            label="Observações de Montagem / Desmontagem",
            value=(ev.get("observacoes_montagem") or "").strip(),
            hint_text="Ex: Subir escada estreita, levar extensão de 10m",
            multiline=True,
            min_lines=3,
        )

        def salvar_equipe(ev_click):
            try:
                qtd_aj = max(0, int(re.sub(r"\D", "", ajudantes_field.value or "") or "0"))
                qtd_rec = max(0, int(re.sub(r"\D", "", recep_field.value or "") or "0"))
            except ValueError:
                qtd_aj, qtd_rec = 0, 0

            horario_val = (horario_field.value or "").strip()
            if horario_val:
                nums = re.sub(r"\D", "", horario_val)
                if len(nums) != 4 or int(nums[:2]) > 23 or int(nums[2:4]) > 59:
                    horario_field.error_text = "Informe no formato HH:MM"
                    self.main_page.update()
                    return
                horario_val = f"{nums[:2]}:{nums[2:]}"

            self.db.atualizar_equipe_evento(
                self.evento["id"],
                qtd_aj,
                qtd_rec,
                horario_val,
                obs_field.value or "",
            )
            self.main_page.pop_dialog()
            self.atualizar_card_equipe()

        dialog = ft.AlertDialog(
            title=ft.Text("Equipe e Montagem"),
            content=ft.Column(
                [ajudantes_field, recep_field, horario_field, obs_field],
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                spacing=10,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: self.main_page.pop_dialog()),
                ft.Button(
                    content="Salvar",
                    icon=ft.Icons.SAVE,
                    bgcolor=PRIMARY,
                    color=ft.Colors.WHITE,
                    on_click=salvar_equipe,
                ),
            ],
        )
        self.main_page.show_dialog(dialog)

    @staticmethod
    def _formatar_moeda(valor) -> str:
        num = float(valor or 0.0)
        return f"R$ {num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    @staticmethod
    def _formatar_data_hora(data_str: str) -> str:
        if not data_str:
            return "A definir"
        raw = str(data_str).strip()
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"):
            try:
                dt = datetime.strptime(raw[:19], fmt)
                return dt.strftime("%d/%m/%Y às %H:%M")
            except ValueError:
                continue
        try:
            dt = datetime.fromisoformat(raw)
            if "T" in raw or ":" in raw:
                return dt.strftime("%d/%m/%Y às %H:%M")
            return dt.strftime("%d/%m/%Y")
        except Exception:
            if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
                p = raw[:10].split("-")
                return f"{p[2]}/{p[1]}/{p[0]}"
            return raw

    @staticmethod
    def _montar_endereco(origem: dict) -> str:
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

    def montar_resumo_whatsapp(self):
        # Atualiza dados do evento, cliente, itens e financeiro
        evento_atual = next(
            (ev for ev in self.db.obter_eventos() if ev["id"] == self.evento["id"]),
            self.evento,
        )
        clientes = self.db.obter_clientes()
        cliente = next((c for c in clientes if c["id"] == evento_atual.get("cliente_id")), None)
        itens = self.db.obter_itens_evento(evento_atual["id"])

        _, _, valor_total = self.db.calcular_valores_evento(evento_atual["id"])

        cursor = self.db.conn.cursor()
        cursor.execute(
            "SELECT valor_recebido FROM financeiro WHERE evento_id = ?",
            (evento_atual["id"],),
        )
        fin = cursor.fetchone()
        valor_recebido = float(fin[0] or 0.0) if fin else 0.0
        saldo_restante = max(0.0, valor_total - valor_recebido)

        evento_tem_logradouro = bool(
            (evento_atual.get("endereco_rua") or "").strip()
            or (evento_atual.get("endereco_bairro") or "").strip()
        )
        cliente_tem_logradouro = bool(
            cliente
            and (
                (cliente.get("endereco_rua") or "").strip()
                or (cliente.get("endereco_bairro") or "").strip()
            )
        )
        if evento_tem_logradouro:
            local = self._montar_endereco(evento_atual)
        elif cliente_tem_logradouro:
            local = self._montar_endereco(cliente)
        else:
            local = self._montar_endereco(evento_atual) or self._montar_endereco(cliente) or "A definir"
        data_fmt = self._formatar_data_hora(evento_atual.get("data_evento"))
        cliente_nome = evento_atual.get("cliente_nome") or (cliente["nome_completo"] if cliente else "Cliente")
        tipo_nome = evento_atual.get("tipo_nome") or "Evento"

        linhas = [
            "*Lu Art' Fest - Resumo do Evento*",
            "",
            f"*Cliente:* {cliente_nome}",
            f"*Tipo de Evento:* {tipo_nome}",
            f"*Data e Horário:* {data_fmt}",
            f"*Local:* {local}",
            "",
            "*Itens / Kits Locados:*",
        ]

        if itens:
            for item in itens:
                tag_kit = " (Kit)" if item.get("is_kit") else ""
                linhas.append(f"• {item['quantidade_alugada']}x {item['nome_item']}{tag_kit}")
                for comp in item.get("composicao") or []:
                    linhas.append(f"   - {comp['quantidade']}x {comp['nome_item']}")
        else:
            linhas.append("• Nenhum item adicionado.")

        qtd_aj = int(evento_atual.get("qtd_ajudantes") or 0)
        qtd_rec = int(evento_atual.get("qtd_recepcionistas") or 0)
        horario_eq = (evento_atual.get("horario_chegada_equipe") or "").strip()
        obs_mont = (evento_atual.get("observacoes_montagem") or "").strip()
        if qtd_aj > 0 or qtd_rec > 0 or horario_eq or obs_mont:
            linhas.append("")
            linhas.append("*Equipe e Montagem:*")
            if qtd_aj > 0 or qtd_rec > 0:
                linhas.append(f"• Ajudantes: {qtd_aj} | Recepcionistas: {qtd_rec}")
            if horario_eq:
                linhas.append(f"• Chegada da Equipe: {horario_eq}")
            if obs_mont:
                linhas.append(f"• Obs.: {obs_mont}")

        linhas.extend(
            [
                "",
                "*Financeiro:*",
                f"• Valor Total: {self._formatar_moeda(valor_total)}",
                f"• Valor já Recebido: {self._formatar_moeda(valor_recebido)}",
                f"• Saldo Restante: {self._formatar_moeda(saldo_restante)}",
            ]
        )

        telefone_limpo = re.sub(r"\D", "", (cliente.get("telefone") or "") if cliente else "")
        return "\n".join(linhas), telefone_limpo

    @staticmethod
    def _formatar_dates_google_calendar(data_str: str) -> str:
        """Converte data_evento para YYYYMMDDTHHMMSS/YYYYMMDDTHHMMSS (+4h) ou YYYYMMDD/YYYYMMDD."""
        if not data_str:
            return ""
        raw = str(data_str).strip()
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"):
            try:
                inicio = datetime.strptime(raw[:19], fmt)
                fim = inicio + timedelta(hours=4)
                return f"{inicio.strftime('%Y%m%dT%H%M%S')}/{fim.strftime('%Y%m%dT%H%M%S')}"
            except ValueError:
                continue
        try:
            dt = datetime.fromisoformat(raw)
            if "T" in raw or ":" in raw:
                fim = dt + timedelta(hours=4)
                return f"{dt.strftime('%Y%m%dT%H%M%S')}/{fim.strftime('%Y%m%dT%H%M%S')}"
            dia = dt.strftime("%Y%m%d")
            return f"{dia}/{dia}"
        except Exception:
            if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
                dia = raw[:10].replace("-", "")
                return f"{dia}/{dia}"
            return ""

    def montar_url_google_agenda(self) -> str:
        evento_atual = next(
            (ev for ev in self.db.obter_eventos() if ev["id"] == self.evento["id"]),
            self.evento,
        )
        clientes = self.db.obter_clientes()
        cliente = next((c for c in clientes if c["id"] == evento_atual.get("cliente_id")), None)
        itens = self.db.obter_itens_evento(evento_atual["id"])

        cliente_nome = evento_atual.get("cliente_nome") or (cliente["nome_completo"] if cliente else "Cliente")
        cliente_tel = (cliente.get("telefone") if cliente else "") or "Não informado"
        tipo_nome = evento_atual.get("tipo_nome") or "Evento"
        status = evento_atual.get("status") or "Orçamento"

        evento_tem_logradouro = bool(
            (evento_atual.get("endereco_rua") or "").strip()
            or (evento_atual.get("endereco_bairro") or "").strip()
        )
        cliente_tem_logradouro = bool(
            cliente
            and (
                (cliente.get("endereco_rua") or "").strip()
                or (cliente.get("endereco_bairro") or "").strip()
            )
        )
        if evento_tem_logradouro:
            local = self._montar_endereco(evento_atual)
        elif cliente_tem_logradouro:
            local = self._montar_endereco(cliente)
        else:
            local = self._montar_endereco(evento_atual) or self._montar_endereco(cliente) or ""

        linhas_detalhes = [
            f"Cliente: {cliente_nome}",
            f"Telefone: {cliente_tel}",
            f"Status: {status}",
            "",
            "Itens / Kits Locados:",
        ]
        if itens:
            for item in itens:
                tag_kit = " (Kit)" if item.get("is_kit") else ""
                linhas_detalhes.append(f"- {item['quantidade_alugada']}x {item['nome_item']}{tag_kit}")
                for comp in item.get("composicao") or []:
                    linhas_detalhes.append(f"   * {comp['quantidade']}x {comp['nome_item']}")
        else:
            linhas_detalhes.append("- Nenhum item adicionado.")

        qtd_aj = int(evento_atual.get("qtd_ajudantes") or 0)
        qtd_rec = int(evento_atual.get("qtd_recepcionistas") or 0)
        horario_eq = (evento_atual.get("horario_chegada_equipe") or "").strip()
        obs_mont = (evento_atual.get("observacoes_montagem") or "").strip()
        if qtd_aj > 0 or qtd_rec > 0 or horario_eq or obs_mont:
            linhas_detalhes.append("")
            linhas_detalhes.append("Equipe e Montagem:")
            if qtd_aj > 0 or qtd_rec > 0:
                linhas_detalhes.append(f"- Ajudantes: {qtd_aj} | Recepcionistas: {qtd_rec}")
            if horario_eq:
                linhas_detalhes.append(f"- Horário de Chegada: {horario_eq}")
            if obs_mont:
                linhas_detalhes.append(f"- Obs.: {obs_mont}")

        params = {
            "action": "TEMPLATE",
            "text": f"Lu Art' Fest - {tipo_nome} ({cliente_nome})",
            "location": local,
            "details": "\n".join(linhas_detalhes),
        }
        dates_param = self._formatar_dates_google_calendar(evento_atual.get("data_evento"))
        if dates_param:
            params["dates"] = dates_param

        return "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode(params)

    def atualizar_resumo_financeiro(self):
        total_itens, valor_adicional, total_final = self.db.calcular_valores_evento(self.evento['id'])
        
        self.txt_valor_itens.value = f"R$ {total_itens:.2f}".replace('.', ',')
        self.txt_valor_adicional.value = f"R$ {valor_adicional:.2f}".replace('.', ',')
        self.txt_valor_total.value = f"R$ {total_final:.2f}".replace('.', ',')
        self.main_page.update()

    @staticmethod
    def _cor_status_entrega(status: str):
        mapa = {
            "Pendente": ft.Colors.GREY_600,
            "Separado": ft.Colors.BLUE_600,
            "Entregue": ft.Colors.AMBER_700,
            "Devolvido": ft.Colors.GREEN_600,
            "Com Avaria": ft.Colors.RED_600,
        }
        return mapa.get(status, ft.Colors.GREY_600)

    def abrir_modal_checklist(self, item_evento: dict):
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        status_atual = item_evento.get("status_entrega") or "Pendente"
        obs_atual = item_evento.get("observacao_devolucao") or ""

        opcoes_status = ["Pendente", "Separado", "Entregue", "Devolvido", "Com Avaria"]
        status_dd = ft.Dropdown(
            label="Status de Retirada / Devolução",
            value=status_atual if status_atual in opcoes_status else "Pendente",
            options=[ft.DropdownOption(key=st, text=st) for st in opcoes_status],
        )

        obs_field = ft.TextField(
            label="Observação da Devolução (opcional)",
            value=obs_atual,
            multiline=True,
            min_lines=2,
            hint_text="Ex: 1 bandeja voltou lascada ou Faltou 1 pé da mesa",
        )

        def salvar_checklist(e):
            self.db.atualizar_status_item_evento(
                item_evento["id"],
                status_dd.value or "Pendente",
                obs_field.value or "",
            )
            self.main_page.pop_dialog()
            self.carregar_itens()

        dialog = ft.AlertDialog(
            title=ft.Text(f"Checklist: {item_evento['nome_item']}"),
            content=ft.Column(
                [
                    ft.Text(f"Quantidade locada: {item_evento['quantidade_alugada']} un.", size=13, color=ft.Colors.GREY_700),
                    status_dd,
                    obs_field,
                ],
                tight=True,
                spacing=12,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.main_page.pop_dialog()),
                ft.Button(
                    content="Salvar",
                    icon=ft.Icons.CHECK,
                    on_click=salvar_checklist,
                    bgcolor=PRIMARY,
                    color=ft.Colors.WHITE,
                ),
            ],
        )
        self.main_page.show_dialog(dialog)

    def carregar_itens(self):
        self.lista_itens.controls.clear()
        itens = self.db.obter_itens_evento(self.evento['id'])

        total_itens_lista = len(itens)
        total_devolvidos = sum(1 for i in itens if (i.get("status_entrega") or "Pendente") == "Devolvido")
        self.txt_progresso_checklist.value = f"Devolvidos: {total_devolvidos}/{total_itens_lista}"

        for ite in itens:
            valor_unitario = ite.get('valor_aluguel', 0.0) or 0.0
            subtotal = valor_unitario * ite['quantidade_alugada']
            status_entrega = ite.get("status_entrega") or "Pendente"
            obs_devolucao = (ite.get("observacao_devolucao") or "").strip()
            cor_badge = self._cor_status_entrega(status_entrega)

            badge_status = ft.Container(
                content=ft.Text(status_entrega, size=11, color=ft.Colors.WHITE, weight=ft.FontWeight.BOLD),
                bgcolor=cor_badge,
                border_radius=6,
                padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                on_click=lambda e, item=ite: self.abrir_modal_checklist(item),
                tooltip="Clique para atualizar status de entrega/devolução",
            )

            col_info = [
                ft.Row(
                    [
                        ft.Text(f"{ite['quantidade_alugada']}x {ite['nome_item']}", weight=ft.FontWeight.BOLD, expand=True),
                        badge_status,
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    spacing=6,
                ),
                ft.Text(f"R$ {subtotal:.2f}".replace('.', ','), color=ft.Colors.GREEN_700, size=12),
            ]

            if obs_devolucao:
                col_info.append(
                    ft.Container(
                        content=ft.Text(
                            f"Obs.: {obs_devolucao}",
                            size=12,
                            color=ft.Colors.RED_800 if status_entrega == "Com Avaria" else ft.Colors.AMBER_900,
                            weight=ft.FontWeight.W_600,
                        ),
                        bgcolor=ft.Colors.RED_50 if status_entrega == "Com Avaria" else ft.Colors.AMBER_50,
                        border=ft.Border.all(
                            1,
                            ft.Colors.RED_200 if status_entrega == "Com Avaria" else ft.Colors.AMBER_200,
                        ),
                        border_radius=6,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                    )
                )

            self.lista_itens.controls.append(
                ft.Container(
                    content=ft.Row([
                        ft.Icon(ft.Icons.CATEGORY if ite['is_kit'] else ft.Icons.INVENTORY_2, color=PRIMARY),
                        ft.Column(col_info, expand=True, spacing=4),
                        ft.IconButton(
                            icon=ft.Icons.FACT_CHECK,
                            icon_color=ft.Colors.BLUE_600,
                            tooltip="Checklist de retirada/devolução",
                            on_click=lambda e, item=ite: self.abrir_modal_checklist(item),
                        ),
                        ft.IconButton(icon=ft.Icons.DELETE, icon_color=ft.Colors.RED_400, 
                                      data=ite['id'], on_click=self.remover_item)
                    ]),
                    padding=10,
                    bgcolor=CARD_BG,
                    border_radius=8,
                    border=ft.Border.all(1, CARD_BORDER)
                )
            )
            
        if not self.lista_itens.controls:
            self.lista_itens.controls.append(ft.Text("Nenhum item adicionado.", italic=True, color=ft.Colors.GREY_500))
        
        # Atualiza o valor do contrato no banco toda vez que a lista é recarregada
        self.db.atualizar_valor_evento(self.evento['id'])
        self.atualizar_resumo_financeiro()

    def remover_item(self, e):
        self.db.remover_item_evento(e.control.data)
        self.carregar_itens()

    def abrir_formulario_item(self, e):
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        itens_inventario = self.db.obter_inventario()
        if not itens_inventario:
            self.main_page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text("Aviso"),
                    content=ft.Text("Cadastre itens no inventário primeiro."),
                    actions=[ft.TextButton("OK", on_click=lambda _: self.main_page.pop_dialog())],
                )
            )
            return

        # Estado compartilhado entre as abas Kits Pegue e Monte e Itens Avulsos
        selecionados = {item["id"]: 0 for item in itens_inventario}
        mapa_is_kit = {item["id"]: bool(item.get("is_kit")) for item in itens_inventario}
        composicoes_kits = {
            item["id"]: self.db.obter_composicao_kit(item["id"])
            for item in itens_inventario
            if item.get("is_kit")
        }

        tem_kits = any(mapa_is_kit.values())
        estado_filtro = {"aba": "kits" if tem_kits else "avulsos"}
        textos_qtd = {}

        lista_add = ft.ListView(expand=True, spacing=8)
        erro_text = ft.Text("", color=ft.Colors.RED_600, size=12, weight=ft.FontWeight.BOLD)

        def atualizar_botoes_filtro():
            qtd_kits_sel = sum(1 for item_id, q in selecionados.items() if q > 0 and mapa_is_kit.get(item_id))
            qtd_avulsos_sel = sum(1 for item_id, q in selecionados.items() if q > 0 and not mapa_is_kit.get(item_id))

            aba = estado_filtro["aba"]
            btn_filtro_kits.content = f"Kits ({qtd_kits_sel})"
            btn_filtro_kits.bgcolor = PRIMARY if aba == "kits" else ACCENT_LIGHT
            btn_filtro_kits.color = ft.Colors.WHITE if aba == "kits" else TEXT_PRIMARY

            btn_filtro_avulsos.content = f"Avulsos ({qtd_avulsos_sel})"
            btn_filtro_avulsos.bgcolor = PRIMARY if aba == "avulsos" else ACCENT_LIGHT
            btn_filtro_avulsos.color = ft.Colors.WHITE if aba == "avulsos" else TEXT_PRIMARY

        def alterar_qtd(item_id, delta):
            nova_qtd = max(0, selecionados[item_id] + delta)
            selecionados[item_id] = nova_qtd
            if item_id in textos_qtd:
                textos_qtd[item_id].value = str(nova_qtd)
            atualizar_botoes_filtro()
            self.main_page.update()

        campo_busca = ft.TextField(
            label="Buscar por nome",
            prefix_icon=ft.Icons.SEARCH,
            dense=True,
            border_radius=8,
            on_change=lambda _: renderizar_lista(),
        )

        def renderizar_lista(atualizar_pagina: bool = True):
            lista_add.controls.clear()
            textos_qtd.clear()

            aba = estado_filtro["aba"]
            termo = (campo_busca.value or "").strip().lower()

            itens_filtrados = [
                it
                for it in itens_inventario
                if (bool(it.get("is_kit")) if aba == "kits" else not bool(it.get("is_kit")))
                and (not termo or termo in (it.get("nome_item") or "").lower())
            ]

            for item in itens_filtrados:
                qtd_atual = selecionados[item["id"]]
                txt_qtd = ft.Text(
                    str(qtd_atual),
                    size=15,
                    width=28,
                    text_align=ft.TextAlign.CENTER,
                    weight=ft.FontWeight.BOLD,
                )
                textos_qtd[item["id"]] = txt_qtd

                valor_fmt = self._formatar_moeda(item.get("valor_aluguel"))
                eh_kit = bool(item.get("is_kit"))

                titulo_controls = [
                    ft.Text(item["nome_item"], weight=ft.FontWeight.BOLD, size=13, expand=True),
                ]
                if eh_kit:
                    titulo_controls.append(
                        ft.Container(
                            content=ft.Text("KIT", size=9, color=PRIMARY, weight=ft.FontWeight.BOLD),
                            bgcolor=ACCENT_LIGHT,
                            padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                            border_radius=4,
                        )
                    )

                info_col = [
                    ft.Row(titulo_controls, spacing=6),
                    ft.Text(f"{valor_fmt} | Disp: {item['quantidade_total']}", size=11, color=TEXT_SECONDARY),
                ]

                if eh_kit:
                    comp = composicoes_kits.get(item["id"]) or []
                    if comp:
                        resumo_pecas = ", ".join(f"{c['quantidade']}x {c['nome_item']}" for c in comp)
                        info_col.append(
                            ft.Text(f"Peças: {resumo_pecas}", size=10, color=TEXT_SECONDARY, italic=True)
                        )

                linha = ft.Container(
                    content=ft.Row(
                        [
                            ft.Column(info_col, expand=True, spacing=2),
                            ft.Row(
                                [
                                    ft.IconButton(
                                        icon=ft.Icons.REMOVE_CIRCLE_OUTLINE,
                                        icon_color=ft.Colors.RED_400,
                                        on_click=lambda ev, i=item["id"]: alterar_qtd(i, -1),
                                    ),
                                    txt_qtd,
                                    ft.IconButton(
                                        icon=ft.Icons.ADD_CIRCLE_OUTLINE,
                                        icon_color=ft.Colors.GREEN_600,
                                        on_click=lambda ev, i=item["id"]: alterar_qtd(i, 1),
                                    ),
                                ],
                                spacing=0,
                            ),
                        ]
                    ),
                    padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                    bgcolor=BG_COLOR if qtd_atual > 0 else CARD_BG,
                    border_radius=8,
                    border=ft.Border.all(1, PRIMARY if qtd_atual > 0 else CARD_BORDER),
                )
                lista_add.controls.append(linha)

            if not lista_add.controls:
                msg_vazio = (
                    "Nenhum kit Pegue e Monte encontrado."
                    if aba == "kits"
                    else "Nenhum item avulso encontrado."
                )
                lista_add.controls.append(ft.Text(msg_vazio, italic=True, color=TEXT_SECONDARY, size=12))

            atualizar_botoes_filtro()
            if atualizar_pagina:
                self.main_page.update()

        def selecionar_aba(nova_aba: str):
            estado_filtro["aba"] = nova_aba
            renderizar_lista()

        btn_filtro_kits = ft.Button(
            content="Kits (0)",
            icon=ft.Icons.CARD_GIFTCARD,
            expand=True,
            on_click=lambda _: selecionar_aba("kits"),
        )
        btn_filtro_avulsos = ft.Button(
            content="Avulsos (0)",
            icon=ft.Icons.INVENTORY_2,
            expand=True,
            on_click=lambda _: selecionar_aba("avulsos"),
        )

        renderizar_lista(atualizar_pagina=False)

        def salvar_carrinho(ev):
            erro_text.value = ""

            total_selecionado = sum(selecionados.values())
            if total_selecionado == 0:
                erro_text.value = "Selecione pelo menos um kit ou item avulso."
                self.main_page.update()
                return

            data_ini = self.evento["data_evento"]
            data_fim = self.evento.get("data_desmontagem") or data_ini

            # Valida disponibilidade de todos os kits e itens avulsos selecionados
            for item_id, qtd in selecionados.items():
                if qtd > 0:
                    ok, msg = self.db.verificar_disponibilidade(item_id, self.evento["id"], data_ini, data_fim, qtd)
                    if not ok:
                        nome_item = next((i["nome_item"] for i in itens_inventario if i["id"] == item_id), "Item")
                        erro_text.value = f"Erro em '{nome_item}': {msg}"
                        self.main_page.update()
                        return

            # Adiciona todos (Kits + Avulsos) ao evento de uma só vez
            for item_id, qtd in selecionados.items():
                if qtd > 0:
                    self.db.adicionar_item_evento(self.evento["id"], item_id, qtd)

            self.main_page.pop_dialog()
            self.carregar_itens()

        dialog = ft.AlertDialog(
            title=ft.Text("Adicionar Decoração ao Evento"),
            content=ft.Container(
                content=ft.Column(
                    [
                        ft.Row([btn_filtro_kits, btn_filtro_avulsos], spacing=8),
                        campo_busca,
                        lista_add,
                        erro_text,
                    ],
                    spacing=8,
                ),
                width=420,
                height=470,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: self.main_page.pop_dialog()),
                ft.Button(
                    content="Adicionar Tudo ao Evento",
                    on_click=salvar_carrinho,
                    bgcolor=ft.Colors.GREEN_600,
                    color=ft.Colors.WHITE,
                    icon=ft.Icons.ADD_SHOPPING_CART,
                ),
            ],
        )

        self.main_page.show_dialog(dialog)