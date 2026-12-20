import flet as ft
import re
import webbrowser
from src.database.sqlite_manager import DatabaseManager
from src.utils.theme import (
    ACCENT_LIGHT,
    BG_COLOR,
    CARD_BG,
    CARD_BORDER,
    PRIMARY,
    SECONDARY,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)

class ClientesView(ft.Container):
    def __init__(self, app_page: ft.Page, db: DatabaseManager):
        super().__init__()
        self.main_page = app_page
        self.db = db
        self.expand = True
        self.url_launcher = ft.UrlLauncher()
        
        self.lista_clientes = ft.ListView(expand=True, spacing=10, padding=10)
        
        self.campo_busca = ft.TextField(
            label="Buscar por nome", 
            prefix_icon=ft.Icons.SEARCH, 
            on_change=self.filtrar_clientes,
            border_radius=10,
            expand=True,
        )

        url_cadastro = "https://luartfesthtml.vercel.app/cadastro.html"

        async def copiar_link_cadastro(e):
            await ft.Clipboard().set(url_cadastro)
            self.main_page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text("Link copiado!"),
                    content=ft.Text(
                        "O link de auto-cadastro foi copiado para a área de transferência. "
                        "Envie ao cliente para que ele preencha seus dados:\n\n"
                        f"{url_cadastro}"
                    ),
                    actions=[
                        ft.TextButton("OK", on_click=lambda _: self.main_page.pop_dialog())
                    ],
                )
            )

        self.btn_copiar_link = ft.Button(
            content="Copiar Link de Cadastro",
            icon=ft.Icons.COPY,
            bgcolor=PRIMARY,
            color=ft.Colors.WHITE,
            on_click=copiar_link_cadastro,
        )

        self.btn_adicionar = ft.FloatingActionButton(
            icon=ft.Icons.ADD, 
            bgcolor=PRIMARY,
            foreground_color=ft.Colors.WHITE,
            on_click=self.abrir_formulario
        )

        self.content = ft.Column(
            [
                ft.Row(
                    [self.btn_copiar_link],
                    alignment=ft.MainAxisAlignment.END,
                ),
                ft.Row([self.campo_busca], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Divider(),
                self.lista_clientes
            ],
            expand=True
        )

        self.carregar_clientes()

    def carregar_clientes(self, filtro=""):
        self.lista_clientes.controls.clear()
        clientes = self.db.obter_clientes()
        
        for c in clientes:
            if filtro.lower() in c['nome_completo'].lower():
                item = ft.Container(
                    content=ft.ListTile(
                        leading=ft.CircleAvatar(
                            content=ft.Text(c['nome_completo'][0].upper()),
                            bgcolor=ACCENT_LIGHT,
                            color=PRIMARY
                        ),
                        title=ft.Text(c['nome_completo'], weight=ft.FontWeight.BOLD),
                        subtitle=ft.Text(f"Tel: {c['telefone'] or 'N/A'} | CPF: {c['cpf'] or 'N/A'}"),
                        trailing=ft.Row([
                            ft.IconButton(
                                icon=ft.Icons.EDIT, 
                                icon_color=ft.Colors.BLUE_600,
                                on_click=lambda e, cliente=c: self.abrir_formulario(e, cliente)
                            ),
                            ft.IconButton(
                                icon=ft.Icons.DELETE, 
                                icon_color=ft.Colors.RED_400,
                                on_click=lambda e, cliente=c: self.confirmar_exclusao(cliente)
                            )
                        ], width=100, alignment=ft.MainAxisAlignment.END),
                        on_click=lambda e, cliente=c: self.abrir_historico(cliente)
                    ),
                    bgcolor=CARD_BG,
                    border_radius=10,
                    border=ft.Border.all(1, CARD_BORDER),
                )
                self.lista_clientes.controls.append(item)
        
        if not self.lista_clientes.controls:
            self.lista_clientes.controls.append(
                ft.Text("Nenhum cliente encontrado.", color=ft.Colors.GREY_500, italic=True)
            )
        
        self.main_page.update()

    def filtrar_clientes(self, e):
        self.carregar_clientes(self.campo_busca.value)

    @staticmethod
    def _formatar_moeda(valor) -> str:
        num = float(valor or 0.0)
        return f"R$ {num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    @staticmethod
    def _formatar_data_br(data_str: str) -> str:
        if not data_str:
            return "Sem data"
        raw = str(data_str).strip()[:10]
        if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
            ano, mes, dia = raw.split("-")
            return f"{dia}/{mes}/{ano}"
        return raw

    @staticmethod
    def _montar_endereco(cliente: dict) -> str:
        rua = (cliente.get("endereco_rua") or "").strip()
        numero = (cliente.get("endereco_numero") or "").strip()
        bairro = (cliente.get("endereco_bairro") or "").strip()
        cidade = (cliente.get("endereco_cidade") or "").strip()
        partes = []
        if rua:
            partes.append(f"{rua}, {numero}" if numero else rua)
        if bairro:
            partes.append(bairro)
        if cidade:
            partes.append(cidade)
        return " - ".join(partes) if partes else "Endereço não informado"

    def abrir_historico(self, cliente: dict):
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        eventos = self.db.obter_eventos_por_cliente(cliente["id"])
        total_eventos = len(eventos)
        valor_total_contratado = sum(float(ev.get("valor_total") or 0.0) for ev in eventos)

        tel_texto = (cliente.get("telefone") or "").strip() or "Não informado"
        tel_limpo = re.sub(r"\D", "", cliente.get("telefone") or "")
        cpf_texto = (cliente.get("cpf") or "").strip() or "Não informado"
        endereco_texto = self._montar_endereco(cliente)

        async def abrir_whatsapp_cliente(e):
            if not tel_limpo:
                return
            if tel_limpo.startswith("55") and len(tel_limpo) in (12, 13):
                wa_url = f"https://wa.me/{tel_limpo}"
            else:
                wa_url = f"https://wa.me/55{tel_limpo}"
            try:
                if hasattr(self.main_page, "launch_url"):
                    await self.main_page.launch_url(wa_url)
                else:
                    await self.url_launcher.launch_url(wa_url)
            except Exception:
                webbrowser.open(wa_url)

        linha_telefone = ft.Row(
            [
                ft.Text(f"Telefone: {tel_texto}", size=13, expand=True),
                ft.IconButton(
                    icon=ft.Icons.CHAT,
                    icon_color=ft.Colors.GREEN_600,
                    tooltip="Abrir no WhatsApp",
                    visible=bool(tel_limpo),
                    on_click=abrir_whatsapp_cliente,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        bloco_cliente = ft.Container(
            content=ft.Column(
                [
                    ft.Text(cliente["nome_completo"], size=16, weight=ft.FontWeight.BOLD, color=PRIMARY),
                    linha_telefone,
                    ft.Text(f"CPF: {cpf_texto}", size=12, color=TEXT_SECONDARY),
                    ft.Text(f"Endereço: {endereco_texto}", size=12, color=TEXT_SECONDARY),
                ],
                spacing=3,
            ),
            bgcolor=BG_COLOR,
            border=ft.Border.all(1, CARD_BORDER),
            border_radius=10,
            padding=ft.Padding.symmetric(horizontal=12, vertical=10),
        )

        bloco_resumo = ft.Row(
            [
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("Total de Eventos", size=11, color=ft.Colors.GREY_700),
                            ft.Text(str(total_eventos), size=18, weight=ft.FontWeight.BOLD, color=ft.Colors.BLUE_700),
                        ],
                        spacing=2,
                    ),
                    bgcolor=ft.Colors.BLUE_50,
                    border=ft.Border.all(1, ft.Colors.BLUE_200),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                    expand=True,
                ),
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("Total Contratado", size=11, color=ft.Colors.GREY_700),
                            ft.Text(
                                self._formatar_moeda(valor_total_contratado),
                                size=15,
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.GREEN_700,
                            ),
                        ],
                        spacing=2,
                    ),
                    bgcolor=ft.Colors.GREEN_50,
                    border=ft.Border.all(1, ft.Colors.GREEN_200),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                    expand=True,
                ),
            ],
            spacing=8,
        )

        controles_eventos = []
        if not eventos:
            controles_eventos.append(
                ft.Text(
                    "Nenhum evento cadastrado para este cliente.",
                    italic=True,
                    color=ft.Colors.GREY_500,
                    size=13,
                )
            )
        else:
            for ev in eventos:
                status_fin = ev.get("status_financeiro") or "Pendente"
                if status_fin == "Quitado":
                    cor_fin = ft.Colors.GREEN_600
                elif status_fin == "Parcial":
                    cor_fin = ft.Colors.ORANGE_600
                else:
                    cor_fin = ft.Colors.RED_600

                badge_fin = ft.Container(
                    content=ft.Text(status_fin, size=10, color=ft.Colors.WHITE, weight=ft.FontWeight.BOLD),
                    bgcolor=cor_fin,
                    border_radius=5,
                    padding=ft.Padding.symmetric(horizontal=7, vertical=2),
                )

                card_ev = ft.Container(
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Text(
                                        ev.get("tipo_nome") or "Evento",
                                        weight=ft.FontWeight.BOLD,
                                        size=14,
                                        expand=True,
                                    ),
                                    badge_fin,
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            ),
                            ft.Text(
                                f"Data: {self._formatar_data_br(ev.get('data_evento'))} • Status: {ev.get('status') or 'Orçamento'}",
                                size=12,
                                color=ft.Colors.GREY_700,
                            ),
                            ft.Text(
                                f"Valor Total: {self._formatar_moeda(ev.get('valor_total'))}",
                                size=12,
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.GREEN_700,
                            ),
                        ],
                        spacing=3,
                    ),
                    bgcolor=ft.Colors.WHITE,
                    border=ft.Border.all(1, ft.Colors.GREY_300),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                )
                controles_eventos.append(card_ev)

        dialog = ft.AlertDialog(
            title=ft.Text("Histórico do Cliente"),
            content=ft.Container(
                content=ft.Column(
                    [
                        bloco_cliente,
                        bloco_resumo,
                        ft.Divider(),
                        ft.Text("Eventos", size=14, weight=ft.FontWeight.BOLD, color=PRIMARY),
                        *controles_eventos,
                    ],
                    spacing=8,
                    scroll=ft.ScrollMode.AUTO,
                ),
                width=420,
                height=440,
            ),
            actions=[
                ft.TextButton("Fechar", on_click=lambda e: self.main_page.pop_dialog()),
                ft.Button(
                    content="Editar Cliente",
                    icon=ft.Icons.EDIT,
                    bgcolor=PRIMARY,
                    color=ft.Colors.WHITE,
                    on_click=lambda e: self.abrir_formulario(e, cliente),
                ),
            ],
        )
        self.main_page.show_dialog(dialog)

    def formatar_cpf(self, e):
        nums = re.sub(r'\D', '', e.control.value)[:11]
        if len(nums) > 9:
            res = f"{nums[:3]}.{nums[3:6]}.{nums[6:9]}-{nums[9:]}"
        elif len(nums) > 6:
            res = f"{nums[:3]}.{nums[3:6]}.{nums[6:]}"
        elif len(nums) > 3:
            res = f"{nums[:3]}.{nums[3:]}"
        else:
            res = nums
        e.control.value = res
        e.control.update()

    def formatar_telefone(self, e):
        nums = re.sub(r'\D', '', e.control.value)[:11]
        if len(nums) > 10:
            res = f"({nums[:2]}) {nums[2:7]}-{nums[7:]}"
        elif len(nums) > 6:
            res = f"({nums[:2]}) {nums[2:6]}-{nums[6:]}"
        elif len(nums) > 2:
            res = f"({nums[:2]}) {nums[2:]}"
        else:
            res = nums
        e.control.value = res
        e.control.update()

    def formatar_nome(self, e):
        texto = e.control.value
        preposicoes = ['de', 'da', 'do', 'das', 'dos', 'e']
        palavras = texto.split(" ")
        resultado = []
        
        for p in palavras:
            if p: 
                if p.lower() in preposicoes:
                    resultado.append(p.lower())
                else:
                    resultado.append(p[0].upper() + p[1:].lower() if len(p) > 1 else p.upper())
            else:
                resultado.append(p)
                
        novo_texto = " ".join(resultado)
        
        if e.control.value != novo_texto:
            e.control.value = novo_texto
            e.control.update()

    def abrir_formulario(self, e, cliente=None):
        # --- CORREÇÃO DEFINITIVA AQUI ---
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        nome = ft.TextField(label="Nome Completo", value=cliente['nome_completo'] if cliente else "", on_change=self.formatar_nome)
        cpf = ft.TextField(label="CPF", value=cliente['cpf'] if cliente else "", on_change=self.formatar_cpf, keyboard_type=ft.KeyboardType.NUMBER)
        telefone = ft.TextField(label="WhatsApp/Telefone", value=cliente['telefone'] if cliente else "", on_change=self.formatar_telefone, keyboard_type=ft.KeyboardType.PHONE)
        email = ft.TextField(label="E-mail (Opcional)", value=cliente['email'] if cliente else "")
        
        rua = ft.TextField(label="Rua", value=cliente['endereco_rua'] if cliente else "", on_change=self.formatar_nome)
        numero = ft.TextField(label="Número", value=cliente['endereco_numero'] if cliente else "")
        bairro = ft.TextField(label="Bairro", value=cliente['endereco_bairro'] if cliente else "", on_change=self.formatar_nome)
        cidade = ft.TextField(label="Cidade", value=cliente['endereco_cidade'] if cliente else "Timóteo", on_change=self.formatar_nome)

        def salvar(e):
            erro_encontrado = False
            
            if not nome.value or len(nome.value.strip()) < 3:
                nome.error_text = "Nome inválido (mín. 3 letras)"
                erro_encontrado = True
            else:
                nome.error_text = None

            cpf_numeros = re.sub(r'\D', '', cpf.value)
            if len(cpf_numeros) != 11:
                cpf.error_text = "CPF deve ter 11 números"
                erro_encontrado = True
            else:
                cpf.error_text = None

            tel_numeros = re.sub(r'\D', '', telefone.value)
            if len(tel_numeros) != 11:
                telefone.error_text = "Telefone deve ter 11 números"
                erro_encontrado = True
            else:
                telefone.error_text = None

            if erro_encontrado:
                self.main_page.update()
                return

            dados = {
                "id": cliente['id'] if cliente else None,
                "nome_completo": nome.value.strip(),
                "cpf": cpf.value,
                "telefone": telefone.value,
                "email": email.value.strip(),
                "endereco_rua": rua.value.strip(),
                "endereco_numero": numero.value.strip(),
                "endereco_bairro": bairro.value.strip(),
                "endereco_cidade": cidade.value.strip(),
            }
            
            self.db.salvar_cliente(dados)
            self.main_page.pop_dialog()
            self.carregar_clientes()

        dialog = ft.AlertDialog(
            title=ft.Text("Editar Cliente" if cliente else "Novo Cliente"),
            content=ft.Column([
                ft.Text("Dados Pessoais", weight=ft.FontWeight.BOLD, color=PRIMARY),
                nome, cpf, telefone, email,
                ft.Divider(),
                ft.Text("Endereço Residencial", weight=ft.FontWeight.BOLD, color=PRIMARY),
                rua, numero, bairro, cidade
            ], tight=True, scroll=ft.ScrollMode.AUTO),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.main_page.pop_dialog()),
                ft.Button("Salvar", on_click=salvar, bgcolor=PRIMARY, color=ft.Colors.WHITE)
            ]
        )
        
        self.main_page.show_dialog(dialog)

    def confirmar_exclusao(self, cliente):
        # --- CORREÇÃO DEFINITIVA AQUI ---
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        def excluir(e):
            self.db.deletar_cliente(cliente['id'])
            self.main_page.pop_dialog()
            self.carregar_clientes()

        dialog = ft.AlertDialog(
            title=ft.Text("Excluir Cliente"),
            content=ft.Text(f"Tem certeza que deseja excluir {cliente['nome_completo']}?"),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.main_page.pop_dialog()),
                ft.Button("Excluir", on_click=excluir, bgcolor=ft.Colors.RED_600, color=ft.Colors.WHITE)
            ]
        )
        self.main_page.show_dialog(dialog)