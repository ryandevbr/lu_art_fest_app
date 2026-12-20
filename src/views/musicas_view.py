import flet as ft
import json
import os
import re
import urllib.parse
import webbrowser
from src.database.sqlite_manager import DatabaseManager
from src.utils.musicas_config import (
    ESTILOS_BOATE,
    normalizar_respostas,
    obter_campos_por_tipo,
)
from src.utils.pdf_generator import PDFGenerator
from src.utils.pdf_opener import abrir_ou_salvar_pdf
from src.utils.theme import BG_COLOR, CARD_BG, CARD_BORDER, PRIMARY, TEXT_PRIMARY, TEXT_SECONDARY


class MusicasView(ft.Container):
    def __init__(self, app_page: ft.Page, db: DatabaseManager, on_mudar_conteudo):
        super().__init__()
        self.main_page = app_page
        self.db = db
        self.on_mudar_conteudo = on_mudar_conteudo
        self.expand = True

        self.lista_eventos = ft.ListView(expand=True, spacing=10, padding=10)

        self.content = ft.Column(
            [
                ft.Text("Roteiros Musicais", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                ft.Text("Selecione um evento para gerenciar as músicas.", color=TEXT_SECONDARY),
                ft.Divider(),
                self.lista_eventos,
            ],
            expand=True,
        )

        self.carregar_eventos()

    def carregar_eventos(self):
        self.lista_eventos.controls.clear()
        eventos = self.db.obter_eventos()

        for ev in eventos:
            data_str = ev["data_evento"][:10] if ev["data_evento"] else "Sem data"

            form_existente = self.db.obter_formulario_som(ev["id"])
            status_musica = "Preenchido" if form_existente and form_existente["respostas_json"] else "Pendente"
            cor_status = ft.Colors.GREEN if status_musica == "Preenchido" else ft.Colors.RED

            card = ft.Container(
                content=ft.ListTile(
                    leading=ft.Icon(ft.Icons.MUSIC_NOTE, color=PRIMARY, size=30),
                    title=ft.Text(f"{ev['tipo_nome']} - {ev['cliente_nome']}", weight=ft.FontWeight.BOLD),
                    subtitle=ft.Text(f"Data: {data_str}"),
                    trailing=ft.Container(
                        content=ft.Text(status_musica, color=ft.Colors.WHITE, size=10, weight=ft.FontWeight.BOLD),
                        bgcolor=cor_status,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                        border_radius=5,
                    ),
                    on_click=lambda e, evento=ev: self.abrir_roteiro(evento),
                ),
                bgcolor=CARD_BG,
                border_radius=10,
                border=ft.Border.all(1, CARD_BORDER),
            )
            self.lista_eventos.controls.append(card)

        if not self.lista_eventos.controls:
            self.lista_eventos.controls.append(ft.Text("Nenhum evento cadastrado.", color=ft.Colors.GREY_500))

        self.main_page.update()

    def abrir_roteiro(self, evento):
        tela_formulario = FormularioSomView(self.main_page, self.db, evento, self.voltar_para_lista)
        self.on_mudar_conteudo(tela_formulario)
        self.main_page.update()

    def voltar_para_lista(self):
        tela_lista = MusicasView(self.main_page, self.db, self.on_mudar_conteudo)
        self.on_mudar_conteudo(tela_lista)
        self.main_page.update()


# --- TELA DO FORMULÁRIO DE MÚSICAS DO EVENTO ---
class FormularioSomView(ft.Container):
    def __init__(self, app_page: ft.Page, db: DatabaseManager, evento: dict, on_back):
        super().__init__()
        self.main_page = app_page
        self.db = db
        self.evento = evento
        self.on_back = on_back
        self.expand = True
        self.padding = 20
        self.url_launcher = ft.UrlLauncher()

        tipo_nome = evento.get("tipo_nome") or "Padrão"
        form_existente = self.db.obter_formulario_som(evento["id"])
        raw_respostas = {}
        if form_existente and form_existente.get("respostas_json"):
            try:
                raw_respostas = json.loads(form_existente["respostas_json"])
            except Exception:
                raw_respostas = {}

        self.respostas = normalizar_respostas(raw_respostas, tipo_nome)
        entradas_salvas = self.respostas["entradas"]

        # --- CAMPOS DINÂMICOS DE ENTRADA ---
        self.campos_definicao = obter_campos_por_tipo(tipo_nome)
        self.campos_entrada = {}
        controles_entradas = []

        for campo in self.campos_definicao:
            chave = campo["chave"]
            rotulo = campo["rotulo"]
            tf = ft.TextField(
                label=rotulo,
                value=entradas_salvas.get(chave, ""),
                hint_text="Nome da música e artista",
            )
            self.campos_entrada[chave] = tf
            controles_entradas.append(tf)

        # --- ESTILOS DA BOATE (CHIPS COM PREVENÇÃO DE CONFLITO) ---
        self.estilos_obrigatorios_sel = set(self.respostas["boate_estilos_obrigatorios"])
        self.estilos_proibidos_sel = set(self.respostas["boate_estilos_proibidos"]) - self.estilos_obrigatorios_sel

        self.chips_obrigatorios = {}
        self.chips_proibidos = {}

        def on_toggle_obrigatorio(e, estilo):
            selecionado = bool(e.control.selected)
            if selecionado:
                self.estilos_obrigatorios_sel.add(estilo)
                if estilo in self.estilos_proibidos_sel:
                    self.estilos_proibidos_sel.discard(estilo)
                    self.chips_proibidos[estilo].selected = False
            else:
                self.estilos_obrigatorios_sel.discard(estilo)
            self.main_page.update()

        def on_toggle_proibido(e, estilo):
            selecionado = bool(e.control.selected)
            if selecionado:
                self.estilos_proibidos_sel.add(estilo)
                if estilo in self.estilos_obrigatorios_sel:
                    self.estilos_obrigatorios_sel.discard(estilo)
                    self.chips_obrigatorios[estilo].selected = False
            else:
                self.estilos_proibidos_sel.discard(estilo)
            self.main_page.update()

        for estilo in ESTILOS_BOATE:
            chip_ob = ft.Chip(
                label=ft.Text(estilo),
                selected=estilo in self.estilos_obrigatorios_sel,
                selected_color=ft.Colors.GREEN_200,
                check_color=ft.Colors.GREEN_900,
                on_select=lambda e, est=estilo: on_toggle_obrigatorio(e, est),
            )
            self.chips_obrigatorios[estilo] = chip_ob

            chip_pr = ft.Chip(
                label=ft.Text(estilo),
                selected=estilo in self.estilos_proibidos_sel,
                selected_color=ft.Colors.RED_200,
                check_color=ft.Colors.RED_900,
                on_select=lambda e, est=estilo: on_toggle_proibido(e, est),
            )
            self.chips_proibidos[estilo] = chip_pr

        self.boate_musicas_obrigatorias = ft.TextField(
            label="Músicas específicas obrigatórias (opcional)",
            value=self.respostas["boate_musicas_obrigatorias"],
            multiline=True,
            min_lines=2,
            hint_text="Ex: Evidências - Chitãozinho & Xororó...",
        )
        self.boate_musicas_proibidas = ft.TextField(
            label="Músicas específicas proibidas (opcional)",
            value=self.respostas["boate_musicas_proibidas"],
            multiline=True,
            min_lines=2,
            hint_text="Ex: Músicas com letra explícita...",
        )

        # --- CABEÇALHO ---
        header = ft.Row(
            [
                ft.IconButton(icon=ft.Icons.ARROW_BACK, on_click=lambda e: self.on_back()),
                ft.Column(
                    [
                        ft.Text(f"Músicas: {evento['cliente_nome']}", size=18, weight=ft.FontWeight.BOLD),
                        ft.Text(f"Tipo: {tipo_nome}", size=12, color=ft.Colors.GREY_600),
                    ],
                    spacing=2,
                    expand=True,
                ),
            ]
        )

        # --- LINK DO CLIENTE E WHATSAPP ---
        url_cliente = f"https://luartfesthtml.vercel.app/?id={evento['id']}"

        async def copiar_link(e):
            await ft.Clipboard().set(url_cliente)
            self.main_page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text("Sucesso"),
                    content=ft.Text("Link copiado para a área de transferência!"),
                    actions=[ft.TextButton("OK", on_click=lambda _: self.main_page.pop_dialog())],
                )
            )

        async def enviar_whatsapp(e):
            clientes = self.db.obter_clientes()
            cliente = next((c for c in clientes if c["id"] == evento.get("cliente_id")), None)
            telefone = re.sub(r"\D", "", (cliente.get("telefone") or "") if cliente else "")
            if telefone and len(telefone) in (10, 11) and not telefone.startswith("55"):
                telefone = f"55{telefone}"

            mensagem = (
                f"Olá {evento['cliente_nome']}! ✨\n"
                f"Segue o link para escolher as músicas do seu evento ({tipo_nome}) com a Lu Art' Fest:\n"
                f"{url_cliente}"
            )
            texto_codificado = urllib.parse.quote(mensagem)
            wa_url = f"https://wa.me/{telefone}?text={texto_codificado}" if telefone else f"https://wa.me/?text={texto_codificado}"

            try:
                await self.url_launcher.launch_url(wa_url)
            except Exception:
                webbrowser.open(wa_url)

        container_link = ft.Container(
            content=ft.Column(
                [
                    ft.Text("Link exclusivo para o cliente:", weight=ft.FontWeight.BOLD),
                    ft.Text(url_cliente, size=12, color=ft.Colors.BLUE_700, selectable=True),
                    ft.Row(
                        [
                            ft.Button(
                                content="Copiar Link",
                                icon=ft.Icons.COPY,
                                on_click=copiar_link,
                                bgcolor=ft.Colors.BLUE_600,
                                color=ft.Colors.WHITE,
                            ),
                            ft.Button(
                                content="Enviar no WhatsApp",
                                icon=ft.Icons.CHAT,
                                on_click=enviar_whatsapp,
                                bgcolor=ft.Colors.GREEN_600,
                                color=ft.Colors.WHITE,
                            ),
                        ],
                        wrap=True,
                        spacing=10,
                    ),
                ],
                spacing=8,
            ),
            padding=15,
            bgcolor=ft.Colors.BLUE_50,
            border_radius=10,
            margin=ft.Margin.only(bottom=15),
        )

        def coletar_respostas() -> dict:
            entradas_dict = {}
            for chave, tf in self.campos_entrada.items():
                val = (tf.value or "").strip()
                if val:
                    entradas_dict[chave] = val

            estilos_obrig_ordenados = [e for e in ESTILOS_BOATE if e in self.estilos_obrigatorios_sel]
            estilos_proib_ordenados = [e for e in ESTILOS_BOATE if e in self.estilos_proibidos_sel]

            return {
                "entradas": entradas_dict,
                "boate_estilos_obrigatorios": estilos_obrig_ordenados,
                "boate_musicas_obrigatorias": (self.boate_musicas_obrigatorias.value or "").strip(),
                "boate_estilos_proibidos": estilos_proib_ordenados,
                "boate_musicas_proibidas": (self.boate_musicas_proibidas.value or "").strip(),
            }

        async def gerar_pdf(e):
            novas_respostas = coletar_respostas()
            self.db.salvar_formulario_som(evento["id"], json.dumps(novas_respostas, ensure_ascii=False))

            nome_arquivo = f"Roteiro_{evento['cliente_nome'].split()[0]}.pdf"
            caminho_pdf = PDFGenerator.gerar_roteiro_pdf(evento, novas_respostas, nome_arquivo)

            await abrir_ou_salvar_pdf(self.main_page, caminho_local=os.path.abspath(caminho_pdf))

        def salvar(e):
            novas_respostas = coletar_respostas()
            self.db.salvar_formulario_som(evento["id"], json.dumps(novas_respostas, ensure_ascii=False))
            self.main_page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text("Sucesso"),
                    content=ft.Text("Roteiro musical salvo com sucesso!"),
                    actions=[ft.TextButton("OK", on_click=lambda _: self.main_page.pop_dialog())],
                )
            )

        btn_pdf = ft.Button(
            content="Exportar PDF do Roteiro",
            icon=ft.Icons.PICTURE_AS_PDF,
            on_click=gerar_pdf,
            bgcolor=ft.Colors.RED_600,
            color=ft.Colors.WHITE,
        )

        secao_obrig = ft.Container(
            content=ft.Column(
                [
                    ft.Text("Estilos Obrigatórios na Boate", size=15, weight=ft.FontWeight.BOLD, color=ft.Colors.GREEN_800),
                    ft.Row(list(self.chips_obrigatorios.values()), wrap=True, spacing=8, run_spacing=8),
                    self.boate_musicas_obrigatorias,
                ],
                spacing=10,
            ),
            padding=12,
            bgcolor=ft.Colors.GREEN_50,
            border_radius=10,
            border=ft.Border.all(1, ft.Colors.GREEN_200),
        )

        secao_proib = ft.Container(
            content=ft.Column(
                [
                    ft.Text("Estilos Proibidos na Boate", size=15, weight=ft.FontWeight.BOLD, color=ft.Colors.RED_800),
                    ft.Row(list(self.chips_proibidos.values()), wrap=True, spacing=8, run_spacing=8),
                    self.boate_musicas_proibidas,
                ],
                spacing=10,
            ),
            padding=12,
            bgcolor=ft.Colors.RED_50,
            border_radius=10,
            border=ft.Border.all(1, ft.Colors.RED_200),
        )

        self.content = ft.Column(
            [
                header,
                ft.Divider(),
                container_link,
                btn_pdf,
                ft.Container(height=10),
                ft.Text(f"Músicas de Entrada ({tipo_nome})", size=16, weight=ft.FontWeight.BOLD, color=PRIMARY),
                *controles_entradas,
                ft.Divider(),
                ft.Text("Preferências da Boate", size=16, weight=ft.FontWeight.BOLD, color=PRIMARY),
                secao_obrig,
                secao_proib,
                ft.Container(height=15),
                ft.Button(
                    content="Salvar Roteiro",
                    icon=ft.Icons.SAVE,
                    on_click=salvar,
                    bgcolor=PRIMARY,
                    color=ft.Colors.WHITE,
                    width=220,
                ),
            ],
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=10,
        )
