import flet as ft
import re
from src.database.sqlite_manager import DatabaseManager
from src.views.evento_detalhes_view import EventoDetalhesView
from src.utils.theme import CARD_BG, CARD_BORDER, PRIMARY, TEXT_PRIMARY, TEXT_SECONDARY

class EventosView(ft.Container):
    def __init__(self, app_page: ft.Page, db: DatabaseManager, on_mudar_conteudo):
        super().__init__()
        self.main_page = app_page
        self.db = db
        self.on_mudar_conteudo = on_mudar_conteudo
        self.expand = True
        
        self.lista_eventos = ft.ListView(expand=True, spacing=10, padding=10)
        
        self.btn_adicionar = ft.FloatingActionButton(
            icon=ft.Icons.ADD, 
            bgcolor=PRIMARY,
            foreground_color=ft.Colors.WHITE,
            on_click=self.abrir_formulario
        )

        self.content = ft.Column(
            [
                ft.Text("Próximos Eventos", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                ft.Divider(),
                self.lista_eventos
            ],
            expand=True
        )

        self.carregar_eventos()

    def carregar_eventos(self):
        self.lista_eventos.controls.clear()
        eventos = self.db.obter_eventos()
        
        for ev in eventos:
            data_str = ev['data_evento'].split('T')[0] if ev['data_evento'] else "Sem data"
            hora_str = ""
            if ev['data_evento'] and len(ev['data_evento']) > 10:
                hora_str = f" às {ev['data_evento'][11:16]}"
                
            if data_str != "Sem data":
                ano, mes, dia = data_str.split('-')
                data_str = f"{dia}/{mes}/{ano}"
            
            valor_num = float(ev.get("valor_total") or 0.0)
            valor_fmt = f"R$ {valor_num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            status_ev = ev.get("status") or "Orçamento"
            if status_ev == "Confirmado":
                cor_status = ft.Colors.GREEN_600
            elif status_ev == "Orçamento":
                cor_status = ft.Colors.BLUE_600
            elif status_ev == "Cancelado":
                cor_status = ft.Colors.RED_600
            else:
                cor_status = ft.Colors.GREY_600

            badge_status = ft.Container(
                content=ft.Text(status_ev, size=11, color=ft.Colors.WHITE, weight=ft.FontWeight.BOLD),
                bgcolor=cor_status,
                border_radius=6,
                padding=ft.Padding.symmetric(horizontal=8, vertical=2),
            )

            col_info = ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.PARTY_MODE, color=PRIMARY, size=18),
                            ft.Text(
                                f"{ev['tipo_nome']} - {ev['cliente_nome'] or 'Sem Cliente'}",
                                size=16,
                                weight=ft.FontWeight.BOLD,
                                color=TEXT_PRIMARY,
                                expand=True,
                            ),
                        ],
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.CALENDAR_TODAY, color=TEXT_SECONDARY, size=14),
                            ft.Text(f"{data_str}{hora_str}", size=13, color=TEXT_SECONDARY),
                        ],
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Row(
                        [
                            badge_status,
                            ft.Text(valor_fmt, size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.GREEN_700),
                        ],
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        wrap=True,
                    ),
                ],
                expand=True,
                spacing=4,
            )

            col_acoes = ft.Column(
                [
                    ft.IconButton(
                        icon=ft.Icons.CONTENT_COPY,
                        icon_color=ft.Colors.TEAL_600,
                        icon_size=20,
                        tooltip="Duplicar Evento",
                        style=ft.ButtonStyle(padding=4),
                        on_click=lambda e, evento=ev: self.abrir_modal_duplicar(evento),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.EDIT,
                        icon_color=ft.Colors.BLUE_600,
                        icon_size=20,
                        tooltip="Editar Evento",
                        style=ft.ButtonStyle(padding=4),
                        on_click=lambda e, evento=ev: self.abrir_formulario(e, evento),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.DELETE,
                        icon_color=ft.Colors.RED_400,
                        icon_size=20,
                        tooltip="Excluir Evento",
                        style=ft.ButtonStyle(padding=4),
                        on_click=lambda e, evento=ev: self.confirmar_exclusao(evento),
                    ),
                ],
                spacing=0,
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )

            item = ft.Container(
                content=ft.Row(
                    [col_info, col_acoes],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=8,
                ),
                padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                bgcolor=CARD_BG,
                border_radius=10,
                border=ft.Border.all(1, CARD_BORDER),
                ink=True,
                on_click=lambda e, evento=ev: self.abrir_detalhes(evento),
            )
            self.lista_eventos.controls.append(item)
            
        if not self.lista_eventos.controls:
            self.lista_eventos.controls.append(ft.Text("Nenhum evento cadastrado.", color=ft.Colors.GREY_500))
        
        self.main_page.update()

    # --- MÁSCARAS ---
    def formatar_data(self, e):
        nums = re.sub(r'\D', '', e.control.value)[:8]
        valido = True
        if len(nums) >= 2:
            if int(nums[:2]) > 31 or int(nums[:2]) == 0: valido = False
        if len(nums) >= 4:
            if int(nums[2:4]) > 12 or int(nums[2:4]) == 0: valido = False

        if len(nums) > 4:
            res = f"{nums[:2]}/{nums[2:4]}/{nums[4:]}"
        elif len(nums) > 2:
            res = f"{nums[:2]}/{nums[2:]}"
        else:
            res = nums
            
        e.control.value = res
        e.control.error_text = "Data inválida" if not valido else None
        e.control.update()

    def formatar_hora(self, e):
        nums = re.sub(r'\D', '', e.control.value)[:4]
        valido = True
        if len(nums) >= 2:
            if int(nums[:2]) > 23: valido = False
        if len(nums) >= 4:
            if int(nums[2:4]) > 59: valido = False

        if len(nums) > 2:
            res = f"{nums[:2]}:{nums[2:]}"
        else:
            res = nums
            
        e.control.value = res
        e.control.error_text = "Hora inválida" if not valido else None
        e.control.update()

    def formatar_data_hora(self, e):
        nums = re.sub(r'\D', '', e.control.value or "")[:12]
        valido = True
        if len(nums) >= 2 and (int(nums[:2]) > 31 or int(nums[:2]) == 0):
            valido = False
        if len(nums) >= 4 and (int(nums[2:4]) > 12 or int(nums[2:4]) == 0):
            valido = False
        if len(nums) >= 10 and int(nums[8:10]) > 23:
            valido = False
        if len(nums) >= 12 and int(nums[10:12]) > 59:
            valido = False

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

        e.control.value = res
        e.control.error_text = "Data/hora inválida" if not valido else None
        e.control.update()

    def abrir_modal_duplicar(self, evento: dict):
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        clientes = self.db.obter_clientes()
        if not clientes:
            self.main_page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text("Aviso"),
                    content=ft.Text("Cadastre um cliente primeiro!"),
                    actions=[ft.TextButton("OK", on_click=lambda _: self.main_page.pop_dialog())],
                )
            )
            return

        opcoes_clientes = [ft.DropdownOption(key=c["id"], text=c["nome_completo"]) for c in clientes]
        cliente_dd = ft.Dropdown(
            label="Cliente",
            options=opcoes_clientes,
            value=evento.get("cliente_id") or clientes[0]["id"],
        )

        # Formata data/hora inicial do evento original para DD/MM/AAAA HH:MM
        data_orig = evento.get("data_evento") or ""
        data_hora_ini = ""
        if len(data_orig) >= 10 and data_orig[4] == "-" and data_orig[7] == "-":
            ano, mes, dia = data_orig[:10].split("-")
            hora_part = data_orig[11:16] if len(data_orig) >= 16 else "19:00"
            data_hora_ini = f"{dia}/{mes}/{ano} {hora_part}"

        data_hora_field = ft.TextField(
            label="Nova Data e Hora (DD/MM/AAAA HH:MM)",
            value=data_hora_ini,
            hint_text="Ex: 25/12/2026 19:00",
            on_change=self.formatar_data_hora,
            keyboard_type=ft.KeyboardType.NUMBER,
        )

        partes_local = []
        rua = (evento.get("endereco_rua") or "").strip()
        num = (evento.get("endereco_numero") or "").strip()
        bairro = (evento.get("endereco_bairro") or "").strip()
        if rua:
            partes_local.append(f"{rua}, {num}" if num else rua)
        if bairro:
            partes_local.append(bairro)
        local_original = " - ".join(partes_local)

        local_field = ft.TextField(
            label="Local do Evento (opcional)",
            value=local_original,
            hint_text="Deixe igual ou informe um novo endereço",
            on_change=self.formatar_endereco,
        )

        def confirmar_duplicacao(e):
            if not cliente_dd.value:
                cliente_dd.error_text = "Selecione um cliente"
                self.main_page.update()
                return

            raw_dh = (data_hora_field.value or "").strip()
            nums = re.sub(r"\D", "", raw_dh)
            if len(nums) < 8:
                data_hora_field.error_text = "Informe ao menos a data (DD/MM/AAAA)"
                self.main_page.update()
                return

            dia, mes, ano = nums[:2], nums[2:4], nums[4:8]
            hora = nums[8:10] if len(nums) >= 10 else "00"
            minuto = nums[10:12] if len(nums) >= 12 else "00"

            if not (1 <= int(dia) <= 31 and 1 <= int(mes) <= 12 and 0 <= int(hora) <= 23 and 0 <= int(minuto) <= 59):
                data_hora_field.error_text = "Data ou hora inválida"
                self.main_page.update()
                return

            nova_data_iso = f"{ano}-{mes}-{dia}T{hora}:{minuto}:00" if len(nums) >= 10 else f"{ano}-{mes}-{dia}"
            novo_local = (local_field.value or "").strip()
            local_param = novo_local if novo_local != local_original else None

            self.db.duplicar_evento(
                evento_origem_id=evento["id"],
                novo_cliente_id=cliente_dd.value,
                nova_data_evento=nova_data_iso,
                novo_local=local_param,
            )

            self.main_page.pop_dialog()
            self.carregar_eventos()
            self.main_page.show_dialog(
                ft.SnackBar(
                    content=ft.Text("Evento duplicado com todos os itens!", color=ft.Colors.WHITE),
                    bgcolor=ft.Colors.GREEN_700,
                )
            )
            self.main_page.update()

        dialog = ft.AlertDialog(
            title=ft.Text("Duplicar Evento"),
            content=ft.Column(
                [
                    ft.Text(
                        f"Copiando: {evento.get('tipo_nome') or 'Evento'} (todos os itens e kits serão copiados)",
                        size=12,
                        color=ft.Colors.GREY_700,
                    ),
                    cliente_dd,
                    data_hora_field,
                    local_field,
                ],
                tight=True,
                spacing=10,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.main_page.pop_dialog()),
                ft.Button(
                    content="Duplicar",
                    icon=ft.Icons.CONTENT_COPY,
                    bgcolor=ft.Colors.TEAL_600,
                    color=ft.Colors.WHITE,
                    on_click=confirmar_duplicacao,
                ),
            ],
        )
        self.main_page.show_dialog(dialog)

    def formatar_valor(self, e):
        nums = re.sub(r'\D', '', e.control.value)
        if not nums:
            e.control.value = "R$ 0,00"
        else:
            valor = int(nums) / 100
            valor_str = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            e.control.value = f"R$ {valor_str}"
        e.control.update()

    def formatar_endereco(self, e):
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

    # --- FORMULÁRIO ---
    def abrir_formulario(self, e, evento=None):
        # Proteção contra modais empilhados
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        clientes = self.db.obter_clientes()
        tipos = self.db.obter_tipos_evento()
        
        if not clientes:
            self.main_page.show_dialog(ft.AlertDialog(title=ft.Text("Aviso"), content=ft.Text("Cadastre um cliente primeiro!")))
            return

        opcoes_clientes = [ft.DropdownOption(key=c['id'], text=c['nome_completo']) for c in clientes]
        opcoes_tipos = [ft.DropdownOption(key=t['id'], text=t['nome']) for t in tipos]

        # 1. Prepara dados iniciais de Data/Hora/Valor
        data_inicial = ""
        hora_inicial = "12:00"
        if evento and evento['data_evento']:
            data_completa = evento['data_evento']
            ano, mes, dia = data_completa[:10].split('-')
            data_inicial = f"{dia}/{mes}/{ano}"
            if len(data_completa) > 11:
                hora_inicial = data_completa[11:16]


        # 2. Cria os campos
        data_field = ft.TextField(label="Data (DD/MM/AAAA)", value=data_inicial, on_change=self.formatar_data, keyboard_type=ft.KeyboardType.NUMBER)
        hora_field = ft.TextField(label="Horário (HH:MM)", value=hora_inicial, on_change=self.formatar_hora, keyboard_type=ft.KeyboardType.NUMBER)

        rua_field = ft.TextField(label="Rua do Evento", value=evento.get('endereco_rua', '') if evento else "", on_change=self.formatar_endereco)
        numero_field = ft.TextField(label="Número", value=evento.get('endereco_numero', '') if evento else "")
        bairro_field = ft.TextField(label="Bairro", value=evento.get('endereco_bairro', '') if evento else "", on_change=self.formatar_endereco)
        cidade_field = ft.TextField(label="Cidade", value=evento.get('endereco_cidade', 'Timóteo') if evento else "Timóteo", on_change=self.formatar_endereco)

        # 3. Configura Dropdown de Cliente e Auto-preenchimento
        def cliente_mudou(e):
            if evento: return # Não sobrescreve se estiver editando
            c_id = cliente_dd.value
            cliente = next((c for c in clientes if c['id'] == c_id), None)
            if cliente:
                rua_field.value = cliente.get('endereco_rua', '')
                numero_field.value = cliente.get('endereco_numero', '')
                bairro_field.value = cliente.get('endereco_bairro', '')
                cidade_field.value = cliente.get('endereco_cidade', 'Timóteo')
                self.main_page.update()

        cliente_dd = ft.Dropdown(
            label="Cliente", 
            options=opcoes_clientes, 
            value=evento['cliente_id'] if evento else None,
            expand=True
        )
        cliente_dd.on_change = cliente_mudou # CORREÇÃO: Atribuição direta após a criação

        tipo_dd = ft.Dropdown(
            label="Tipo de Evento", 
            options=opcoes_tipos, 
            value=evento['tipo_evento_id'] if evento else None,
            expand=True
        )

        status_opcoes = ["Orçamento", "Aguardando Sinal", "Confirmado", "Semana do Evento", "Concluído", "Cancelado"]
        status_dd = ft.Dropdown(
            label="Status", 
            options=[ft.DropdownOption(key=s, text=s) for s in status_opcoes],
            value=evento['status'] if evento else "Orçamento"
        )

        formas_pagamento = ["Pix", "Dinheiro", "Cartão de Crédito", "Cartão de Débito", "Transferência Bancária", "A Combinar"]
        valor_forma_inicial = evento.get('forma_pagamento', 'A Combinar') if evento else "Pix"
        forma_dd = ft.Dropdown(
            label="Forma de Pagamento",
            options=[ft.DropdownOption(key=f, text=f) for f in formas_pagamento],
            value="A Combinar" if valor_forma_inicial not in formas_pagamento else valor_forma_inicial
        )
        
        detalhes_pagamento_field = ft.TextField(
            label="Detalhes do Pagamento (Opcional)", 
            value=valor_forma_inicial if valor_forma_inicial not in formas_pagamento else "",
            hint_text="Ex: Entrada R$ 2.000 + 3x R$ 1.000",
            multiline=True,
            min_lines=1
        )

        def salvar(e):
            if not cliente_dd.value or not tipo_dd.value or len(data_field.value) != 10:
                self.main_page.show_dialog(ft.AlertDialog(title=ft.Text("Erro"), content=ft.Text("Preencha Cliente, Tipo e uma Data válida.")))
                return

            # Data + Hora
            dia, mes, ano = data_field.value.split('/')
            hora_str = hora_field.value if hora_field.value else "12:00"
            data_banco = f"{ano}-{mes}-{dia}T{hora_str}:00"


            # Pagamento
            texto_detalhes = detalhes_pagamento_field.value.strip()
            forma_final = forma_dd.value
            if texto_detalhes:
                forma_final = f"{forma_dd.value} - {texto_detalhes}"

            dados = {
                "id": evento['id'] if evento else None,
                "cliente_id": cliente_dd.value,
                "tipo_evento_id": tipo_dd.value,
                "data_evento": data_banco,
                "status": status_dd.value,
                "valor_total": 0.0,
                "forma_pagamento": forma_final,
                "endereco_rua": rua_field.value.strip(),
                "endereco_numero": numero_field.value.strip(),
                "endereco_bairro": bairro_field.value.strip(),
                "endereco_cidade": cidade_field.value.strip()
            }
            
            self.db.salvar_evento(dados)
            self.main_page.pop_dialog()
            self.carregar_eventos()

        dialog = ft.AlertDialog(
            title=ft.Text("Editar Evento" if evento else "Novo Evento"),
            content=ft.Column([
                cliente_dd, tipo_dd, 
                ft.Row([data_field, hora_field], spacing=10),
                status_dd,
                ft.Divider(),
                ft.Text("Local do Evento", weight=ft.FontWeight.BOLD),
                rua_field, numero_field, bairro_field, cidade_field,
                ft.Divider(),
                forma_dd, detalhes_pagamento_field
            ], tight=True, scroll=ft.ScrollMode.AUTO),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.main_page.pop_dialog()),
                ft.Button("Salvar", on_click=salvar, bgcolor=PRIMARY, color=ft.Colors.WHITE)
            ]
        )
        
        self.main_page.show_dialog(dialog)

    def abrir_detalhes(self, evento):
        tela_detalhes = EventoDetalhesView(self.main_page, self.db, evento, self.voltar_para_lista)
        self.on_mudar_conteudo(tela_detalhes)
        self.main_page.floating_action_button = None
        self.main_page.update()

    def voltar_para_lista(self):
        tela_lista = EventosView(self.main_page, self.db, self.on_mudar_conteudo)
        self.on_mudar_conteudo(tela_lista)
        self.main_page.floating_action_button = tela_lista.btn_adicionar
        self.main_page.update()

    def confirmar_exclusao(self, evento):
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        def excluir(e):
            self.db.deletar_evento(evento['id'])
            self.main_page.pop_dialog()
            self.carregar_eventos()

        dialog = ft.AlertDialog(
            title=ft.Text("Excluir Evento"),
            content=ft.Text(f"Tem certeza que deseja excluir o evento {evento['tipo_nome']} de {evento['cliente_nome']}?"),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.main_page.pop_dialog()),
                ft.Button("Excluir", on_click=excluir, bgcolor=ft.Colors.RED_600, color=ft.Colors.WHITE)
            ]
        )
        self.main_page.show_dialog(dialog)