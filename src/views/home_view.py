import flet as ft
from src.database.sqlite_manager import DatabaseManager
from src.views.financeiro_view import FinanceiroView
from src.utils.theme import CARD_BG, CARD_BORDER, PRIMARY, SECONDARY, TEXT_PRIMARY, TEXT_SECONDARY
from datetime import datetime, date


class HomeView(ft.Container):
    def __init__(self, app_page: ft.Page, db: DatabaseManager, on_mudar_conteudo):
        super().__init__()
        self.main_page = app_page
        self.db = db
        self.on_mudar_conteudo = on_mudar_conteudo
        self.expand = True

        self.content = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=15)
        self.carregar_dados()

    @staticmethod
    def _formatar_moeda(valor: float) -> str:
        num = float(valor or 0.0)
        return f"R$ {num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    def carregar_dados(self):
        self.content.controls.clear()

        # 1. Busca dados do financeiro e filtra alertas de quitação (<= 7 dias ou atrasado)
        registros_fin = self.db.obter_financeiro()
        total_recebido = 0.0
        total_a_receber = 0.0
        hoje_date = date.today()
        alertas_quitacao = []

        for reg in registros_fin:
            valor_total = float(reg.get("valor_total") or 0.0)
            recebido = float(reg.get("valor_recebido") or 0.0)
            falta = valor_total - recebido

            total_recebido += recebido
            if falta > 0:
                total_a_receber += falta

            status = (reg.get("status") or "").strip()
            data_raw = (reg.get("data_evento") or "")[:10]
            if status != "Quitado" and falta > 0 and data_raw:
                try:
                    data_ev = datetime.strptime(data_raw, "%Y-%m-%d").date()
                    dias = (data_ev - hoje_date).days
                    if dias <= 7:
                        alertas_quitacao.append(
                            {
                                "cliente_nome": reg.get("cliente_nome") or "Cliente",
                                "data_fmt": data_ev.strftime("%d/%m/%Y"),
                                "dias": dias,
                                "valor_restante": falta,
                            }
                        )
                except ValueError:
                    pass

        alertas_quitacao.sort(key=lambda x: x["dias"])

        # 2. Busca próximos eventos
        eventos = self.db.obter_eventos()
        hoje = datetime.now().strftime("%Y-%m-%d")
        proximos_eventos = [e for e in eventos if e["data_evento"] and e["data_evento"][:10] >= hoje]
        proximos_eventos = proximos_eventos[:3]  # Pega apenas os 3 primeiros

        # --- MONTAGEM DO LAYOUT ---

        # Cabeçalho de Boas Vindas
        self.content.controls.append(
            ft.Column(
                [
                    ft.Text("Olá, Lucilene!", size=24, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Text("Aqui está o resumo do seu negócio hoje.", color=TEXT_SECONDARY),
                ],
                spacing=2,
            )
        )

        # Cards Financeiros Lado a Lado
        card_recebido = ft.Container(
            content=ft.Column(
                [
                    ft.Icon(ft.Icons.ATTACH_MONEY, color=ft.Colors.GREEN_700),
                    ft.Text("Já Recebido", size=12, color=ft.Colors.GREY_700),
                    ft.Text(
                        self._formatar_moeda(total_recebido),
                        size=18,
                        weight=ft.FontWeight.BOLD,
                        color=ft.Colors.GREEN_700,
                    ),
                ]
            ),
            bgcolor=ft.Colors.GREEN_50,
            padding=15,
            border_radius=10,
            expand=True,
            ink=True,
            on_click=lambda e: self.ir_para_financeiro(),
        )

        card_a_receber = ft.Container(
            content=ft.Column(
                [
                    ft.Icon(ft.Icons.PENDING_ACTIONS, color=ft.Colors.ORANGE_700),
                    ft.Text("A Receber", size=12, color=ft.Colors.GREY_700),
                    ft.Text(
                        self._formatar_moeda(total_a_receber),
                        size=18,
                        weight=ft.FontWeight.BOLD,
                        color=ft.Colors.ORANGE_700,
                    ),
                ]
            ),
            bgcolor=ft.Colors.ORANGE_50,
            padding=15,
            border_radius=10,
            expand=True,
            ink=True,
            on_click=lambda e: self.ir_para_financeiro(),
        )

        self.content.controls.append(
            ft.Row([card_recebido, card_a_receber], spacing=10)
        )

        # 3. Seção de Alerta de Quitação (Regra dos 7 dias)
        if alertas_quitacao:
            itens_alerta = []
            for alerta in alertas_quitacao:
                dias = alerta["dias"]
                if dias < 0:
                    texto_prazo = "Atrasado"
                    cor_prazo = ft.Colors.RED_800
                elif dias == 0:
                    texto_prazo = "É hoje!"
                    cor_prazo = ft.Colors.RED_700
                elif dias == 1:
                    texto_prazo = "Falta 1 dia"
                    cor_prazo = ft.Colors.ORANGE_800
                else:
                    texto_prazo = f"Faltam {dias} dias"
                    cor_prazo = ft.Colors.ORANGE_800

                valor_fmt = self._formatar_moeda(alerta["valor_restante"])

                itens_alerta.append(
                    ft.Container(
                        content=ft.ListTile(
                            title=ft.Text(alerta["cliente_nome"], weight=ft.FontWeight.BOLD, size=14),
                            subtitle=ft.Row(
                                [
                                    ft.Text(f"Data: {alerta['data_fmt']} • ", size=12, color=ft.Colors.GREY_700),
                                    ft.Text(texto_prazo, size=12, weight=ft.FontWeight.BOLD, color=cor_prazo),
                                ],
                                spacing=0,
                                wrap=True,
                            ),
                            trailing=ft.Row(
                                [
                                    ft.Text(valor_fmt, weight=ft.FontWeight.BOLD, color=ft.Colors.RED_700, size=13),
                                    ft.Icon(ft.Icons.CHEVRON_RIGHT, color=ft.Colors.RED_400, size=18),
                                ],
                                tight=True,
                                spacing=2,
                            ),
                            on_click=lambda e: self.ir_para_financeiro(),
                        ),
                        bgcolor=ft.Colors.WHITE,
                        border_radius=8,
                        border=ft.Border.all(1, ft.Colors.RED_200),
                    )
                )

            bloco_alerta = ft.Container(
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color=ft.Colors.RED_700, size=24),
                                ft.Text(
                                    f"Atenção: Quitação Pendente ({len(alertas_quitacao)})",
                                    size=15,
                                    weight=ft.FontWeight.BOLD,
                                    color=ft.Colors.RED_800,
                                    expand=True,
                                ),
                            ],
                            spacing=8,
                        ),
                        ft.Text(
                            "Eventos com prazo de quitação (até 7 dias antes) pendente ou atrasado:",
                            size=12,
                            color=ft.Colors.RED_700,
                        ),
                        *itens_alerta,
                    ],
                    spacing=8,
                ),
                bgcolor=ft.Colors.RED_50,
                border=ft.Border.all(1, ft.Colors.RED_300),
                border_radius=12,
                padding=ft.Padding.symmetric(horizontal=12, vertical=12),
            )
            self.content.controls.append(bloco_alerta)
        else:
            badge_em_dia = ft.Container(
                content=ft.Row(
                    [
                        ft.Icon(ft.Icons.CHECK_CIRCLE, color=ft.Colors.GREEN_700, size=18),
                        ft.Text(
                            "Pagamentos em dia",
                            size=13,
                            weight=ft.FontWeight.BOLD,
                            color=ft.Colors.GREEN_800,
                        ),
                    ],
                    tight=True,
                    spacing=6,
                ),
                bgcolor=ft.Colors.GREEN_50,
                border=ft.Border.all(1, ft.Colors.GREEN_200),
                border_radius=20,
                padding=ft.Padding.symmetric(horizontal=12, vertical=6),
            )
            self.content.controls.append(ft.Row([badge_em_dia]))

        # Seção de Próximos Eventos
        self.content.controls.append(
            ft.Container(height=10)
        )
        self.content.controls.append(
            ft.Text("Próximos Eventos", size=18, weight=ft.FontWeight.BOLD, color=PRIMARY)
        )

        if not proximos_eventos:
            self.content.controls.append(
                ft.Text("Nenhum evento agendado para os próximos dias.", italic=True, color=TEXT_SECONDARY)
            )
        else:
            for ev in proximos_eventos:
                data_str = ev["data_evento"][:10]
                ano, mes, dia = data_str.split("-")
                data_fmt = f"{dia}/{mes}/{ano}"

                card_ev = ft.Container(
                    content=ft.ListTile(
                        leading=ft.Icon(ft.Icons.EVENT, color=PRIMARY),
                        title=ft.Text(f"{ev['tipo_nome']} - {ev['cliente_nome']}", weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        subtitle=ft.Text(f"Data: {data_fmt}", color=TEXT_SECONDARY),
                        trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, color=SECONDARY),
                        on_click=lambda e, evento=ev: self.ir_para_eventos(),
                    ),
                    bgcolor=CARD_BG,
                    border_radius=10,
                    border=ft.Border.all(1, CARD_BORDER),
                )
                self.content.controls.append(card_ev)

        self.main_page.update()

    def ir_para_eventos(self):
        # Atalho rápido: leva para a aba de Eventos (índice 2)
        if hasattr(self.main_page, "mudar_aba_index"):
            self.main_page.mudar_aba_index(2)

    def ir_para_financeiro(self):
        # Atalho rápido: leva para a aba Financeiro (índice 8)
        if hasattr(self.main_page, "mudar_aba_index"):
            self.main_page.mudar_aba_index(8)
        elif self.on_mudar_conteudo:
            self.on_mudar_conteudo(FinanceiroView(self.main_page, self.db))