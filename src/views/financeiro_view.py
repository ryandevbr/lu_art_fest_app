import flet as ft
import os
import re
import unicodedata
from datetime import datetime
from src.database.sqlite_manager import DatabaseManager
from src.utils.pdf_generator import PDFGenerator
from src.utils.pdf_opener import abrir_ou_salvar_pdf
from src.utils.theme import CARD_BG, CARD_BORDER, PRIMARY, TEXT_PRIMARY, TEXT_SECONDARY

_CATEGORIAS_DESPESA = [
    "Materiais / Balões",
    "Manutenção",
    "Combustível / Frete",
    "Compra de Peças",
    "Custos Fixos",
    "Outros",
]

_MESES_OPCOES = [
    ("Todos", "Todos"),
    ("01", "01 - Janeiro"),
    ("02", "02 - Fevereiro"),
    ("03", "03 - Março"),
    ("04", "04 - Abril"),
    ("05", "05 - Maio"),
    ("06", "06 - Junho"),
    ("07", "07 - Julho"),
    ("08", "08 - Agosto"),
    ("09", "09 - Setembro"),
    ("10", "10 - Outubro"),
    ("11", "11 - Novembro"),
    ("12", "12 - Dezembro"),
]


def _sanitizar_nome_arquivo(texto: str) -> str:
    normalizado = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii")
    limpo = re.sub(r"[^A-Za-z0-9_-]", "", normalizado)
    return limpo or "Cliente"


def formatar_moeda(valor_float) -> str:
    num = float(valor_float or 0.0)
    return f"R$ {num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


class FinanceiroView(ft.Container):
    def __init__(self, app_page: ft.Page, db: DatabaseManager):
        super().__init__()
        self.main_page = app_page
        self.db = db
        self.expand = True

        agora = datetime.now()
        self.mes_atual = f"{agora.month:02d}"
        self.ano_atual = str(agora.year)

        self.dd_mes = ft.Dropdown(
            label="Mês",
            value=self.mes_atual,
            options=[ft.dropdown.Option(key=k, text=t) for k, t in _MESES_OPCOES],
            on_select=self.ao_mudar_filtro,
            expand=True,
        )

        self.dd_ano = ft.Dropdown(
            label="Ano",
            value=self.ano_atual,
            options=[
                ft.dropdown.Option(key="Todos", text="Todos"),
                ft.dropdown.Option(key=self.ano_atual, text=self.ano_atual),
            ],
            on_select=self.ao_mudar_filtro,
            expand=True,
        )

        self.txt_recebido = ft.Text("R$ 0,00", size=15, weight=ft.FontWeight.BOLD, color=ft.Colors.GREEN_700)
        self.txt_a_receber = ft.Text("R$ 0,00", size=15, weight=ft.FontWeight.BOLD, color=ft.Colors.ORANGE_700)
        self.txt_despesas = ft.Text("R$ 0,00", size=15, weight=ft.FontWeight.BOLD, color=ft.Colors.RED_700)
        self.txt_lucro = ft.Text("R$ 0,00", size=15, weight=ft.FontWeight.BOLD, color=ft.Colors.BLUE_700)
        self.txt_periodo_resumo = ft.Text("", size=12, color=ft.Colors.GREY_600)

        self.lista_financeiro = ft.ListView(expand=True, spacing=10, padding=10)

        def _mini_card(titulo, txt_valor, icone, cor_icone, cor_bg, cor_borda):
            return ft.Container(
                content=ft.Column(
                    [
                        ft.Row([ft.Icon(icone, color=cor_icone, size=18), ft.Text(titulo, size=12, color=ft.Colors.GREY_700)], spacing=6),
                        txt_valor,
                    ],
                    spacing=4,
                ),
                bgcolor=cor_bg,
                border=ft.Border.all(1, cor_borda),
                border_radius=10,
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                expand=True,
            )

        painel_resumo = ft.Column(
            [
                ft.Row(
                    [
                        _mini_card("Total Recebido", self.txt_recebido, ft.Icons.ATTACH_MONEY, ft.Colors.GREEN_700, ft.Colors.GREEN_50, ft.Colors.GREEN_200),
                        _mini_card("A Receber", self.txt_a_receber, ft.Icons.PENDING_ACTIONS, ft.Colors.ORANGE_700, ft.Colors.ORANGE_50, ft.Colors.ORANGE_200),
                    ],
                    spacing=8,
                ),
                ft.Row(
                    [
                        _mini_card("Despesas", self.txt_despesas, ft.Icons.MONEY_OFF, ft.Colors.RED_700, ft.Colors.RED_50, ft.Colors.RED_200),
                        _mini_card("Lucro Líquido", self.txt_lucro, ft.Icons.TRENDING_UP, ft.Colors.BLUE_700, ft.Colors.BLUE_50, ft.Colors.BLUE_200),
                    ],
                    spacing=8,
                ),
            ],
            spacing=8,
        )

        self.btn_nova_despesa = ft.Button(
            content="+ Despesa Geral",
            icon=ft.Icons.MONEY_OFF,
            bgcolor=ft.Colors.RED_600,
            color=ft.Colors.WHITE,
            on_click=self.abrir_formulario_despesa,
        )

        self.content = ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Financeiro", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, expand=True),
                        self.btn_nova_despesa,
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Row([self.dd_mes, self.dd_ano], spacing=10),
                self.txt_periodo_resumo,
                painel_resumo,
                ft.Divider(),
                self.lista_financeiro,
            ],
            expand=True,
            spacing=8,
        )

        self.carregar_financeiro()

    def ao_mudar_filtro(self, e):
        self.carregar_financeiro()

    @staticmethod
    def _formatar_moeda(valor) -> str:
        return formatar_moeda(valor)

    def formatar_valor(self, e):
        nums = re.sub(r"\D", "", e.control.value or "")
        if not nums:
            e.control.value = "R$ 0,00"
        else:
            e.control.value = formatar_moeda(int(nums) / 100)
        e.control.update()

    def formatar_data_despesa(self, e):
        nums = re.sub(r"\D", "", e.control.value or "")[:8]
        valido = True
        if len(nums) >= 2 and (int(nums[:2]) > 31 or int(nums[:2]) == 0):
            valido = False
        if len(nums) >= 4 and (int(nums[2:4]) > 12 or int(nums[2:4]) == 0):
            valido = False

        if len(nums) > 4:
            res = f"{nums[:2]}/{nums[2:4]}/{nums[4:]}"
        elif len(nums) > 2:
            res = f"{nums[:2]}/{nums[2:]}"
        else:
            res = nums

        e.control.value = res
        e.control.error_text = "Data inválida" if not valido else None
        e.control.update()

    def abrir_formulario_despesa(self, e=None, despesa=None):
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        hoje_br = datetime.now().strftime("%d/%m/%Y")
        data_ini = hoje_br
        if despesa and despesa.get("data_despesa"):
            raw = str(despesa["data_despesa"])[:10]
            if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
                a, m, d = raw.split("-")
                data_ini = f"{d}/{m}/{a}"
            else:
                data_ini = raw

        desc_field = ft.TextField(
            label="Descrição",
            value=despesa["descricao"] if despesa else "",
            hint_text="Ex: Compra de balões e fitas",
        )
        cat_dd = ft.Dropdown(
            label="Categoria",
            value=(despesa.get("categoria") if despesa else None) or "Materiais / Balões",
            options=[ft.dropdown.Option(key=c, text=c) for c in _CATEGORIAS_DESPESA],
        )
        valor_field = ft.TextField(
            label="Valor",
            value=formatar_moeda(despesa.get("valor", 0.0) if despesa else 0.0),
            on_change=self.formatar_valor,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        data_field = ft.TextField(
            label="Data (DD/MM/AAAA)",
            value=data_ini,
            on_change=self.formatar_data_despesa,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        obs_field = ft.TextField(
            label="Observação (opcional)",
            value=despesa.get("observacao", "") if despesa else "",
            multiline=True,
            min_lines=2,
        )

        def salvar_despesa(ev):
            erro = False
            if not (desc_field.value or "").strip():
                desc_field.error_text = "Informe a descrição"
                erro = True
            else:
                desc_field.error_text = None

            nums_data = re.sub(r"\D", "", data_field.value or "")
            if len(nums_data) != 8:
                data_field.error_text = "Data deve ter DD/MM/AAAA"
                erro = True
            else:
                dia, mes, ano = int(nums_data[:2]), int(nums_data[2:4]), int(nums_data[4:8])
                if not (1 <= dia <= 31 and 1 <= mes <= 12):
                    data_field.error_text = "Data inválida"
                    erro = True
                else:
                    data_field.error_text = None

            try:
                val_limpo = (valor_field.value or "R$ 0,00").replace("R$ ", "").replace(".", "").replace(",", ".").strip()
                val_float = float(val_limpo)
                if val_float <= 0:
                    valor_field.error_text = "Informe um valor maior que zero"
                    erro = True
                else:
                    valor_field.error_text = None
            except ValueError:
                valor_field.error_text = "Valor inválido"
                erro = True

            if erro:
                self.main_page.update()
                return

            data_iso = f"{nums_data[4:8]}-{nums_data[2:4]}-{nums_data[:2]}"
            if despesa:
                self.db.atualizar_despesa_geral(
                    despesa["id"],
                    desc_field.value.strip(),
                    cat_dd.value or "Outros",
                    val_float,
                    data_iso,
                    obs_field.value or "",
                )
            else:
                self.db.adicionar_despesa_geral(
                    desc_field.value.strip(),
                    cat_dd.value or "Outros",
                    val_float,
                    data_iso,
                    obs_field.value or "",
                )

            self.main_page.pop_dialog()
            self.carregar_financeiro()

        dialog = ft.AlertDialog(
            title=ft.Text("Editar Despesa Geral" if despesa else "Nova Despesa Geral"),
            content=ft.Column(
                [desc_field, cat_dd, valor_field, data_field, obs_field],
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                spacing=10,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: self.main_page.pop_dialog()),
                ft.Button(
                    content="Salvar",
                    icon=ft.Icons.SAVE,
                    bgcolor=ft.Colors.RED_600,
                    color=ft.Colors.WHITE,
                    on_click=salvar_despesa,
                ),
            ],
        )
        self.main_page.show_dialog(dialog)

    def confirmar_exclusao_despesa(self, despesa: dict):
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        def excluir(e):
            self.db.excluir_despesa_geral(despesa["id"])
            self.main_page.pop_dialog()
            self.carregar_financeiro()

        dialog = ft.AlertDialog(
            title=ft.Text("Excluir Despesa"),
            content=ft.Text(f"Deseja excluir a despesa '{despesa['descricao']}'?"),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: self.main_page.pop_dialog()),
                ft.Button(
                    content="Excluir",
                    bgcolor=ft.Colors.RED_600,
                    color=ft.Colors.WHITE,
                    on_click=excluir,
                ),
            ],
        )
        self.main_page.show_dialog(dialog)

    async def gerar_recibo(self, reg):
        valor_recebido = float(reg.get("valor_recebido") or 0.0)
        valor_total = float(reg.get("valor_total") or 0.0)

        if valor_recebido <= 0:
            self.main_page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text("Aviso"),
                    content=ft.Text("Registre um valor recebido maior que R$ 0,00 para gerar o recibo."),
                    actions=[ft.TextButton("OK", on_click=lambda _: self.main_page.pop_dialog())],
                )
            )
            return

        eventos = self.db.obter_eventos()
        evento = next((ev for ev in eventos if ev["id"] == reg["evento_id"]), None)
        if not evento:
            self.main_page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text("Erro"),
                    content=ft.Text("Evento não encontrado no banco de dados."),
                    actions=[ft.TextButton("OK", on_click=lambda _: self.main_page.pop_dialog())],
                )
            )
            return

        clientes = self.db.obter_clientes()
        cliente = next((c for c in clientes if c["id"] == evento.get("cliente_id")), None)
        if not cliente:
            cliente = {"nome_completo": reg.get("cliente_nome") or "Cliente", "cpf": ""}

        os.makedirs("recibos", exist_ok=True)
        primeiro_nome = _sanitizar_nome_arquivo((cliente.get("nome_completo") or "Cliente").split()[0])
        nome_arquivo = f"Recibo_{primeiro_nome}_{evento['id'][:8]}.pdf"
        caminho_saida = os.path.join("recibos", nome_arquivo)

        caminho_pdf = PDFGenerator.gerar_recibo_pdf(
            evento=evento,
            cliente=cliente,
            valor_recebido=valor_recebido,
            valor_total=valor_total,
            forma_pagamento=evento.get("forma_pagamento") or "",
            output_path=caminho_saida,
        )
        caminho_absoluto = os.path.abspath(caminho_pdf)

        await abrir_ou_salvar_pdf(self.main_page, caminho_local=caminho_absoluto)

    def carregar_financeiro(self):
        self.lista_financeiro.controls.clear()
        todos_registros = self.db.obter_financeiro()
        todas_despesas_gerais = self.db.listar_despesas_gerais()

        # Atualiza dinamicamente os anos disponíveis (eventos + despesas gerais + ano atual)
        anos_encontrados = {self.ano_atual}
        for reg in todos_registros:
            data_ev = (reg.get("data_evento") or "").strip()
            if len(data_ev) >= 4 and data_ev[:4].isdigit():
                anos_encontrados.add(data_ev[:4])
        for desp in todas_despesas_gerais:
            data_d = (desp.get("data_despesa") or "").strip()
            if len(data_d) >= 4 and data_d[:4].isdigit():
                anos_encontrados.add(data_d[:4])

        anos_ordenados = sorted(anos_encontrados, reverse=True)
        ano_selecionado = self.dd_ano.value or self.ano_atual
        if ano_selecionado != "Todos" and ano_selecionado not in anos_ordenados:
            ano_selecionado = self.ano_atual
            self.dd_ano.value = ano_selecionado

        self.dd_ano.options = [ft.dropdown.Option(key="Todos", text="Todos")] + [
            ft.dropdown.Option(key=ano, text=ano) for ano in anos_ordenados
        ]

        mes_selecionado = self.dd_mes.value or "Todos"

        # Filtra registros de eventos por Ano e Mês
        registros = []
        for reg in todos_registros:
            data_ev = (reg.get("data_evento") or "").strip()
            ano_ev = data_ev[:4] if len(data_ev) >= 4 else ""
            mes_ev = data_ev[5:7] if len(data_ev) >= 7 else ""

            if ano_selecionado != "Todos" and ano_ev != ano_selecionado:
                continue
            if mes_selecionado != "Todos" and mes_ev != mes_selecionado:
                continue
            registros.append(reg)

        # Filtra despesas gerais por Ano e Mês
        despesas_gerais = []
        for desp in todas_despesas_gerais:
            data_d = (desp.get("data_despesa") or "").strip()
            ano_d = data_d[:4] if len(data_d) >= 4 else ""
            mes_d = data_d[5:7] if len(data_d) >= 7 else ""

            if ano_selecionado != "Todos" and ano_d != ano_selecionado:
                continue
            if mes_selecionado != "Todos" and mes_d != mes_selecionado:
                continue
            despesas_gerais.append(desp)

        total_a_receber = 0.0
        total_recebido = 0.0
        total_despesas_eventos = 0.0
        total_despesas_gerais = 0.0

        # --- SEÇÃO DE EVENTOS FINANCEIROS ---
        if registros:
            self.lista_financeiro.controls.append(
                ft.Text("Eventos do Período", size=14, weight=ft.FontWeight.BOLD, color=PRIMARY)
            )
            for reg in registros:
                valor_total = float(reg["valor_total"] or 0.0)
                recebido = float(reg["valor_recebido"] or 0.0)
                despesas = float(reg.get("despesas") or 0.0)
                falta = max(0.0, valor_total - recebido)

                total_a_receber += falta
                total_recebido += recebido
                total_despesas_eventos += despesas

                if reg["status"] == "Quitado":
                    cor_status = ft.Colors.GREEN
                elif reg["status"] == "Parcial":
                    cor_status = ft.Colors.ORANGE
                else:
                    cor_status = ft.Colors.RED

                data_raw = (reg.get("data_evento") or "")[:10]
                if len(data_raw) == 10 and data_raw[4] == "-" and data_raw[7] == "-":
                    a, m, d = data_raw.split("-")
                    data_str = f"{d}/{m}/{a}"
                else:
                    data_str = data_raw or "Sem data"

                btn_recibo = ft.Button(
                    content="Gerar Recibo",
                    icon=ft.Icons.RECEIPT_LONG,
                    bgcolor=ft.Colors.GREEN_700 if recebido > 0 else ft.Colors.GREY_300,
                    color=ft.Colors.WHITE if recebido > 0 else ft.Colors.GREY_600,
                    disabled=recebido <= 0,
                    on_click=lambda e, r=reg: self.main_page.run_task(self.gerar_recibo, r),
                )

                card = ft.Container(
                    content=ft.Column([
                        ft.Row([
                            ft.Text(f"{reg['cliente_nome']}", weight=ft.FontWeight.BOLD, expand=True),
                            ft.Container(
                                content=ft.Text(reg["status"], color=ft.Colors.WHITE, size=12, weight=ft.FontWeight.BOLD),
                                bgcolor=cor_status,
                                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                                border_radius=5
                            )
                        ]),
                        ft.Text(f"Data: {data_str}", size=12, color=ft.Colors.GREY_600),
                        ft.Row([
                            ft.Text(f"Total: {self._formatar_moeda(valor_total)}", size=12),
                            ft.Text(f"Recebido: {self._formatar_moeda(recebido)}", size=12, color=ft.Colors.BLUE),
                            ft.Text(f"Falta: {self._formatar_moeda(falta)}", size=12, color=ft.Colors.RED if falta > 0 else ft.Colors.GREY),
                        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                        ft.Row([btn_recibo], alignment=ft.MainAxisAlignment.END),
                    ], spacing=6),
                    padding=15,
                    bgcolor=CARD_BG,
                    border_radius=10,
                    border=ft.Border.all(1, CARD_BORDER),
                    on_click=lambda e, r=reg: self.abrir_formulario_financeiro(r)
                )
                self.lista_financeiro.controls.append(card)

        # --- SEÇÃO DE DESPESAS GERAIS ---
        if despesas_gerais:
            if registros:
                self.lista_financeiro.controls.append(ft.Divider())
            self.lista_financeiro.controls.append(
                ft.Text("Despesas Gerais", size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.RED_700)
            )
            for desp in despesas_gerais:
                valor_d = float(desp.get("valor") or 0.0)
                total_despesas_gerais += valor_d

                raw_d = (desp.get("data_despesa") or "")[:10]
                if len(raw_d) == 10 and raw_d[4] == "-" and raw_d[7] == "-":
                    a, m, d = raw_d.split("-")
                    data_d_fmt = f"{d}/{m}/{a}"
                else:
                    data_d_fmt = raw_d or "Sem data"

                obs_texto = (desp.get("observacao") or "").strip()
                sub_controls = [
                    ft.Text(
                        f"{desp.get('categoria') or 'Outros'} • {data_d_fmt}",
                        size=12,
                        color=ft.Colors.GREY_600,
                    ),
                    ft.Text(
                        f"- {self._formatar_moeda(valor_d)}",
                        size=13,
                        weight=ft.FontWeight.BOLD,
                        color=ft.Colors.RED_700,
                    ),
                ]
                if obs_texto:
                    sub_controls.append(ft.Text(f"Obs.: {obs_texto}", size=11, italic=True, color=ft.Colors.GREY_700))

                card_desp = ft.Container(
                    content=ft.ListTile(
                        leading=ft.Icon(ft.Icons.MONEY_OFF, color=ft.Colors.RED_600),
                        title=ft.Text(desp["descricao"], weight=ft.FontWeight.BOLD),
                        subtitle=ft.Column(sub_controls, spacing=2),
                        trailing=ft.Row(
                            [
                                ft.IconButton(
                                    icon=ft.Icons.EDIT,
                                    icon_color=ft.Colors.BLUE_600,
                                    tooltip="Editar Despesa",
                                    on_click=lambda e, d=desp: self.abrir_formulario_despesa(e, d),
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.DELETE,
                                    icon_color=ft.Colors.RED_400,
                                    tooltip="Excluir Despesa",
                                    on_click=lambda e, d=desp: self.confirmar_exclusao_despesa(d),
                                ),
                            ],
                            width=96,
                            spacing=0,
                            alignment=ft.MainAxisAlignment.END,
                        ),
                    ),
                    bgcolor=ft.Colors.RED_50,
                    border_radius=10,
                    border=ft.Border.all(1, ft.Colors.RED_200),
                )
                self.lista_financeiro.controls.append(card_desp)

        if not registros and not despesas_gerais:
            self.lista_financeiro.controls.append(
                ft.Text(
                    "Nenhum lançamento financeiro encontrado para este período.",
                    color=ft.Colors.GREY_500,
                    italic=True,
                )
            )

        total_despesas = total_despesas_eventos + total_despesas_gerais
        lucro_liquido = total_recebido - total_despesas
        self.txt_recebido.value = self._formatar_moeda(total_recebido)
        self.txt_a_receber.value = self._formatar_moeda(total_a_receber)
        self.txt_despesas.value = self._formatar_moeda(total_despesas)
        self.txt_lucro.value = self._formatar_moeda(lucro_liquido)
        self.txt_lucro.color = ft.Colors.BLUE_700 if lucro_liquido >= 0 else ft.Colors.RED_700

        nome_mes = dict(_MESES_OPCOES).get(mes_selecionado, mes_selecionado)
        sufixo = f"{len(registros)} eventos • {len(despesas_gerais)} despesas gerais"
        if mes_selecionado == "Todos" and ano_selecionado == "Todos":
            self.txt_periodo_resumo.value = f"Exibindo todo o período ({sufixo})"
        elif mes_selecionado == "Todos":
            self.txt_periodo_resumo.value = f"Exibindo ano {ano_selecionado} ({sufixo})"
        elif ano_selecionado == "Todos":
            self.txt_periodo_resumo.value = f"Exibindo mês {nome_mes} de todos os anos ({sufixo})"
        else:
            self.txt_periodo_resumo.value = f"Exibindo {nome_mes} / {ano_selecionado} ({sufixo})"

        self.main_page.update()

    def abrir_formulario_financeiro(self, reg):
        recebido_atual = float(reg.get("valor_recebido") or 0.0)
        despesas_atual = float(reg.get("despesas") or 0.0)

        recebido_field = ft.TextField(
            label="Valor Recebido",
            value=formatar_moeda(recebido_atual),
            on_change=self.formatar_valor,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        despesas_field = ft.TextField(
            label="Despesas",
            value=formatar_moeda(despesas_atual),
            on_change=self.formatar_valor,
            keyboard_type=ft.KeyboardType.NUMBER,
        )

        def salvar(e):
            try:
                recebido_limpo = (recebido_field.value or "R$ 0,00").replace("R$ ", "").replace(".", "").replace(",", ".").strip()
                despesas_limpo = (despesas_field.value or "R$ 0,00").replace("R$ ", "").replace(".", "").replace(",", ".").strip()
                novo_recebido = float(recebido_limpo)
                novas_despesas = float(despesas_limpo)
            except ValueError:
                self.main_page.show_dialog(ft.AlertDialog(title=ft.Text("Erro"), content=ft.Text("Valores inválidos.")))
                return

            self.db.atualizar_financeiro(reg['evento_id'], novo_recebido, novas_despesas)
            self.main_page.pop_dialog()
            self.carregar_financeiro()

        async def gerar_recibo_modal(e):
            self.main_page.pop_dialog()
            await self.gerar_recibo(reg)

        dialog = ft.AlertDialog(
            title=ft.Text(f"Financeiro: {reg['cliente_nome']}"),
            content=ft.Column([
                ft.Text(f"Valor Total do Contrato: {self._formatar_moeda(reg['valor_total'])}", weight=ft.FontWeight.BOLD),
                recebido_field, 
                despesas_field
            ], tight=True),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.main_page.pop_dialog()),
                ft.Button(
                    content="Gerar Recibo",
                    icon=ft.Icons.RECEIPT_LONG,
                    on_click=gerar_recibo_modal,
                    bgcolor=ft.Colors.GREEN_700,
                    color=ft.Colors.WHITE,
                    disabled=recebido_atual <= 0,
                ),
                ft.Button(content="Atualizar", on_click=salvar, bgcolor=PRIMARY, color=ft.Colors.WHITE)
            ]
        )
        
        self.main_page.show_dialog(dialog)